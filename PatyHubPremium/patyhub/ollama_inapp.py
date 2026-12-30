"""Explicit local Ollama setup, without terminals or automatic cloud providers."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from . import ollama_setup as setup
from .providers import is_ollama_local
from .access_gate import account_allowed, MESSAGE as ACCESS_MESSAGE

_MAX_JOB_SECONDS = 65 * 60
_INSTALL_URL = "https://ollama.com/download/OllamaSetup.exe"
_MAX_INSTALL_BYTES = 4 * 1024 ** 3
_MIN_INSTALL_FREE = 10 * 1024 ** 3
_installer_lock = threading.Lock()
_installer_process = None
_installer_dir = None


def _app_candidates():
    if os.name != "nt":
        return []
    bases = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        bases.extend((Path(local)/"Programs"/"Ollama", Path(local)/"Ollama"))
    for key in ("ProgramFiles", "ProgramW6432"):
        if os.environ.get(key):
            bases.append(Path(os.environ[key])/"Ollama")
    return list(dict.fromkeys(base/name for base in bases for name in ("ollama app.exe","ollama.exe")))


def _safe_candidate(path, names=("ollama app.exe","ollama.exe")):
    try:
        if not path.is_absolute() or path.name.casefold() not in names:
            return False
        for part in (path, *path.parents):
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0) & 0x400:
                return False
        return path.is_file()
    except (OSError, ValueError):
        return False


def find_installed():
    return next((p for p in _app_candidates() if _safe_candidate(p)), None)


def _signature_ok(path):
    """Check the installed executable, not just the installer, before launching."""
    try:
        if os.name != "nt" or not _safe_candidate(path,("ollama app.exe","ollama.exe","ollamasetup.exe")):
            return False
        buf = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetWindowsDirectoryW(buf,len(buf))
        if not 0 < n < len(buf):
            return False
        powershell=Path(buf.value)/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
        env=dict(os.environ, PATYHUB_OLLAMA_SIGNATURE=str(path))
        code=("$s=Get-AuthenticodeSignature -LiteralPath $env:PATYHUB_OLLAMA_SIGNATURE; "
              "if($s.Status -eq 'Valid' -and $s.SignerCertificate -and "
              "$s.SignerCertificate.Subject -match '(^|,\\s*)O=Ollama Inc\\.(,|$)'){exit 0}; exit 1")
        result=subprocess.run([str(powershell),"-NoProfile","-NonInteractive","-Command",code],
            shell=False,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            timeout=25,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return result.returncode==0
    except (OSError,subprocess.SubprocessError,AttributeError):
        return False


def _start_installed(path, cancel=None):
    if not _signature_ok(path):
        raise setup.SetupError("A assinatura do Ollama instalado não foi confirmada. Abra o Ollama pelo Menu Iniciar e tente novamente.")
    if cancel is not None and cancel.is_set():
        raise setup.SetupError("Preparação cancelada.")
    env=dict(os.environ,OLLAMA_HOST="127.0.0.1:11434",OLLAMA_NO_CLOUD="1")
    args=["serve"] if path.name.casefold()=="ollama.exe" else ["--hide","--fast-startup"]
    subprocess.Popen([str(path),*args],shell=False,env=env,
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


def _official_download_url(url):
    try:
        p=urlsplit(url)
        if p.scheme!="https" or p.username or p.password or p.port not in (None,443) or p.fragment:
            return False
        host=p.hostname
        return ((host=="ollama.com" and p.path=="/download/OllamaSetup.exe") or
                (host=="github.com" and p.path.startswith("/ollama/ollama/releases/")) or
                host in {"release-assets.githubusercontent.com","objects.githubusercontent.com"})
    except (ValueError, TypeError):
        return False


class _SafeInstallerRedirect(HTTPRedirectHandler):
    max_redirections=5
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _official_download_url(newurl):
            raise setup.SetupError("Download do Ollama redirecionou para um destino não autorizado.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download_setup(path, progress, cancel):
    """Download only from the fixed official URL and verified release storage."""
    opener=build_opener(ProxyHandler({}),_SafeInstallerRedirect())
    deadline=time.monotonic()+20*60
    with opener.open(Request(_INSTALL_URL,headers={"User-Agent":"PatyHub-Ollama-Setup/1"}),timeout=30) as response:
        if response.status!=200 or not _official_download_url(response.geturl()):
            raise setup.SetupError("Download oficial do Ollama indisponível.")
        try:length=int(response.headers.get("Content-Length") or "0")
        except ValueError:length=0
        if length<0 or length>_MAX_INSTALL_BYTES:
            raise setup.SetupError("Instalador Ollama excede o limite permitido.")
        total=0
        next_report=0
        with path.open("xb") as out:
            while True:
                if cancel.is_set():
                    raise setup.SetupError("Preparação cancelada.")
                if time.monotonic()>deadline:
                    raise setup.SetupError("Tempo limite do download do instalador Ollama.")
                block=response.read(128*1024)
                if not block:
                    break
                total+=len(block)
                if total>_MAX_INSTALL_BYTES:
                    raise setup.SetupError("Instalador Ollama excede o limite permitido.")
                out.write(block)
                if total>=next_report:
                    pct=min(100,total*100//length) if length else None
                    progress(f"Baixando instalador oficial: {total//1048576} MiB.",pct)
                    next_report=total+32*1024**2
        if not total or (length and total!=length):
            raise setup.SetupError("Download do instalador incompleto.")
    if cancel.is_set():
        raise setup.SetupError("Preparação cancelada.")


def _install_missing(progress, cancel):
    """Install a signed official installer in the current profile, no shell or UAC bypass."""
    global _installer_process,_installer_dir
    if os.name!="nt":
        raise setup.SetupError("Instalação automática disponível somente no Windows.")
    with _installer_lock:
        if _installer_process is not None:
            if _installer_process.poll() is None:
                raise setup.SetupError("A instalação anterior ainda está em andamento. Aguarde o Windows concluir.")
            shutil.rmtree(_installer_dir,ignore_errors=True)
            _installer_process=_installer_dir=None
        parent=Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir())
        if shutil.disk_usage(parent).free<_MIN_INSTALL_FREE:
            raise setup.SetupError("Reserve pelo menos 10 GB de espaço para instalar o Ollama e o modelo.")
        temp=Path(tempfile.mkdtemp(prefix="PatyHub-Ollama-",dir=parent))
        keep=False
        try:
            target=temp/"OllamaSetup.exe"
            _download_setup(target,progress,cancel)
            progress("Verificando assinatura digital do instalador.",None)
            if not _signature_ok(target):
                raise setup.SetupError("Assinatura do instalador Ollama não confirmada. Nenhum programa foi executado.")
            if cancel.is_set():
                raise setup.SetupError("Preparação cancelada.")
            progress("Instalando Ollama no perfil Windows.",None)
            env=dict(os.environ,OLLAMA_HOST="127.0.0.1:11434",OLLAMA_NO_CLOUD="1")
            proc=subprocess.Popen([str(target),"/VERYSILENT","/NORESTART","/SUPPRESSMSGBOXES"],
                shell=False,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                # Windows installer must be allowed to finish: cancelling does
                # not forcibly terminate an installer mid-write.
                result=proc.wait(timeout=600)
            except subprocess.TimeoutExpired:
                keep=True
                _installer_process,_installer_dir=proc,temp
                raise setup.SetupError("O instalador continua no Windows. Não tente reinstalar até ele terminar.")
            if cancel.is_set():
                raise setup.SetupError("Preparação cancelada após a instalação. O modelo não foi baixado.")
            if result!=0:
                raise setup.SetupError("O instalador oficial não confirmou sucesso. Abra Ollama no Menu Iniciar ou tente novamente.")
        finally:
            if not keep:
                shutil.rmtree(temp,ignore_errors=True)


class OllamaInApp:
    def __init__(self,engine):
        self.engine=engine
        self.lock=threading.RLock()
        self.job=None
        self.closing=False
        self._auto_attempted=False
        self._bootstrap={"state":"idle","message":"A IA local será verificada após entrar na tua conta.","model":None,"provider_id":None}

    def bootstrap_status(self):
        with self.lock:
            state=dict(self._bootstrap)
            state["enabled"]=setup.auto_enabled(self.engine.store.directory)
            if not state["enabled"]:
                state.update(state="disabled",message="Preparação automática da IA local desativada.")
            elif not getattr(self.engine,"account_access_required",False) or not account_allowed(self.engine):
                state.update(state="waiting_account",message="Entre na conta PatyHub para verificar a IA local.")
            state["job_id"]=self.job["id"] if self.job and self.job["status"]=="running" else None
            return state

    def set_auto_enabled(self,enabled):
        if not account_allowed(self.engine):raise ValueError(ACCESS_MESSAGE)
        with self.lock:
            setup.set_auto_enabled(self.engine.store.directory,enabled)
            if not enabled:
                if self.job and self.job.get("auto") and self.job["status"]=="running":self.job["cancel"].set()
                self._bootstrap.update(state="disabled",message="Preparação automática da IA local desativada.")
            else:
                self._auto_attempted=False
                self._bootstrap.update(state="idle",message="Verificando IA local.")
        if enabled:self.auto_prepare()
        return self.bootstrap_status()

    def auto_prepare(self):
        """Nonblocking, once per Central process, exclusively after entitlement."""
        if not getattr(self.engine,"account_access_required",False) or not account_allowed(self.engine):return self.bootstrap_status()
        with self.lock:
            if self.closing or self._auto_attempted or not setup.auto_enabled(self.engine.store.directory):return self.bootstrap_status()
            if self.job and self.job["status"]=="running":return self.bootstrap_status()
            self._auto_attempted=True
            jid=uuid.uuid4().hex
            job={"id":jid,"status":"running","phase":"checking","message":"Detectando IA local sem chave de API.",
                 "progress":None,"model":None,"error":None,"cancel":threading.Event(),"approve_install":False,"auto":True}
            self.job=job
            self._bootstrap.update(state="checking",message=job["message"],model=None,provider_id=None)
            threading.Thread(target=self._run_auto,args=(job,),daemon=True,name="ollama-bootstrap").start()
            return self.bootstrap_status()

    def _run_auto(self,job):
        try:
            existing=[]
            with self.engine.lock:
                seed=setup._untouched_seed(self.engine.store,self.engine)
                upgrade=setup.upgrade_source(self.engine.store,self.engine) if not seed else None
                if not seed and not upgrade:
                    choice=setup.local_choice(self.engine.store)
                    existing=[p for p in self.engine.store.all("provider") if setup.exact_local_route(p)
                              and not p.get("secret_enc") and not p.get("surrogate")
                              and setup.tested_local_route(p,self.engine.store.secret(p))
                              and (choice is None or p["model"]==choice)]
                    existing.sort(key=lambda p:(setup.AUTO_MODELS.index(p["model"]),p["id"]))
                    if not existing:
                        self._update(job,status="success",phase="done",message="Configuração de IA existente preservada.",progress=100)
                        with self.lock:self._bootstrap.update(state="existing_provider",message="Configuração de IA existente preservada.")
                        return
            self._check(job,time.monotonic()+100)
            models=setup.installed_models()
            if existing:
                compatible={m["id"] for m in setup.auto_candidates(models)}
                selected=next((p for p in existing if p["model"] in compatible),None)
                if not selected:raise setup.SetupError("O modelo local salvo não está mais instalado. Escolha um modelo em Recursos.")
                self._update(job,status="success",phase="done",message="Modelo local instalado e previamente testado.",progress=100,model=selected["model"])
                with self.lock:self._bootstrap.update(state="ready",message=job["message"],model=selected["model"],provider_id=selected["id"])
                return
            if upgrade:
                compatible={m["id"] for m in setup.auto_candidates(models)}
                if setup.PREFERRED_MODEL not in compatible:
                    if upgrade["model"] not in compatible:
                        raise setup.SetupError("O modelo local existente não está mais instalado. Escolha um modelo em Recursos.")
                    self._update(job,status="success",phase="done",message="Modelo local existente preservado; nenhum download necessário.",progress=100,model=upgrade["model"])
                    with self.lock:self._bootstrap.update(state="ready",message=job["message"],model=upgrade["model"],provider_id=upgrade["id"])
                    return
                self._update(job,phase="testing",message="Testando Qwen instalado para uma conversa melhor em português.")
                try:pid,model=setup.select_installed(self.engine.store,self.engine,models,setup.PREFERRED_MODEL,job["cancel"])
                except Exception:
                    self._check(job,time.monotonic()+100)
                    if upgrade["model"] not in compatible:
                        raise setup.SetupError("Qwen não confirmou o teste e o modelo anterior não está instalado.")
                    self._update(job,status="success",phase="done",message="Qwen não confirmou o teste; modelo existente preservado.",progress=100,model=upgrade["model"])
                    with self.lock:self._bootstrap.update(state="ready",message=job["message"],model=upgrade["model"],provider_id=upgrade["id"])
                    return
            else:
                if not setup.auto_candidates(models):raise setup.SetupError("Nenhum modelo leve local compatível foi encontrado. Prepare a IA local em um clique.")
                pid,model=setup.auto_configure(self.engine.store,self.engine,models,job["cancel"])
            self._check(job,time.monotonic()+100)
            self._update(job,status="success",phase="done",message="IA local verificada, pronta para conversar.",progress=100,model=model)
            with self.lock:self._bootstrap.update(state="ready",message="IA local verificada, pronta para conversar.",model=model,provider_id=pid)
        except Exception as exc:
            cancelled=job["cancel"].is_set() or self.closing or not account_allowed(self.engine)
            message=str(exc) if isinstance(exc,setup.SetupError) and not cancelled else "IA local ainda indisponível. Prepare em um clique, sem chave de API." if not cancelled else "Preparação interrompida."
            self._update(job,status="cancelled" if cancelled else "failed",phase="done",message=message,error=None if cancelled else message,progress=None)
            with self.lock:self._bootstrap.update(state="idle" if cancelled else "needs_prepare",message=message)

    def status(self):
        installed=find_installed() is not None
        try:
            models=setup.installed_models()
            state="ready" if models else "needs_model"
            installed=True
        except Exception:
            models=[]
            state="offline" if installed else "not_installed"
        ids={m["id"] for m in models}
        configured=any(is_ollama_local(p) and p.get("model") in ids and
                       p.get("connection_tested_at") and p.get("connection_tested_model")==p["model"] and
                       not p.get("generation_pending") for p in self.engine.store.all("provider"))
        with self.lock:
            active=self.job["id"] if self.job and self.job["status"]=="running" else None
        compatible=setup.auto_candidates(models)
        preferred=setup.local_choice(self.engine.store)
        compatible_ids={m["id"] for m in compatible}
        ready=[p for p in self.engine.store.all("provider") if p.get("model") in compatible_ids and
               setup.exact_local_route(p) and not p.get("secret_enc") and not p.get("surrogate") and
               setup.tested_local_route(p,self.engine.store.secret(p))]
        selected=(preferred if any(p["model"]==preferred for p in ready) else None) if preferred else next((m["id"] for m in compatible if any(p["model"]==m["id"] for p in ready)),None)
        return {"state":state,"installed":installed,"models":models[:50],"model":setup.DOWNLOAD_MODEL,
                "compatible_models":compatible,"selected_model":selected,"preferred_model":preferred,
                "quality_model":setup.QUALITY_MODEL,"quality_gb":4.0,"approx_gb":3.1,"configured":configured,"native_ready":selected is not None,"active_job_id":active,
                "can_install":os.name=="nt" or state in {"ready","needs_model"},"install_max_gb":4,"install_min_free_gb":10, "bootstrap":self.bootstrap_status()}

    def start(self,approve=False,approve_install=False,model=None,*,native_default=False,approve_quality=False):
        if not account_allowed(self.engine):raise ValueError(ACCESS_MESSAGE)
        if model is not None and (not isinstance(model,str) or model not in setup.AUTO_MODELS):
            raise ValueError("Escolha um dos modelos locais leves compatíveis já instalados.")
        if approve is not True:
            raise ValueError("Autorize a preparação do Ollama local e, se necessário, o download de aproximadamente 3,1 GB.")
        with self.lock:
            if self.closing:
                raise ValueError("A Central está encerrando.")
            if self.job and self.job["status"]=="running":
                raise ValueError("Já existe uma preparação do Ollama em andamento.")
            jid=uuid.uuid4().hex
            job={"id":jid,"status":"running","phase":"checking","message":"Verificando o Ollama local.",
                 "progress":None,"model":None,"error":None,"cancel":threading.Event(),
                 "approve_install":approve_install is True,"selected_model":model,"native_default":native_default is True,
                 "approve_quality":approve_quality is True and model==setup.QUALITY_MODEL}
            self.job=job
            threading.Thread(target=self._run,args=(job,),daemon=True,name="ollama-setup").start()
            return jid

    def _update(self,job,**data):
        with self.lock:
            if job["status"]=="running":
                job.update(data)

    def _check(self,job,deadline):
        if job["cancel"].is_set() or self.closing or not account_allowed(self.engine):
            raise setup.SetupError("Preparação cancelada.")
        if time.monotonic()>=deadline:
            raise setup.SetupError("Tempo limite da preparação local excedido.")

    def _progress(self,job,message):
        pct=re.search(r"(\d{1,3})%",message)
        self._update(job,phase="downloading",message=message[:200],progress=min(100,int(pct.group(1))) if pct else None)

    def _run(self,job):
        deadline=time.monotonic()+_MAX_JOB_SECONDS
        try:
            self._check(job,deadline)
            if job.get("selected_model"):
                model=job["selected_model"]
                # A selection never installs or pulls an unavailable model.
                try:models=setup.installed_models()
                except Exception:raise setup.SetupError("Ollama local indisponível. Abra o Ollama e tente novamente.") from None
                if model==setup.QUALITY_MODEL and model not in {m["id"] for m in setup.auto_candidates(models)} and job.get("approve_quality"):
                    self._update(job,phase="downloading",message="Baixando Qwen 3.5 4B (até 4,0 GB), versão de qualidade.",progress=0)
                    setup.pull_model(lambda m:self._progress(job,m),cancel=job["cancel"],quality=True)
                    self._check(job,deadline)
                    models=setup.installed_models()
                self._update(job,phase="testing",message=f"Validando {model} no próprio computador.",progress=None)
                pid,model=setup.select_installed(self.engine.store,self.engine,models,model,job["cancel"],explicit=True)
                self._check(job,deadline)
                self._update(job,status="success",phase="done",message="Modelo escolhido e verificado no Ollama local.",progress=100,model=model)
                with self.lock:self._bootstrap.update(state="ready",message=job["message"],model=model,provider_id=pid)
                return
            try:
                models=setup.installed_models()
            except Exception:
                path=find_installed()
                if path is None:
                    if not job["approve_install"]:
                        raise setup.SetupError("Ollama local não encontrado. Autorize instalar pelo próprio PatyHub.")
                    self._update(job,phase="installing",message="Baixando instalador oficial.",progress=0)
                    _install_missing(lambda msg,pct:self._update(job,phase="installing",message=msg,progress=pct),job["cancel"])
                    self._check(job,deadline)
                    path=find_installed()
                    # Avoid starting a duplicate service if installer already ran it.
                    try:
                        models=setup.installed_models()
                    except Exception:
                        pass
                    else:
                        path=None
                if path is not None:
                    self._update(job,phase="starting",message="Iniciando o Ollama instalado neste computador.")
                    self._check(job,deadline)
                    _start_installed(path,job["cancel"])
                until=time.monotonic()+35
                while True:
                    self._check(job,deadline)
                    try:
                        models=setup.installed_models()
                        break
                    except Exception:
                        if time.monotonic()>=until:
                            raise setup.SetupError("Ollama instalado, mas o serviço local não respondeu. Abra o aplicativo pelo Menu Iniciar e tente novamente.")
                        job["cancel"].wait(0.5)
            self._check(job,deadline)
            # An existing model explicitly configured by the owner remains
            # intact. Otherwise, select an exact compatible lightweight tag;
            # arbitrary aliases are never automatically chosen, even here.
            existing_ids={row["id"] for row in models}
            explicit=any(is_ollama_local(p) and p.get("model") in existing_ids for p in self.engine.store.all("provider"))
            if not setup.auto_candidates(models) and (job.get("native_default") or not explicit):
                self._update(job,phase="downloading",message="Baixando qwen3.5:2b (aproximadamente 3,1 GB).",progress=0)
                setup.pull_model(lambda m:self._progress(job,m),cancel=job["cancel"],compatible_only=True)
                self._check(job,deadline)
                models=setup.installed_models()
            self._update(job,phase="testing",message="Verificando a configuração e testando o modelo local se necessário.",progress=None)
            self._check(job,deadline)
            if job.get("native_default"):
                compatible=setup.auto_candidates(models);preferred=setup.local_choice(self.engine.store)
                if not compatible:raise setup.SetupError("Nenhum modelo local compatível está disponível.")
                chosen=preferred if preferred in {x["id"] for x in compatible} else compatible[0]["id"]
                _,model=setup.select_installed(self.engine.store,self.engine,models,chosen,job["cancel"],explicit=True)
            else:
                model=setup.configure(self.engine.store,self.engine,models,cancel=job["cancel"])
            self._check(job,deadline)
            self._update(job,status="success",phase="done",message="Ollama local configurado e testado.",progress=100,model=model)
            pid=next((p["id"] for p in self.engine.store.all("provider") if is_ollama_local(p) and p.get("model")==model and p.get("connection_tested_model")==model),None)
            if pid:
                with self.lock:self._bootstrap.update(state="ready",message="IA local verificada, pronta para conversar.",model=model,provider_id=pid)
        except Exception as exc:
            cancelled=job["cancel"].is_set() or self.closing or not account_allowed(self.engine)
            msg=str(exc) if isinstance(exc,setup.SetupError) else "Não foi possível preparar o modelo local. Confira se o Ollama está aberto e tente novamente."
            self._update(job,status="cancelled" if cancelled else "failed",phase="done",
                         message="Preparação cancelada. O Ollama pode manter parte do download." if cancelled else msg,
                         error=None if cancelled else msg,progress=None)

    def job_status(self,id,cancel=False):
        with self.lock:
            if not self.job or self.job["id"]!=id:
                raise ValueError("Preparação do Ollama não encontrada.")
            if cancel and self.job["status"]=="running":
                self.job["cancel"].set()
                self.job["message"]="Cancelando a preparação; aguardando a operação local atual."
            return {k:v for k,v in self.job.items() if k not in {"cancel","approve_install"}}

    def shutdown(self):
        with self.lock:
            self.closing=True
            if self.job and self.job["status"]=="running":
                self.job["cancel"].set()
