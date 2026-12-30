#!/usr/bin/env python3
"""Local server bootstrap with readiness checks and redacted startup diagnostics."""
from __future__ import annotations
import argparse
import errno
import json
import os
import secrets
import subprocess
import re
from pathlib import Path
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser

ROOT=Path(__file__).resolve().parent
VERSION="4.0.17"
DEFAULT_PORT=8766
def log(code, exc=None):
    # Deliberately no exception message, paths, URLs, API keys, prompts or tracebacks.
    line=f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {VERSION} | {code}"
    if exc:
        line+=" | "+type(exc).__name__
        number=getattr(exc,"winerror",None) or getattr(exc,"errno",None)
        if isinstance(number,int):line+=f" | OS={number}"
    print(line,flush=True)
    try:
        base=Path(os.environ.get("LOCALAPPDATA",Path.home()/".local"/"share"))/"PatyHubPremium"
        base.mkdir(parents=True,exist_ok=True)
        path=base/"startup.log"
        if path.exists() and path.stat().st_size>16384:path.write_text("",encoding="utf-8")
        with path.open("a",encoding="utf-8") as f:f.write(line+"\n")
    except OSError:
        pass

def readiness(server):
    # The recovery screen is the entry point until the online account is
    # authenticated. Readiness must not wait on the network or bypass the gate.
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        try:
            for path in ("/access","/access.js","/auth.css","/api/access/status",
                         "/api/access/update/state","/brand/icon.ico","/brand/logo.png"):
                req=urllib.request.Request(server.origin+path,headers={"X-Paty-Access":server.access_token})
                with client.open(req,timeout=2) as f:
                    body=f.read()
                    if f.status!=200 or not body:raise RuntimeError("response")
                    if path=="/access" and b"paty-access-page" not in body:raise RuntimeError("access")
                    if path=="/api/access/status" and type(json.loads(body).get("verified")) is not bool:raise RuntimeError("api")
                    if path=="/api/access/update/state" and json.loads(body).get("version")!=VERSION:raise RuntimeError("version")
            return
        except Exception:
            time.sleep(.15)
    raise RuntimeError("readiness")

def dialog(message,title="PatyHub Premium"):
    if os.name=="nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,str(message),title,0x40)
        except Exception:pass

def run_record(directory):
    try:
        p=Path(directory)/"running.json"
        rec=json.loads(p.read_text(encoding="utf-8"))
        if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}",rec.get("url","")) or not re.fullmatch(r"[a-f0-9]{32}",rec.get("nonce","")):return None
        return rec
    except (OSError,ValueError,TypeError):return None

def reopen(directory,show_browser=True,force_browser=False):
    rec=run_record(directory)
    if not rec:return False
    try:
        client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with client.open(rec["url"],timeout=2) as response:
            body=response.read(200000)
            if response.status!=200 or not (b"paty-token" in body or b"paty-login-page" in body or b"paty-access-page" in body):return False
        if show_browser:launch_central(rec["url"],directory,force_browser)
        return True
    except Exception:return False

def stop_existing(directory,InstanceLock,StoreError):
    directory=Path(directory)
    try:
        lock=InstanceLock(directory)
        lock.close()
        return 0
    except StoreError:pass
    rec=run_record(directory)
    if not rec:
        dialog("A Central antiga ainda está aberta. Feche a janela do servidor anterior e execute o instalador novamente.")
        return 4
    request=directory/"stop.request"
    try:(directory/"stop.denied").unlink()
    except OSError:pass
    request.write_text(rec["nonce"],encoding="utf-8")
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        if not (directory/"running.json").exists():
            try:
                finished=InstanceLock(directory)
                finished.close()
                return 0
            except StoreError:
                pass
        try:
            if (directory/"stop.denied").read_text(encoding="utf-8")==rec["nonce"]:
                dialog("Há uma missão ou ação em execução. Encerre ou cancele-a antes de atualizar.")
                return 4
        except OSError:pass
        time.sleep(.25)
    dialog("A Central não encerrou no prazo. Feche ou finalize as atividades em andamento, depois tente novamente.")
    return 4

def open_browser(url):
    try:
        if webbrowser.open(url,new=2):return
        if os.name=="nt":
            os.startfile(url)
            return
    except Exception as exc:
        log("BROWSER_AUTO_FALHOU",exc)
    print("Nao foi possivel abrir automaticamente. Copie o endereco local mostrado acima.",flush=True)
    if sys.stdout is None:dialog("Não foi possível abrir o navegador. Copie este endereço: "+url)

def launch_central(url,directory,force_browser=False):
    """Default to the independent native desktop shell on Windows."""
    if os.name!="nt" or force_browser:
        open_browser(url)
        return
    try:
        # Separate process keeps the Central working after closing the GUI,
        # and allows the native UI to run on its own main thread.
        return subprocess.Popen([sys.executable,str(ROOT/"app.py"),"--desktop-window","--data-dir",str(directory)],
            cwd=str(directory),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except OSError as exc:
        log("JANELA_AUTO_FALHOU",exc)
        dialog("Não foi possível abrir a janela própria. Use o atalho do PatyHub novamente ou execute Iniciar.cmd --browser para abrir temporariamente no navegador.")

def register_uninstall(root,directory):
    """Repair current-user Windows Apps registration after verified auto-updates."""
    if os.name!="nt":return
    try:
        from patyhub.github_update import installed_root_ok
        if not installed_root_ok(root,directory):return
        script=root/"Instalador.ps1"
        if not script.is_file() or script.is_symlink():return
        import ctypes
        buffer=ctypes.create_unicode_buffer(32768)
        length=ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buffer,len(buffer))
        if not 0<length<len(buffer):return
        shell=Path(buffer.value)/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
        if not shell.is_file():return
        proc=subprocess.run([str(shell),"-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(script),"-RegisterUninstall"],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=40,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if proc.returncode:log("REGISTRO_DESINSTALACAO_PENDENTE")
    except Exception as exc:log("REGISTRO_DESINSTALACAO_PENDENTE",exc)

def main():
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if sys.version_info < (3,11):
        log("PYTHON_INCOMPATIVEL")
        print("PATY HUB requer Python 3.11 ou superior.",flush=True)
        return 1
    parser=argparse.ArgumentParser(description="PATY HUB Premium")
    parser.add_argument("--no-browser",action="store_true",help="Inicia o servidor sem abrir interface")
    parser.add_argument("--start-at-login",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--browser",action="store_true",help="Abre explicitamente a Central no navegador padrão")
    parser.add_argument("--desktop-window",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--stop",action="store_true",help="Encerra a Central local quando não há trabalho ativo")
    parser.add_argument("--data-dir",type=Path)
    parser.add_argument("--port",type=int,default=None,help="Porta local (8766 por padrão; 0 somente para porta dinâmica)")
    parser.add_argument("--check-browser",action="store_true",help="Verifica Chromium instalado sem internet")
    parser.add_argument("--check",action="store_true",help="Teste isolado de inicializacao, sem alterar missoes")
    args=parser.parse_args()
    if args.start_at_login:args.no_browser=True
    port=args.port if args.port is not None else (0 if args.check else DEFAULT_PORT)
    if not 0<=port<=65535:parser.error("Porta deve estar entre 0 e 65535.")
    log("PYTHON_OK_"+ ".".join(map(str,sys.version_info[:3])))
    required=["patyhub/store.py","patyhub/engine.py","patyhub/chat.py","patyhub/providers.py","patyhub/actions.py","patyhub/server.py","web/index.html","web/app.js","web/style.css","web/favicon.svg","patyhub/autonomy.py","patyhub/github_update.py","patyhub/github_apply.py","patyhub/ollama_inapp.py","patyhub/remote_dashboard.py","web/autonomy.js","web/update.js","web/ollama_inapp.js","web/remote-settings.js","web/remote.html","web/remote.css","web/remote.js"]
    required.extend(["patyhub/account_enrollment.py","patyhub/access_gate.py","web/access.html","web/access.js","patyhub/branding.py","web/brand-default.ico","web/brand-default.png","patyhub/desktop_window.py","web/memory.html","web/manifest.json","web/hub.js","web/hub.css","web/avatar_stage.js",
                     "patyhub/assistant_telemetry.py","patyhub/instant_answers.py","patyhub/desktop_companion/compact.py","patyhub/resource_manager.py","patyhub/installer_resources.py","patyhub/vision.py","patyhub/local_voice.py","patyhub/local_voice_worker.py","web/resource-center.js","web/resource-center.css","web/neural-orb.js","web/neural-humanoid.js","web/paty-widget/orb-atlas.png","web/paty-widget/humanoid-atlas.png","patyhub/local_speech_worker.py","web/local-voice.js","web/vision.js","web/vision.css","patyhub/workbench.py","patyhub/core_harness/goals_daemon.py","patyhub/sentinel_security/sentinel_daemon.py"])
    missing=[x for x in required if not (ROOT/x).is_file()]
    if missing:
        log("ARQUIVOS_INCOMPLETOS")
        message="Pacote incompleto. Extraia todo o ZIP antes de iniciar."
        print(message)
        if sys.stdout is None:dialog(message)
        return 2
    try:
        from patyhub.store import Store,InstanceLock,StoreError,default_dir,protect,unprotect
        from patyhub.engine import Engine
        from patyhub.server import HubServer
    except Exception as exc:
        log("IMPORTACAO_FALHOU",exc)
        message="Runtime incompleto. Execute o instalador novamente."
        print(message)
        if sys.stdout is None:dialog(message)
        return 3
    directory=args.data_dir or default_dir()
    if args.stop:return stop_existing(directory,InstanceLock,StoreError)
    if args.desktop_window:
        if os.name!="nt":return 2
        from patyhub.desktop_window import main as desktop_main
        return desktop_main(directory)
    if os.name=="nt":
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(default_dir()/"browsers"))
    temp=None; lock=None; server=None; engine=None; thread=None; remote=None; hosted=None; access_thread=None; access_stop=threading.Event(); phase="DADOS";nonce=None
    try:
        if args.check and not args.data_dir:
            temp=tempfile.TemporaryDirectory(prefix="PatyHub Check ")
        directory=args.data_dir or (Path(temp.name) if temp else default_dir())
        try:
            lock=InstanceLock(directory)
        except StoreError:
            if args.start_at_login:return 0
            if not args.check and reopen(directory,show_browser=not args.no_browser,force_browser=args.browser):return 0
            raise
        service=os.getenv("PATY_PG_SERVICE")
        if service and not args.check:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+",service):raise StoreError("Serviço PostgreSQL inválido.")
            from patyhub.storage.database import PostgresStore
            engine=Engine(PostgresStore(directory,"service="+service))
        else:
            engine=Engine(Store(directory))
        from patyhub.autonomy import AutonomyService
        engine.autonomy=AutonomyService(engine,autostart=False)
        from patyhub.core_harness.goals_daemon import Goals
        engine.goals=Goals(engine)
        phase="SERVIDOR"
        # Never choose another port silently. Retry only transient address-in-use
        # during restart; do not launch or stop any other process.
        until=time.monotonic()+8
        while True:
            try:
                server=HubServer(engine,ROOT/"web",port)
                break
            except OSError as exc:
                if not port or (getattr(exc,"winerror",None)!=10048 and exc.errno not in (errno.EADDRINUSE,10048)):
                    raise
                if time.monotonic()>=until:
                    message=f"A porta local {port} está em uso por outro processo. O PatyHub não mudou de endereço nem encerrou outro programa."
                    log("PORTA_LOCAL_OCUPADA",exc)
                    print(message,flush=True)
                    if sys.stdout is None:dialog(message)
                    return 6
                time.sleep(.25)
        if not args.check:
            from patyhub.core_harness.watchers import Watchers
            engine.watchers=Watchers(engine)
            engine.goals.thread.start()
            engine.watchers.thread.start()
            from patyhub.remote_dashboard import RemoteDashboard
            remote=RemoteDashboard(engine,ROOT/"web")
            engine.remote_dashboard=remote
            from patyhub.hosted_mobile import HostedMobile
            hosted=HostedMobile(engine,start=False)
            engine.hosted_mobile=hosted
            hosted.thread.start()
            from patyhub.access_gate import monitor
            access_thread=threading.Thread(target=monitor,args=(engine,access_stop),name="PatyHubAccountAccess",daemon=True)
            access_thread.start()
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        phase="RESPOSTA_LOCAL"
        readiness(server)
        log("CENTRAL_PRONTA" if server.account_verified() else "ACESSO_AGUARDANDO_CONTA")
        if not args.check:engine.autonomy.start()
        if args.check:
            if os.name=="nt":
                phase="DPAPI"
                if unprotect(protect("teste-local"))!="teste-local":
                    raise RuntimeError("dpapi")
                log("DPAPI_OK")
            if args.check_browser:
                phase="CHROMIUM"
                from playwright.sync_api import sync_playwright
                with sync_playwright() as browser_api:
                    browser=browser_api.chromium.launch(headless=True,timeout=15000)
                    try:
                        page=browser.new_page()
                        page.set_content("<title>PatyHub</title>")
                        if page.title()!="PatyHub":raise RuntimeError("browser")
                    finally:browser.close()
                log("CHROMIUM_OK")
            print("DIAGNOSTICO OK: servidor, banco, recuperação e interface responderam; o acesso à Central exige conta ativa. Nenhuma chamada paga.",flush=True)
            return 0
        nonce=secrets.token_hex(16)
        directory=Path(directory);record=directory/"running.json"
        record.write_text(json.dumps({"nonce":nonce,"url":server.origin}),encoding="utf-8")
        if os.name=="nt":
            from patyhub.github_update import installed_root_ok
            if installed_root_ok(ROOT,directory):
                # The restart must be responsive even on very slow Windows disks.
                # Block package replacement while the metadata inventory is generated.
                engine.registration_pending=True
                def register_in_background():
                    try:register_uninstall(ROOT,directory)
                    finally:
                        with engine.lock:engine.registration_pending=False
                threading.Thread(target=register_in_background,name="PatyHubUninstallRegistration",daemon=True).start()
                def refresh_branding():
                    first=True
                    while not engine.closing:
                        before=server.branding.current()
                        synced=server.branding.sync()
                        if first or (synced and server.branding.current()!=before):
                            server.branding.sync_shortcuts(ROOT)
                        first=False
                        for _ in range(120):
                            if engine.closing:return
                            time.sleep(1)
                threading.Thread(target=refresh_branding,name="PatyHubBranding",daemon=True).start()
        for marker in ("stop.request","stop.denied"):
            try:(directory/marker).unlink()
            except OSError:pass
        engine.remote_update_ready=True
        print("\nPATY HUB Premium - Central local\nServidor local: "+server.origin+"\n",flush=True)
        if not args.no_browser:
            threading.Thread(target=launch_central,args=(server.origin,directory,args.browser),daemon=True).start()
        while thread.is_alive():
            thread.join(.25)
            if nonce:
                req=directory/"stop.request"
                try:
                    received=req.read_text(encoding="utf-8")
                    req.unlink()
                except OSError:continue
                if received==nonce:
                    with engine.lock:
                        from patyhub.github_update import busy_engine
                        busy=bool(busy_engine(engine,include_closing=False) or server.github_update.busy_extra()
                                  or (server.github_update.active and not engine.closing))
                        if not busy:engine.closing=True
                    if busy:(directory/"stop.denied").write_text(nonce,encoding="utf-8")
                    else:break
    except StoreError as exc:
        log(phase+"_BLOQUEADA",exc)
        print("Pasta de dados indisponivel ou outra Central ja aberta.")
        if sys.stdout is None:dialog("Outra Central está aberta ou pasta indisponível. Feche a versão antiga e tente novamente.")
        return 4
    except KeyboardInterrupt:
        print("\nEncerrando...",flush=True)
    except Exception as exc:
        log(phase+"_FALHOU",exc)
        message="Falha na etapa "+phase+". Consulte startup.log na pasta local PatyHubPremium."
        print(message,flush=True)
        if sys.stdout is None:dialog(message)
        return 5
    finally:
        access_stop.set()
        if access_thread:access_thread.join(timeout=2)
        if server:
            if thread and thread.is_alive():
                server.shutdown()
                thread.join(timeout=2)
            server.server_close()
        if hosted:hosted.close()
        if remote:remote.close()
        if engine:
            if hasattr(engine,"goals"):
                engine.goals.stop.set()
                if engine.goals.thread.is_alive():engine.goals.thread.join(5)
            if hasattr(engine,"watchers") and engine.watchers.thread.is_alive():engine.watchers.thread.join(3)
            if hasattr(engine,"autonomy"):engine.autonomy.shutdown()
            engine.shutdown()
            if hasattr(engine.store,"pool"):engine.store.close()
        if nonce:
            rec=run_record(directory)
            if rec and rec.get("nonce")==nonce:
                try:(directory/"running.json").unlink()
                except OSError:pass
        if lock:lock.close()
        if temp:temp.cleanup()
    return 0

if __name__=="__main__":
    raise SystemExit(main())
