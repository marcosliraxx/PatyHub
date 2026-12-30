"""Opt-in preparation of local optional resources. No mic/screen capture, privilege,
provider secrets or automatic downloads. Package resolver is binary-only; actual
installation is offline, from exact wheels verified against PyPI SHA-256 metadata.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
from .access_gate import account_allowed, MESSAGE as ACCESS_MESSAGE
import importlib.metadata

GIB=1024**3
MODEL_REPO='Systran/faster-whisper-tiny'
MODEL_REVISION='518d6e0b5a068b278f66842b17377f9523de5cd1'
MODEL_SHA256='dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1'
MODEL_FILES=('config.json','model.bin','tokenizer.json','vocabulary.txt')
# Official published hashes: https://github.com/thewh1teagle/kokoro-onnx/releases/expanded_assets/model-files-v1.1
# Kokoro and voices Apache-2.0; kokoro-onnx MIT; espeak/phonemizer GPL-3.0.
KOKORO_SOURCE='https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/'
KOKORO_FILES={
 'kokoro-v1.0.int8.onnx':('ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c',114119327),
 'voices-v1.0.bin':('bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d',28214398),
}

# Fixed reviewed primary releases. All transitive wheels are frozen into the
# per-install lock from PyPI's SHA-256 metadata before any install executes.
SPECS={
 'faster-whisper': {'title':'Transcrição offline', 'requires':['faster-whisper==1.2.1','ctranslate2==4.6.2','huggingface-hub==0.36.0'],
                    'disk':2*GIB,'ram':2*GIB,'approx_mb':800,'description':'Tiny multilíngue, CPU int8. Processa áudio explicitamente escolhido; nunca ativa o microfone.'},
 'kokoro': {'title':'Voz neural brasileira · Dora, Alex e Santa', 'requires':['kokoro-onnx==0.7.0'],
            'disk':2*GIB,'ram':2*GIB,'approx_mb':450,'description':'Vozes Dora, Alex e Santa em português brasileiro com Kokoro INT8, no próprio computador. Não envia textos nem gravações à nuvem.'},
 'vision': {'title':'Biblioteca de visão local', 'requires':['Pillow==12.2.0'], 'disk':256*1024**2,'ram':256*1024**2,'approx_mb':35,
            'description':'Decodificação e tratamento de imagens local. Não ativa captura de tela nem habilita controle remoto.'},
}
MAX_WHEELS=100
MAX_TOTAL_DOWNLOAD=1024**3
MAX_WHEEL=250*1024**2
MAX_SECONDS=35*60

class ResourceError(ValueError):pass

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class _VoiceAssetRedirect(HTTPRedirectHandler):
    # GitHub serves release assets from signed URLs on these official hosts.
    # The request is anonymous, HTTPS only, and the exact payload is pinned.
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if (u.scheme!='https' or u.hostname not in {'release-assets.githubusercontent.com','objects.githubusercontent.com'}
                or u.username or u.password or u.port not in (None,443) or u.fragment):
            raise ResourceError('Redirecionamento inesperado no modelo de voz.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def _safe_chain(path, *, existing=True):
    p=Path(path).absolute()
    if str(p).startswith(('\\\\','//')) or '..' in p.parts:
        raise ResourceError('Use somente o perfil local da Central.')
    for part in reversed([p,*p.parents]):
        try:info=part.lstat()
        except FileNotFoundError:
            if existing:raise ResourceError('Recurso não encontrado.') from None
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:
            raise ResourceError('Links e junções não são permitidos em recursos locais.')
    return p


def _slot(directory,id):
    if id not in SPECS:raise ResourceError('Recurso desconhecido.')
    return _safe_chain(Path(directory)/'Resources'/id,existing=False)


def _python(slot):return slot/'venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')


def _digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda:stream.read(1024**2),b''):h.update(part)
    return h.hexdigest()


def _manifest(directory,id,*,full=False,allow_failed=False):
    try:
        slot=_slot(directory,id)
        marker=_safe_chain(slot/'verified.json')
        if marker.stat().st_size>128*1024:return None
        data=json.loads(marker.read_text(encoding='utf-8'))
        if not isinstance(data,dict) or data.get('schema')!=1 or data.get('id')!=id or data.get('requires')!=SPECS[id]['requires'] or data.get('python')!=_python_tag() or (data.get('verification_failed') and not allow_failed):return None
        py=_safe_chain(_python(slot))
        if not py.is_file():return None
        lock=_safe_chain(slot/'packages.lock')
        if not lock.is_file() or lock.stat().st_size>256*1024 or _digest(lock)!=data.get('lock_sha256'):return None
        if id=='faster-whisper':
            hashes=data.get('model_sha256')
            if data.get('model_revision')!=MODEL_REVISION or not isinstance(hashes,dict) or hashes.get('model.bin')!=MODEL_SHA256:return None
            for name in MODEL_FILES:
                f=_safe_chain(slot/'model'/name)
                if not f.is_file() or not f.stat().st_size:return None
                if full and _digest(f)!=data['model_sha256'].get(name):return None
        if id=='kokoro':
            if data.get('model_sha256')!={name:digest for name,(digest,_) in KOKORO_FILES.items()}:return None
            for name,(digest,size) in KOKORO_FILES.items():
                f=_safe_chain(slot/'model'/name)
                if not f.is_file() or f.stat().st_size!=size or (full and _digest(f)!=digest):return None
        return data
    except (ResourceError,OSError,ValueError,TypeError,KeyError):return None


def local_voice_runtime(directory):
    """Prepared, verified local paths, or None. No download or microphone access."""
    if not _manifest(directory,'faster-whisper',full=True):return None
    slot=_slot(directory,'faster-whisper')
    return _python(slot),slot/'model'


def local_speech_runtime(directory):
    """Only exact verified Kokoro artifact paths; never download at generation."""
    if not _manifest(directory,'kokoro',full=True):return None
    slot=_slot(directory,'kokoro')
    return _python(slot),slot/'model'/'kokoro-v1.0.int8.onnx',slot/'model'/'voices-v1.0.bin'


def local_speech_ready(directory):return bool(_manifest(directory,'kokoro'))


def local_vision_runtime(directory):
    if not _manifest(directory,'vision'):return None
    return _python(_slot(directory,'vision'))


def _python_tag():return f'{sys.version_info.major}.{sys.version_info.minor}-{platform.machine().lower()}'


def hardware(directory):
    total=available=None
    try:
        if os.name=='nt':
            import ctypes
            class Memory(ctypes.Structure):
                _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ('total','available','page_total','page_avail','virt_total','virt_avail','ext')]
            m=Memory();m.length=ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):total,available=int(m.total),int(m.available)
        elif hasattr(os,'sysconf'):
            total=int(os.sysconf('SC_PHYS_PAGES')*os.sysconf('SC_PAGE_SIZE'))
            available=int(os.sysconf('SC_AVPHYS_PAGES')*os.sysconf('SC_PAGE_SIZE'))
    except (OSError,ValueError,AttributeError):pass
    try:free=shutil.disk_usage(Path(directory)).free
    except OSError:free=None
    return {'cpu':platform.processor() or platform.machine(),'architecture':platform.machine(),'cpu_count':os.cpu_count(),
            'ram_bytes':total,'ram_available_bytes':available,'disk_free_bytes':free,'python':_python_tag(),'platform':platform.system()}


def _compatible():return platform.machine().lower() in {'amd64','x86_64'} and (3,11)<=sys.version_info[:2]<=(3,14)


def _download_plan(report):
    """Freeze resolver output: trusted host, wheels only, exact names and hashes."""
    rows=report.get('install') if isinstance(report,dict) else None
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_WHEELS:raise ResourceError('Catálogo de pacotes inválido.')
    plan=[];seen=set();files=set()
    for row in rows:
        try:
            meta=row['metadata'];name=meta['name'];version=meta['version'];info=row['download_info'];url=info['url'];h=info['archive_info']['hashes']['sha256'];u=urlsplit(url);filename=u.path.rsplit('/',1)[-1]
            if not (isinstance(name,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',name) and isinstance(version,str) and re.fullmatch(r'[A-Za-z0-9.+!-]{1,50}',version)
                    and isinstance(h,str) and re.fullmatch(r'[a-f0-9]{64}',h) and u.scheme=='https' and u.hostname=='files.pythonhosted.org' and not u.username and not u.password and u.port in (None,443) and not u.query and not u.fragment
                    and re.fullmatch(r'[A-Za-z0-9_.+-]{1,230}\.whl',filename) and u.path.startswith('/packages/') and not row.get('is_yanked') and not row.get('is_direct')):
                raise ValueError()
            canonical=re.sub(r'[-_.]+','-',name).lower()
            if canonical in seen or filename.casefold() in files:raise ValueError()
            seen.add(canonical);files.add(filename.casefold());plan.append((name,version,url,filename,h))
        except (KeyError,TypeError,ValueError,AttributeError):raise ResourceError('A resolução tentou usar pacote, versão, origem ou hash não permitido.') from None
    return plan


def _validate_requirements(plan,requirements):
    """Compare both sides by canonical package name, but require exact version."""
    resolved={re.sub(r'[-_.]+','-',name).lower():version for name,version,*_ in plan}
    for requirement in requirements:
        name,version=requirement.split('==')
        if resolved.get(re.sub(r'[-_.]+','-',name).lower())!=version:
            raise ResourceError('Versão fixada não foi respeitada pelo resolvedor.')


def _env(slot,*,offline=False):
    # No inherited HF_TOKEN, authorization headers, pip mirrors/config, proxy
    # environment or Python imports. Dedicated anonymous cache under this slot.
    keep={'SYSTEMROOT','WINDIR','COMSPEC','TEMP','TMP','TMPDIR','HOME','USERPROFILE','LOCALAPPDATA','APPDATA','SYSTEMDRIVE','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMDATA','PATHEXT','LANG','LC_ALL','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE'}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env.update(PIP_CONFIG_FILE=os.devnull,PIP_DISABLE_PIP_VERSION_CHECK='1',PIP_NO_INPUT='1',HF_HOME=str(slot/'hf-cache'),HF_HUB_DISABLE_TELEMETRY='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',HF_HUB_DISABLE_XET='1',HF_ENDPOINT='https://huggingface.co')
    env['PATH']=str(_python(slot).parent)+(os.pathsep+str(Path(env.get('SYSTEMROOT','C:/Windows'))/'System32') if os.name=='nt' else os.pathsep+'/usr/bin:/bin')
    if offline:env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    return env


def _ollama_progress_fields(state):
    """Ollama progress is per model layer or installer, not the entire job.

    A starting phase may report 0 even before any byte total is available.
    Only a measured stream receipt gets a percentage in the resource UI.
    """
    msg=state.get('message') or ''
    value=state.get('progress')
    scope=None
    if isinstance(msg,str) and type(value) in (int,float) and 0<=value<=100:
        if re.search(r'camada do modelo \d+%',msg,re.I):scope='camada do modelo'
        elif re.search(r'Baixando instalador oficial:\s*\d+\s+MiB',msg,re.I):scope='instalador'
    return {'progress':value if scope else None,'progress_scope':scope}


class ResourceManager:
    def __init__(self,engine):
        self.engine=engine;self.directory=Path(engine.store.directory)
        self.lock=threading.RLock();self.job=None;self.closing=False

    def status(self):
        hw=hardware(self.directory);rows=[]
        try:
            o=self.engine.ollama.status()
            native_ready=o.get('native_ready',False) is True
            rows.append({'id':'ollama','title':'IA local Ollama','state':('ready' if native_ready else 'needs_configuration') if o.get('state')=='ready' else o.get('state','unavailable'),
                         'description':'Reutiliza o servidor e o modelo de texto local já existentes. Download só após autorização.',
                         'approx_mb':3100,'can_install':bool(o.get('can_install')),'installed':bool(o.get('installed')),'configured':native_ready,'selected_model':o.get('selected_model'),'bootstrap':o.get('bootstrap',{}),'models':o.get('models',[]),'min_disk_bytes':5*GIB})
        except Exception:
            rows.append({'id':'ollama','title':'IA local Ollama','state':'unavailable','description':'O recurso Ollama não respondeu.','can_install':False,'approx_mb':3100})
        for id,s in SPECS.items():
            manifest=_manifest(self.directory,id)
            blocked=not _compatible() or (hw['disk_free_bytes'] is not None and hw['disk_free_bytes']<s['disk']) or (hw['ram_bytes'] is not None and hw['ram_bytes']<s['ram'])
            failed=not manifest and bool(_manifest(self.directory,id,allow_failed=True))
            state='ready' if manifest else ('verification_failed' if failed else 'unsupported' if not _compatible() else 'insufficient_resources' if blocked else 'not_prepared')
            # An incomplete or corrupt pre-existing directory is not a new
            # install. Never offer to delete or overwrite unknown profile data.
            if state in ('not_prepared','unsupported','insufficient_resources'):
                try:
                    if _slot(self.directory,id).exists():state='needs_attention'
                except ResourceError:state='needs_attention'
            try:host_version=importlib.metadata.version({'faster-whisper':'faster-whisper','kokoro':'kokoro-onnx','vision':'Pillow'}[id])
            except (importlib.metadata.PackageNotFoundError,OSError,ValueError):host_version=None
            rows.append({'id':id,'title':s['title'],'state':state,'description':s['description'],'approx_mb':s['approx_mb'],
                         'can_install':not blocked and state=='not_prepared','installed':bool(manifest),'min_disk_bytes':s['disk'],'min_ram_bytes':s['ram'],
                         'can_repair':bool(failed and _compatible() and (hw['ram_bytes'] is None or hw['ram_bytes']>=s['ram'])),
                         'verified_at':manifest.get('verified_at') if manifest else None,'requires':s['requires'],'host_dependency_version':host_version,
                         'integration':{'faster-whisper':'local_voice','kokoro':'neural_speech','vision':'dependency_only'}[id]})
        return {'hardware':hw,'resources':rows,**self.progress()}

    def _public(self):return {k:v for k,v in self.job.items() if k not in {'cancel','approve_install'}} if self.job else None

    def progress(self):
        """Cheap, read-only snapshot for footer polling (no hardware or network probes)."""
        with self.lock:own=self._public()
        if own:own['source']='resources'
        external=None
        try:
            with self.engine.ollama.lock:
                raw=self.engine.ollama.job
                # Expose only the visible job fields; never the cancellation
                # event or internal install approvals.
                if isinstance(raw,dict):
                    external={k:raw.get(k) for k in ('id','status','phase','progress','message','error')}
                    external.update(resource_id='ollama',source='ollama')
                    external.update(_ollama_progress_fields(raw))
        except (AttributeError,TypeError):pass
        # Resource Center's Ollama worker already mirrors its child. Avoid
        # rendering two jobs for the same operation.
        if own and own.get('status')=='running':job=own
        elif external and external.get('status') in {'running','pending'}:job=external
        else:job=own or external
        # A Windows installer may continue after its timed-out/inactive job.
        # Show this as an indeterminate wait, never offer a forced terminate.
        installer_wait=False
        try:
            from . import ollama_inapp
            proc=ollama_inapp._installer_process
            installer_wait=proc is not None and proc.poll() is None
        except (AttributeError,OSError):pass
        return {'job':job,'ollama_job':external,'busy':bool(job and job.get('status') in {'running','pending'}) or installer_wait,'installer_wait':installer_wait}

    def start(self,data):
        if not account_allowed(self.engine):raise ResourceError(ACCESS_MESSAGE)
        if not isinstance(data,dict) or data.get('approve') is not True:raise ResourceError('Confirme explicitamente a preparação ou verificação do recurso local.')
        id=data.get('id')
        if id!='ollama' and (not isinstance(id,str) or id not in SPECS):raise ResourceError('Recurso desconhecido.')
        action=data.get('action','prepare')
        if action not in ('prepare','repair'):raise ResourceError('Ação de recurso desconhecida.')
        if action=='repair' and (id not in SPECS or not _manifest(self.directory,id,allow_failed=True) or _manifest(self.directory,id)):
            raise ResourceError('Reparo disponível somente para um recurso cuja verificação local falhou.')
        with self.lock:
            if self.closing or getattr(self.engine,'closing',False):raise ResourceError('A Central está encerrando.')
            if self.busy():raise ResourceError('Já existe uma preparação em andamento.')
            if id in SPECS:
                s=SPECS[id];hw=hardware(self.directory)
                if not _compatible():raise ResourceError('Preparação disponível para Python 3.11–3.14 em x64; outro ambiente requer instalação manual compatível.')
                existing=_manifest(self.directory,id,allow_failed=True)
                if not existing and ((hw['disk_free_bytes'] is not None and hw['disk_free_bytes']<s['disk']) or (hw['ram_bytes'] is not None and hw['ram_bytes']<s['ram'])):raise ResourceError('Espaço em disco ou memória física insuficientes para o recurso.')
                if existing and hw['ram_bytes'] is not None and hw['ram_bytes']<s['ram']:raise ResourceError('Memória física insuficiente para verificar o recurso.')
            job={'id':uuid.uuid4().hex,'resource_id':id,'action':action,'status':'running','phase':'checking','message':'Verificando recurso local.','progress':None,'error':None,'cancel':threading.Event(),'approve_install':data.get('approve_install') is True}
            self.job=job
            threading.Thread(target=self._run,args=(job,),daemon=True,name='patyhub-resource').start()
            return {'job_id':job['id'],**self._public()}

    def job_status(self,job_id):
        with self.lock:
            if not self.job or self.job['id']!=job_id:raise ResourceError('Preparação não encontrada.')
            return self._public()

    def cancel(self,data):
        with self.lock:
            if not self.job or self.job['id']!=data.get('job_id'):raise ResourceError('Preparação não encontrada.')
            if self.job['status']=='running':self.job['cancel'].set();self.job['message']='Cancelamento solicitado; aguardando a etapa atual.'
            return self._public()

    def _ollama_job(self):
        try:
            with self.engine.ollama.lock:
                job=self.engine.ollama.job
                return job['id'] if isinstance(job,dict) and job.get('status') in {'running','pending'} else None
        except (AttributeError,TypeError):return None

    def busy(self):
        with self.lock: running=bool(self.job and self.job.get('status')=='running')
        if running or self._ollama_job() is not None:return True
        # The signed Ollama installer can still be finishing after a timed-out
        # job. Never block on the installer lock or interrupt Windows mid-write.
        try:
            from . import ollama_inapp
            proc=ollama_inapp._installer_process
            return proc is not None and proc.poll() is None
        except (AttributeError,OSError):return False

    def cancel_all(self):
        with self.lock:
            if self.job and self.job.get('status')=='running':self.job['cancel'].set()
        jid=self._ollama_job()
        if jid is not None:
            try:self.engine.ollama.job_status(jid,cancel=True)
            except Exception:pass

    def shutdown(self):
        with self.lock:self.closing=True
        self.cancel_all()

    def _update(self,job,**fields):
        with self.lock:
            if 'phase' in fields and fields['phase']!=job.get('phase') or fields.get('progress',1) is None:
                for k in ('progress_scope','downloaded_bytes','total_bytes'):job.pop(k,None)
            job.update(fields)

    def _check(self,job,deadline):
        if job['cancel'].is_set() or self.closing or not account_allowed(self.engine):raise ResourceError('Preparação cancelada.')
        if time.monotonic()>=deadline:raise ResourceError('Tempo limite da preparação excedido.')

    def _proc(self,args,slot,job,deadline,*,offline=False):
        self._check(job,deadline)
        with _safe_chain(slot/'process.log',existing=False).open('ab') as out:
            p=subprocess.Popen([str(x) for x in args],cwd=str(slot),env=_env(slot,offline=offline),shell=False,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                while p.poll() is None:
                    self._check(job,deadline);job['cancel'].wait(.25)
                self._check(job,deadline)
                if p.returncode:
                    # Classify a bounded local log tail without disclosing paths,
                    # package output, environment, or any credentials to the UI.
                    try:
                        out.flush()
                        with (slot/'process.log').open('rb') as log:
                            log.seek(max(0,log.seek(0,2)-65536));tail=log.read().decode('utf-8','replace').lower()
                    except OSError:tail=''
                    if any(x in tail for x in ('nameresolutionerror','failed to resolve','temporary failure in name resolution','getaddrinfo failed','connection timed out')):
                        raise ResourceError('Não foi possível acessar o repositório público de dependências (DNS/rede). Nenhum recurso foi marcado como pronto.')
                    if any(x in tail for x in ('certificate_verify_failed','certificate verify failed')):
                        raise ResourceError('A verificação do certificado HTTPS falhou. Nenhuma exceção de segurança será aplicada.')
                    if 'no matching distribution found' in tail or 'could not find a version that satisfies' in tail:
                        raise ResourceError('Não há pacote binário compatível com a versão do Python e a arquitetura deste computador.')
                    raise ResourceError('Uma dependência não pôde ser preparada ou verificada neste Python. Confira a compatibilidade e tente novamente.')
            finally:
                if p.poll() is None:
                    p.terminate()
                    try:p.wait(timeout=5)
                    except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)

    def _fetch(self,url,dest,digest,job,deadline,limit):
        opener=build_opener(ProxyHandler({}),_NoRedirect())
        total=0;h=hashlib.sha256()
        with opener.open(Request(url,headers={'User-Agent':'PatyHub-Resources/1'}),timeout=20) as response:
            if response.status!=200 or response.geturl()!=url:raise ResourceError('Download de pacote não confirmado.')
            try:expected=int(response.headers.get('Content-Length') or '0')
            except (ValueError,TypeError):expected=0
            known=0<expected<=limit
            self._update(job,progress=0 if known else None,progress_scope='arquivo atual',downloaded_bytes=0,total_bytes=expected if known else None)
            last=-1
            with dest.open('xb') as f:
                while True:
                    self._check(job,deadline)
                    block=response.read(128*1024)
                    if not block:break
                    total+=len(block)
                    if total>limit:raise ResourceError('Limite de download de pacotes excedido.')
                    if known and total>expected:raise ResourceError('O tamanho recebido excede o tamanho anunciado do pacote.')
                    h.update(block);f.write(block)
                    pct=total*100//expected if known else None
                    if known and pct!=last:
                        last=pct;self._update(job,progress=pct,progress_scope='arquivo atual',downloaded_bytes=total,total_bytes=expected)
        if not total or (known and expected!=total) or h.hexdigest()!=digest:raise ResourceError('A integridade SHA-256 ou o tamanho do pacote não confere.')
        return total

    def _fetch_voice_asset(self,name,dest,job,deadline,completed=0):
        digest,size=KOKORO_FILES[name]
        opener=build_opener(ProxyHandler({}),_VoiceAssetRedirect())
        url=KOKORO_SOURCE+name
        total=0;h=hashlib.sha256();expected=sum(n for _,n in KOKORO_FILES.values());last=-1
        with opener.open(Request(url,headers={'User-Agent':'PatyHub-Resources/1'}),timeout=30) as response:
            u=urlsplit(response.geturl())
            if response.status!=200 or (response.geturl()!=url and (u.scheme!='https' or u.hostname not in {'release-assets.githubusercontent.com','objects.githubusercontent.com'} or u.username or u.password or u.port not in (None,443))):
                raise ResourceError('Origem do modelo de voz não confirmada.')
            with dest.open('xb') as f:
                while True:
                    self._check(job,deadline)
                    block=response.read(128*1024)
                    if not block:break
                    total+=len(block)
                    if total>size:raise ResourceError('Tamanho publicado do modelo de voz excedido.')
                    h.update(block);f.write(block)
                    # Both published voice assets have exact sizes. Report the
                    # entire model download, not a restart from zero per file.
                    pct=(completed+total)*100//expected
                    if pct!=last:
                        last=pct;self._update(job,progress=pct,progress_scope='arquivos da voz',downloaded_bytes=completed+total,total_bytes=expected)
        if total!=size or h.hexdigest()!=digest:raise ResourceError('SHA-256 ou tamanho do modelo de voz não confere.')

    def _verify(self,id,slot,job,deadline):
        py=_python(slot)
        self._update(job,phase='verifying',message='Verificando funcionamento local com dados sintéticos.',progress=None)
        if id=='faster-whisper':
            # Exercise the same worker and PCM path used by real voice capture;
            # a successful library import or standalone model probe is not enough.
            import tempfile
            import wave
            worker=Path(__file__).resolve().with_name('local_voice_worker.py')
            with tempfile.TemporaryDirectory(prefix='verify-',dir=slot) as tmp:
                audio=Path(tmp)/'audio.wav';result=Path(tmp)/'result.json'
                with wave.open(str(audio),'wb') as wav:
                    wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000)
                    wav.writeframes(b'\x00'*32000)
                self._proc([py,'-I','-u',worker,slot/'model',audio,result],slot,job,deadline,offline=True)
                try:
                    if result.stat().st_size>80000 or not isinstance(json.loads(result.read_text(encoding='ascii')).get('text'),str):raise ValueError('invalid output')
                except (ValueError,AttributeError,OSError):raise ResourceError('Teste da transcrição local não produziu texto válido.') from None
        elif id=='kokoro':
            from .local_voice import validate_speech_wav
            import tempfile
            worker=Path(__file__).resolve().with_name('local_speech_worker.py')
            with tempfile.TemporaryDirectory(prefix='verify-',dir=slot) as tmp:
                root=Path(tmp);inp=root/'input.json';out=root/'output.wav'
                inp.write_text(json.dumps({'text':'Olá, sou a Paty. Tudo bem?','rate':1.0}),encoding='utf-8')
                self._proc([py,'-I','-u',worker,slot/'model'/'kokoro-v1.0.int8.onnx',slot/'model'/'voices-v1.0.bin',inp,out],slot,job,deadline,offline=True)
                if not validate_speech_wav(out):raise ResourceError('Teste da voz neural não produziu áudio PCM válido.')
        else:
            self._proc([py,'-I','-c',"from PIL import Image; import io; src=Image.new('RGB',(16,16),'#ffffff'); buf=io.BytesIO(); src.save(buf,format='PNG'); buf.seek(0); assert Image.open(buf).resize((8,8)).size==(8,8)"],slot,job,deadline,offline=True)

    def _install(self,id,job,deadline):
        self._check(job,deadline)
        slot=_slot(self.directory,id);root=slot.parent
        root.mkdir(parents=True,exist_ok=True)
        _safe_chain(root)
        previous=_manifest(self.directory,id,full=True,allow_failed=True)
        if previous:
            try:
                self._verify(id,slot,job,deadline);self._check(job,deadline)
            except Exception:
                if not job['cancel'].is_set() and account_allowed(self.engine) and not self.closing:
                    previous['verification_failed']=True
                    tmp=slot/'verified-retest.tmp'
                    _safe_chain(tmp,existing=False)
                    tmp.write_text(json.dumps(previous),encoding='utf-8');os.replace(tmp,slot/'verified.json')
                raise
            previous.pop('verification_failed',None);previous['verified_at']=int(time.time())
            tmp=slot/'verified-retest.tmp';_safe_chain(tmp,existing=False)
            tmp.write_text(json.dumps(previous),encoding='utf-8');os.replace(tmp,slot/'verified.json')
            return
        if job.get('action')=='repair':
            # Re-test only the known local install; a damaged/unknown slot
            # must never trigger an unapproved reinstall or deletion.
            raise ResourceError('Não foi possível validar os arquivos do recurso. Os dados foram preservados; nenhuma nova instalação foi iniciada.')
        # No delete/overwrite of unknown paths. A failed preparation can be
        # retried only if its own marker identifies a directory we created.
        if slot.exists():
            marker=_safe_chain(slot/'preparation.json',existing=False)
            try:previous=json.loads(marker.read_text(encoding='utf-8'))
            except (OSError,ValueError):previous=None
            if not isinstance(previous,dict) or previous.get('owner')!='PatyHub-resource-v1' or previous.get('id')!=id:
                raise ResourceError('Pasta de recurso já existe e não foi criada pelo gerenciador. Preserve-a e escolha uma instalação limpa.')
            raise ResourceError('Há uma preparação incompleta ou corrompida. Preserve os dados e remova a pasta desse recurso manualmente antes de tentar novamente.')
        self._check(job,deadline)
        slot.mkdir(mode=0o700)
        (slot/'preparation.json').write_text(json.dumps({'owner':'PatyHub-resource-v1','id':id}),encoding='utf-8')
        created=True
        try:
            self._update(job,phase='creating',message='Criando ambiente Python isolado.',progress=None)
            exe=Path(sys.executable)
            if os.name=='nt' and exe.name.lower()=='pythonw.exe' and exe.with_name('python.exe').is_file():exe=exe.with_name('python.exe')
            self._proc([exe,'-I','-m','venv','--copies',slot/'venv'],slot,job,deadline,offline=True)
            py=_safe_chain(_python(slot));report=slot/'resolution.json';wheels=slot/'wheels';wheels.mkdir()
            self._update(job,phase='resolving',message='Consultando versões fixas e dependências binárias oficiais.',progress=None)
            self._proc([py,'-I','-m','pip','--isolated','install','--dry-run','--ignore-installed','--only-binary=:all:','--no-cache-dir','--index-url','https://pypi.org/simple','--retries','1','--timeout','15','--report',report,*SPECS[id]['requires']],slot,job,deadline)
            if report.stat().st_size>8*1024**2:raise ResourceError('Metadados de pacotes excedem o limite.')
            plan=_download_plan(json.loads(report.read_text(encoding='utf-8')))
            _validate_requirements(plan,SPECS[id]['requires'])
            total=0
            for i,(name,version,url,filename,digest) in enumerate(plan):
                self._update(job,phase='downloading',message=f'Baixando e verificando pacote {i+1}/{len(plan)}: {name}.',progress=None)
                total+=self._fetch(url,wheels/filename,digest,job,deadline,min(MAX_WHEEL,MAX_TOTAL_DOWNLOAD-total))
            lock=slot/'packages.lock'
            lock.write_text(''.join(f'{n}=={v} --hash=sha256:{h}\n' for n,v,_,_,h in plan),encoding='utf-8')
            self._update(job,phase='installing',message='Instalando somente os pacotes verificados, sem rede e sem privilégios.',progress=None)
            self._proc([py,'-I','-m','pip','--isolated','install','--no-index','--no-deps','--only-binary=:all:','--require-hashes','--find-links',wheels,'-r',lock],slot,job,deadline,offline=True)
            self._proc([py,'-I','-m','pip','--isolated','check'],slot,job,deadline,offline=True)
            manifest={'schema':1,'id':id,'requires':SPECS[id]['requires'],'python':_python_tag(),'lock_sha256':_digest(lock),'verified_at':int(time.time())}
            if id=='faster-whisper':
                self._update(job,phase='model',message='Baixando modelo Tiny multilíngue oficial (aproximadamente 78 MB).',progress=None)
                code=("import sys; from huggingface_hub import snapshot_download; "
                      "snapshot_download(repo_id=sys.argv[1],revision=sys.argv[2],local_dir=sys.argv[3],allow_patterns=sys.argv[4:],max_workers=1,token=False)")
                self._proc([py,'-I','-c',code,MODEL_REPO,MODEL_REVISION,slot/'model',*MODEL_FILES],slot,job,deadline)
                hashes={name:_digest(_safe_chain(slot/'model'/name)) for name in MODEL_FILES}
                if hashes['model.bin']!=MODEL_SHA256:raise ResourceError('SHA-256 pública do modelo não confere; não foi carregado.')
                manifest.update(model_revision=MODEL_REVISION,model_sha256=hashes)
            if id=='kokoro':
                model_dir=slot/'model';model_dir.mkdir()
                completed=0;expected=sum(n for _,n in KOKORO_FILES.values())
                for name,(_,size) in KOKORO_FILES.items():
                    self._update(job,phase='model',message='Baixando e verificando voz neural brasileira: '+name,progress=completed*100//expected,progress_scope='arquivos da voz',downloaded_bytes=completed,total_bytes=expected)
                    self._fetch_voice_asset(name,model_dir/name,job,deadline,completed)
                    completed+=size
                manifest['model_sha256']={name:digest for name,(digest,_) in KOKORO_FILES.items()}
            self._verify(id,slot,job,deadline);self._check(job,deadline)
            # Keep lock, model and verified venv; downloaded wheels/cache aren't needed.
            shutil.rmtree(wheels);shutil.rmtree(slot/'hf-cache',ignore_errors=True)
            tmp=slot/'verified.tmp';tmp.write_text(json.dumps(manifest),encoding='utf-8');os.replace(tmp,slot/'verified.json')
            created=False
        finally:
            if created:
                # This directory was created by this worker, never user supplied.
                try:_safe_chain(slot);shutil.rmtree(slot)
                except (OSError,ResourceError):pass

    def _ollama(self,job,deadline):
        self._check(job,deadline)
        ollama=self.engine.ollama
        jid=ollama.start(approve=True,approve_install=job['approve_install'],native_default=True)
        while True:
            if job['cancel'].is_set() or self.closing or not account_allowed(self.engine) or time.monotonic()>=deadline:
                ollama.job_status(jid,cancel=True);raise ResourceError('Preparação cancelada; o instalador oficial pode continuar até um ponto seguro.')
            state=ollama.job_status(jid)
            self._update(job,phase=state.get('phase','checking'),message=state.get('message','Verificando Ollama.'),**_ollama_progress_fields(state))
            if state['status']=='success':return
            if state['status'] in {'failed','cancelled'}:raise ResourceError(state.get('error') or state.get('message') or 'Ollama não preparado.')
            job['cancel'].wait(.5)

    def _run(self,job):
        deadline=time.monotonic()+(65*60 if job['resource_id']=='ollama' else MAX_SECONDS)
        try:
            if job['resource_id']=='ollama':self._ollama(job,deadline)
            else:self._install(job['resource_id'],job,deadline)
            self._check(job,deadline)
            self._update(job,status='success',phase='done',progress=100,message='Recurso local verificado e pronto.')
        except Exception as exc:
            cancelled=job['cancel'].is_set() or self.closing or not account_allowed(self.engine)
            msg='Preparação cancelada.' if cancelled else str(exc) if isinstance(exc,ResourceError) else 'Não foi possível preparar o recurso local. Confira acesso à internet, espaço e compatibilidade.'
            self._update(job,status='cancelled' if cancelled else 'failed',phase='done',progress=None,message=msg,error=None if cancelled else msg)
