"""Loopback-only application API. Every API request needs a per-process CSRF token."""
from __future__ import annotations
import hmac
import os
import re
import socket
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from urllib.parse import urlsplit
from . import __version__
from .engine import EngineError
from .store import StoreError
from .providers import ProviderError
from .actions import ActionError
from .chat import ChatError
from .operator_tools import OperatorError
from .github_update import GitHubUpdater,UpdateError
from .remote_dashboard import RemoteError
from .realtime_voice import RealtimeError,MODEL,VOICE,MAX_SESSION_SECONDS
from .local_auth import LocalAuth,LocalAuthError,LoginRateLimited
from .access_gate import MESSAGE as ACCESS_MESSAGE
from .vision import VisionError
from .local_voice import LocalVoiceError

MAX_BODY=2_000_000
ACCESS_PREFIX="/api/access/"
ACCESS_GET={"status","update/state"}
ACCESS_POST={"connect","poll","retry","disconnect","update/check","update/install"}
class HubServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=os.name!="nt"
    def server_bind(self):
        # POSIX reuse permits immediate rebind after TIME_WAIT, not a second
        # listener. On Windows do not enable SO_REUSEADDR (unsafe shared bind).
        if os.name=="nt" and hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

    def __init__(self,engine,web_dir,port=0,*,account_verifier=None):
        self.engine=engine
        self.web_dir=Path(web_dir)
        self.token=secrets.token_urlsafe(40)
        self.access_token=secrets.token_urlsafe(40)
        self._account_verifier=account_verifier
        self._access_cache={"configured":False,"pending":False}
        self.local_auth=LocalAuth(engine.store)
        from .branding import Branding
        self.branding=Branding(engine.store.directory,self.web_dir)
        super().__init__(("127.0.0.1",port),Handler)
        self.origin=f"http://127.0.0.1:{self.server_port}"
        self.host=f"127.0.0.1:{self.server_port}"
        def busy_extra():
            if getattr(engine,"registration_pending",False):return True
            if any(getattr(engine,name,None) and getattr(engine,name).busy() for name in ("resources","vision","local_voice")):return True
            ollama=getattr(engine,"ollama",None)
            job=getattr(ollama,"job",None)
            if isinstance(job,dict) and job.get("status")=="running":return True
            autonomy=getattr(engine,"autonomy",None)
            return bool(autonomy and any(j.get("status") in {"dispatching","running","paused","cancelling"} for j in autonomy.status().get("jobs",[])))
        self.github_update=GitHubUpdater(engine,self.web_dir.parent,self.server_port,busy_extra=busy_extra)
        engine.github_update=self.github_update
        engine.remote_update_ready=False
        # All normal supported entrypoints require online entitlement. A
        # verifier argument is a dependency-injection seam for isolated tests,
        # not a command-line setting or an externally callable bypass.
        engine.account_access_required=True
        engine.account_access=self.account_verified

    def account_verified(self):
        try:
            if self._account_verifier is not None:
                return self._account_verifier() is True
            hosted=getattr(self.engine,"hosted_mobile",None)
            return bool(hosted and hosted.access_verified() is True)
        except Exception:
            return False

    def access_status(self):
        hosted=getattr(self.engine,"hosted_mobile",None)
        # The relay may hold its lock while awaiting a bounded HTTPS response.
        # The recovery page and startup readiness must never wait on that lock.
        lock=getattr(hosted,"lock",None)
        acquired=not lock or lock.acquire(blocking=False)
        if acquired:
            try:
                state=hosted.settings() if hosted else {}
                pending=bool(state.get("pending_authorization"))
                url=state.get("verification_url")
                if not isinstance(url,str) or not re.fullmatch(r"https://patyhub\.digital\.log\.br/\?view=native_authorize&request=[a-f0-9]{32}",url):url=""
                self._access_cache={"configured":bool(state.get("configured") or state.get("enabled")),
                                    "pending":pending,"verification_url":url if pending else "",
                                    "message":str(state.get("message") or ACCESS_MESSAGE)[:500]}
            except Exception:pass
            finally:
                if lock:lock.release()
        verified=self.account_verified()
        # Do not expose cached identity, email, avatar, tokens or queue data
        # to the unauthenticated recovery screen.
        return {"ok":True,"verified":verified,**self._access_cache,"busy":not acquired,
                "message":("Conta confirmada." if verified else self._access_cache.get("message",ACCESS_MESSAGE))}

class Handler(BaseHTTPRequestHandler):
    server:HubServer
    protocol_version="HTTP/1.0"
    def log_message(self,format,*args):
        # No access logs containing credential data, URLs or tokens.
        pass
    def _headers(self,status,size,ctype,cookie=None):
        self.send_response(status)
        self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(size))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Permissions-Policy","microphone=(self), camera=(), geolocation=()")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        if cookie:self.send_header("Set-Cookie",cookie)
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self' https://api.openai.com; media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
    def _json(self,status,data,cookie=None):
        body=json.dumps(data,ensure_ascii=False,separators=(",",":")).encode("utf-8")
        self._headers(status,len(body),"application/json; charset=utf-8",cookie)
        self.wfile.write(body)
    def _origin_guard(self,required=False):
        hosts=self.headers.get_all("Host") or []
        if hosts!=[self.server.host]:
            self._json(403,{"ok":False,"error":"Host inválido. Use o endereço local mostrado pelo inicializador."})
            return False
        origins=self.headers.get_all("Origin") or []
        if (required or origins) and origins!=[self.server.origin]:
            self._json(403,{"ok":False,"error":"Origem não autorizada."})
            return False
        return True
    def _guard(self,api=False):
        if not self._origin_guard():
            return False
        if not self.server.account_verified():
            self._access_denied()
            return False
        if not self.server.local_auth.authenticated(self.headers):
            self._json(401,{"ok":False,"error":"Faça login na Central.","login_required":True})
            return False
        if api:
            tokens=self.headers.get_all("X-Paty-Token") or []
            if len(tokens)!=1 or not hmac.compare_digest(tokens[0].encode("utf-8"),self.server.token.encode("utf-8")):
                self._json(403,{"ok":False,"error":"Sessão local inválida. Recarregue a Central."})
                return False
        return True
    def _redirect(self,path="/"):
        self.send_response(303)
        self.send_header("Location",path)
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Length","0")
        self.end_headers()
    def _auth_static(self,file,ctype,marker=None,replacement=None):
        text=(self.server.web_dir/file).read_text(encoding="utf-8")
        if file in ("auth-login.html","auth-security.html","access.html"):
            import html
            text=text.replace("__PATY_BRAND_NAME__",html.escape(self.server.branding.current()["name"]))
        if marker:
            if marker not in text:raise RuntimeError("Missing security marker")
            text=text.replace(marker,replacement)
        body=text.encode("utf-8")
        self._headers(200,len(body),ctype)
        self.wfile.write(body)
    def _access_denied(self):
        self._json(403,{"ok":False,"error":ACCESS_MESSAGE,"account_required":True})

    def _access_guard(self,post=False):
        if not self._origin_guard(required=post):return False
        tokens=self.headers.get_all("X-Paty-Access") or []
        if len(tokens)!=1 or not hmac.compare_digest(tokens[0].encode("utf-8"),self.server.access_token.encode("utf-8")):
            self._json(403,{"ok":False,"error":"Sessão de recuperação inválida. Reabra a Central."})
            return False
        return True

    def _access_page(self):
        self._auth_static("access.html","text/html; charset=utf-8","__PATY_ACCESS_TOKEN__",self.server.access_token)

    def _access_get(self,path):
        if not self._access_guard():return
        action=path[len(ACCESS_PREFIX):]
        if action not in ACCESS_GET:
            self._json(404,{"ok":False,"error":"Operação de recuperação não encontrada."});return
        if action=="status":
            self._json(200,self.server.access_status())
        elif action=="update/state":
            self._json(200,self.server.github_update.state())

    def _access_post(self,path):
        if not self._access_guard(post=True):return
        action=path[len(ACCESS_PREFIX):]
        if action not in ACCESS_POST:
            self._json(404,{"ok":False,"error":"Operação de recuperação não encontrada."});return
        try:
            d=self._body()
            hosted=getattr(self.server.engine,"hosted_mobile",None)
            if action.startswith("update/"):
                if action=="update/check" and not d:
                    value=self.server.github_update.check()
                elif action=="update/install" and set(d)=={"challenge","commit","version"}:
                    value=self.server.github_update.install(d)
                else:raise EngineError("Dados de atualização inválidos.")
            else:
                if not hosted:raise EngineError("Serviço de conta indisponível. Reabra a Central.")
                if action=="connect" and set(d)=={"email","device_name","confirmed"} and d["confirmed"] is True:
                    if self.server.account_verified():raise EngineError("A conta já está confirmada. Gerencie a conexão dentro da Central.")
                    state=hosted.settings()
                    if state.get("configured") or state.get("enabled"):
                        raise EngineError("Já existe uma associação. Verifique o acesso ou autorize novamente.")
                    value=hosted.start_browser_enrollment(d["email"],d["device_name"],confirmed=True)
                elif action=="poll" and not d:
                    value=self.server.access_status() if self.server.account_verified() else hosted.poll_browser_enrollment()
                elif action=="retry" and not d:
                    if not self.server.account_verified():hosted.verify_entitlement()
                    value=self.server.access_status()
                elif action=="disconnect" and set(d)=={"confirmed"} and d["confirmed"] is True:
                    if self.server.account_verified():raise EngineError("Para desconectar a conta ativa, entre na Central.")
                    hosted.configure({"action":"disable"})
                    value=self.server.access_status()
                else:raise EngineError("Operação de recuperação inválida.")
                if not isinstance(value,dict):raise EngineError("Resposta de conexão inválida.")
                # Expose only the narrow browser authorization receipt. No
                # credentials, account data, or device tokens reach this page.
                value={k:v for k,v in value.items() if k in
                    {"ok","pending","verification_url","expires_in","interval","retry_after","account_verified","verified","configured","busy","message"}}
                if value.get("verification_url") and not re.fullmatch(r"https://patyhub\.digital\.log\.br/\?view=native_authorize&request=[a-f0-9]{32}",str(value["verification_url"])):
                    raise EngineError("Endereço de autorização inválido.")
            self._json(200,{"ok":True,**value})
        except (EngineError,RemoteError,UpdateError) as exc:
            self._json(400,{"ok":False,"error":str(exc)})
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception:
            self._json(500,{"ok":False,"error":"Não foi possível confirmar a conta. Confira a conexão e tente novamente."})

    def do_OPTIONS(self):
        self._json(405,{"ok":False,"error":"Método não permitido."})
    def do_GET(self):
        path=urlsplit(self.path).path
        api=path.startswith("/api/")
        if not self._origin_guard():
            return
        auth=self.server.local_auth
        try:
            # Brand images are public, also visible on the locked local login.
            if path in ("/brand/logo.png","/brand/icon.ico"):
                is_icon=path.endswith(".ico")
                body=self.server.branding.asset("icon" if is_icon else "logo").read_bytes()
                self._headers(200,len(body),"image/x-icon" if is_icon else "image/png")
                self.wfile.write(body);return
            if path.startswith(ACCESS_PREFIX):
                self._access_get(path);return
            if path=="/access.js":
                self._auth_static("access.js","text/javascript; charset=utf-8");return
            if path=="/access" or (path in ("/","/index.html","/memory.html","/login","/security") and not self.server.account_verified()):
                self._access_page();return
            if path in ("/auth.css","/auth-login.js"):
                file,ctype=("auth.css","text/css; charset=utf-8") if path=="/auth.css" else ("auth-login.js","text/javascript; charset=utf-8")
                self._auth_static(file,ctype);return
            if path=="/login":
                if auth.authenticated(self.headers):self._redirect();return
                self._auth_static("auth-login.html","text/html; charset=utf-8","__PATY_LOGIN_NONCE__",auth.login_nonce);return
            if path in ("/","/index.html","/memory.html","/security") and not auth.authenticated(self.headers):
                self._auth_static("auth-login.html","text/html; charset=utf-8","__PATY_LOGIN_NONCE__",auth.login_nonce);return
        except (BrokenPipeError,ConnectionResetError):return
        except Exception:
            self._json(500,{"ok":False,"error":"Falha local ao carregar o login."});return
        if not self._guard(api):
            return
        try:
            if path=="/api/session/status":
                self._json(200,{"ok":True,"verified":True});return
            if path=="/api/branding":
                self._json(200,{"ok":True,**self.server.branding.public()});return
            if path=="/manifest.json":
                identity=self.server.branding.public()
                manifest=json.loads((self.server.web_dir/"manifest.json").read_text(encoding="utf-8"))
                manifest.update(name=identity["name"],short_name=identity["name"],icons=[{"src":"/brand/logo.png","sizes":"192x192","type":"image/png"}])
                body=json.dumps(manifest,ensure_ascii=False).encode("utf-8")
                self._headers(200,len(body),"application/manifest+json");self.wfile.write(body);return
            if path=="/api/security/settings":
                self._json(200,{"ok":True,**auth.settings()});return
            if path=="/security":
                self._auth_static("auth-security.html","text/html; charset=utf-8","__PATY_TOKEN__",self.server.token);return
            if path=="/auth-security.js":
                self._auth_static("auth-security.js","text/javascript; charset=utf-8");return
            if path=="/api/v3/privacy":
                from .sandbox_runtime.browser_stream import gate
                self._json(200,{"blind":gate.blind});return
            if path=="/api/v3":
                from .workbench import summary
                self._json(200,summary(self.server.engine));return
            if path=="/api/appearance-settings":
                from .appearance_settings import get
                self._json(200,{"ok":True,**get(self.server.engine.store)});return
            if path=="/api/hosted-mobile/settings":
                hosted=getattr(self.server.engine,"hosted_mobile",None)
                self._json(200,{"ok":True,**(hosted.settings() if hosted else {"enabled":False,"available":False})});return
            if path=="/api/remote/settings":
                remote=getattr(self.server.engine,"remote_dashboard",None)
                self._json(200,remote.settings() if remote else {"enabled":False,"available":False});return
            if path=="/api/github-update/state":
                self._json(200,self.server.github_update.state());return
            if path=="/api/github-update/remote-state":
                hosted=getattr(self.server.engine,"hosted_mobile",None)
                self._json(200,{"ok":True,"update":hosted.remote_updates.local_state() if hosted else {}});return
            if path=="/api/autonomy":
                self._json(200,self.server.engine.autonomy.status());return
            if path=="/api/autonomy/configuration":
                self._json(200,self.server.engine.autonomy.configuration());return
            if path=="/api/autonomy/workflows":
                self._json(200,self.server.engine.autonomy.workflows());return
            if path=="/api/assistant/telemetry":
                from .assistant_telemetry import snapshot
                self._json(200,{"ok":True,**snapshot(self.server.engine.store.directory)});return
            if path=="/api/resources/status":
                self._json(200,{"ok":True,**self.server.engine.resources.status()});return
            if path=="/api/resources/progress":
                self._json(200,{"ok":True,**self.server.engine.resources.progress()});return
            if path=="/api/vision/routes":
                self._json(200,{"ok":True,**self.server.engine.vision.routes()});return
            if path=="/api/local-voice/playback":
                self._json(200,{"ok":True,**self.server.engine.local_voice.playback_status()});return
            if path=="/api/local-voice/status":
                self._json(200,{"ok":True,**self.server.engine.local_voice.status()});return
            if path=="/api/ollama/status":
                self._json(200,self.server.engine.ollama.status());return
            if path=="/api/realtime/accounts":
                accounts=self.server.engine.realtime.available()
                from .voice_catalog import REALTIME_VOICES
                self._json(200,{"available":bool(accounts),"accounts":accounts,"model":MODEL,"voice":VOICE,"voices":list(REALTIME_VOICES),"max_session_seconds":MAX_SESSION_SECONDS});return
            if path=="/api/consent/providers":
                self._json(200,{"providers":self.server.engine.consent.list()});return
            if path=="/api/state":
                engine=self.server.engine
                engine.ollama.auto_prepare()
                self._json(200,{**engine.public_state(),"local_bootstrap":engine.ollama.bootstrap_status()});return
            if path.startswith("/api/missions/"):
                id=path.rsplit("/",1)[-1]
                self._json(200,self.server.engine.mission_detail(id));return
            if path=="/api/operator/model-fallback":
                self._json(200,self.server.engine.model_pool.public());return
            if path=="/api/operator/computer/settings":
                self._json(200,self.server.engine.computer_consent.current());return
            if path=="/api/operator/windows":
                from .operator_tools import list_desktop_windows
                self._json(200,{"windows":list_desktop_windows()});return
            if path.startswith("/api/operator/"):
                self._json(200,self.server.engine.operator.detail(path.rsplit("/",1)[-1]));return
            if path=="/api/chat/profile":
                self._json(200,self.server.engine.chat.profile());return
            if path.startswith("/api/chat/"):
                id=path.rsplit("/",1)[-1]
                self._json(200,self.server.engine.chat.detail(id));return
            static={"/":("index.html","text/html; charset=utf-8"),
                    "/index.html":("index.html","text/html; charset=utf-8"),
                    "/style.css":("style.css","text/css; charset=utf-8"),
                    "/favicon.svg":("favicon.svg","image/svg+xml"),
                    "/app.js":("app.js","text/javascript; charset=utf-8"),
                    "/ollama_inapp.js":("ollama_inapp.js","text/javascript; charset=utf-8"),
                    "/resource-center.js":("resource-center.js","text/javascript; charset=utf-8"),
                    "/resource-center.css":("resource-center.css","text/css; charset=utf-8"),
                    "/local-voice.js":("local-voice.js","text/javascript; charset=utf-8"),
                    "/vision.js":("vision.js","text/javascript; charset=utf-8"),
                    "/vision.css":("vision.css","text/css; charset=utf-8"),
                    "/autonomy.js":("autonomy.js","text/javascript; charset=utf-8"),
                    "/workflows.css":("workflows.css","text/css; charset=utf-8"),
                    "/update.js":("update.js","text/javascript; charset=utf-8"),
                    "/remote-settings.js":("remote-settings.js","text/javascript; charset=utf-8")}
            static.update({"/memory.html":("index.html","text/html; charset=utf-8"),
                "/hub.js":("hub.js","text/javascript; charset=utf-8"),
                "/avatar_stage.js":("avatar_stage.js","text/javascript; charset=utf-8"),
                "/neural-orb.js":("neural-orb.js","text/javascript; charset=utf-8"),
                "/neural-humanoid.js":("neural-humanoid.js","text/javascript; charset=utf-8"),
                "/hub.css":("hub.css","text/css; charset=utf-8"),
                "/manifest.json":("manifest.json","application/manifest+json")})
            if path in static:
                file,ctype=static[path]
                text=(self.server.web_dir/file).read_text(encoding="utf-8")
                if file in ("index.html","memory.html"):
                    if "__PATY_TOKEN__" not in text:
                        raise RuntimeError("Missing token marker")
                    text=text.replace("__PATY_TOKEN__",self.server.token).replace("__PATY_VERSION__",__version__)
                body=text.encode("utf-8")
                self._headers(200,len(body),ctype)
                self.wfile.write(body);return
            self._json(404,{"ok":False,"error":"Página não encontrada."})
        except (EngineError,StoreError,ProviderError,ActionError,ChatError,OperatorError,RealtimeError,UpdateError,RemoteError,VisionError,LocalVoiceError) as e:
            self._json(400,{"ok":False,"error":str(e)})
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception:
            self._json(500,{"ok":False,"error":"Falha local ao carregar a Central."})
    def _body(self):
        if self.headers.get("Content-Type","").split(";",1)[0].strip().lower()!="application/json":
            raise EngineError("Use application/json.")
        try:
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length") or [])!=1:
                raise ValueError()
            length=int(self.headers["Content-Length"])
            path=urlsplit(self.path).path
            limit=16_000_000 if path=="/api/chat/profile" else 16000 if path.startswith(ACCESS_PREFIX) else MAX_BODY
            if not 0<length<=limit:
                raise ValueError()
        except (KeyError,ValueError,TypeError):
            raise EngineError("Tamanho da solicitação inválido.") from None
        try:
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):
                raise ValueError()
            return data
        except (ValueError,UnicodeError,RecursionError):
            raise EngineError("JSON inválido.") from None
    def do_POST(self):
        path=urlsplit(self.path).path
        if path.startswith(ACCESS_PREFIX):
            self._access_post(path);return
        if path=="/api/security/login":
            if not self._origin_guard(required=True):return
            if not self.server.account_verified():self._access_denied();return
            try:
                d=self._body()
                nonce=self.headers.get_all("X-Paty-Login") or []
                cookie=self.server.local_auth.login(d.get("username"),d.get("password"),nonce[0] if len(nonce)==1 else "")
                self._json(200,{"ok":True},cookie);return
            except LoginRateLimited as e:
                self._json(429,{"ok":False,"error":str(e)});return
            except LocalAuthError as e:
                self._json(401,{"ok":False,"error":str(e)});return
            except EngineError as e:
                self._json(400,{"ok":False,"error":str(e)});return
            except (BrokenPipeError,ConnectionResetError):return
            except Exception:
                self._json(500,{"ok":False,"error":"Não foi possível entrar agora."});return
        if not self._guard(True):
            return
        try:
            d=self._body()
            if not self.server.account_verified():self._access_denied();return
            e=self.server.engine
            value={"ok":True}
            if e.closing:raise EngineError("A Central está encerrando para atualizar; aguarde sua reabertura.")
            if path in ("/api/security/configure","/api/security/logout"):
                if not self._origin_guard(required=True):return
                if path.endswith("/configure"):
                    # Re-check the session immediately before changing security.
                    if not self.server.local_auth.authenticated(self.headers):
                        self._json(401,{"ok":False,"error":"Faça login na Central.","login_required":True});return
                    new,cookie=self.server.local_auth.configure(d)
                    self._json(200,{"ok":True,**new},cookie);return
                cookie=self.server.local_auth.logout(self.headers)
                self._json(200,value,cookie);return
            elif path=="/api/v3":
                from .workbench import handle
                value.update(handle(e,d))
            elif path=="/api/system/uninstall":
                from .windows_uninstall import launch
                if self.server.github_update.active:raise EngineError("Aguarde a atualização terminar.")
                value.update(launch(self.server.web_dir.parent,e.store.directory,d))
            elif path=="/api/appearance-settings":
                if not self._origin_guard(required=True):return
                from .appearance_settings import save
                if set(d)!={"values","expected_revision"}:raise EngineError("Configuração inválida.")
                value.update(save(e.store,d["values"],expected_revision=d["expected_revision"]))
            elif path=="/api/hosted-mobile/settings":
                if d.get("action") in ("account_profile","account_profile_save","account_avatar_upload","account_avatar_remove","remote_defaults","remote_power") and not self._origin_guard(required=True):return
                hosted=getattr(e,"hosted_mobile",None)
                if not hosted:raise EngineError("Acesso próprio indisponível.")
                value.update(hosted.configure(d))
            elif path=="/api/remote/settings":
                remote=getattr(e,"remote_dashboard",None)
                if not remote:raise EngineError("O painel móvel não está disponível.")
                value.update(remote.configure(d))
            elif path=="/api/github-update/configure":
                value.update(self.server.github_update.configure(d))
            elif path=="/api/github-update/check":
                value.update(self.server.github_update.check())
            elif path=="/api/github-update/install":
                value.update(self.server.github_update.install(d))
            elif path=="/api/autonomy/configure":
                value.update(e.autonomy.configure(d))
            elif path=="/api/autonomy/enqueue":
                value.update(e.autonomy.enqueue(d))
            elif path=="/api/autonomy/workstation":
                value.update(e.autonomy.workstation(d))
            elif path=="/api/autonomy/control":
                value.update(e.autonomy.control(d))
            elif path=="/api/autonomy/pause_queue":
                value.update(e.autonomy.pause_queue(d))
            elif path=="/api/autonomy/template/save":
                value.update(e.autonomy.save_template(d))
            elif path=="/api/autonomy/template/delete":
                value.update(e.autonomy.delete_template(d))
            elif path=="/api/autonomy/workflow/launch":
                value.update(e.autonomy.launch_workflow(d))
            elif path=="/api/autonomy/workflow/cancel":
                value.update(e.autonomy.cancel_workflow(d))
            elif path in {"/api/resources/start","/api/resources/cancel","/api/local-voice/transcribe","/api/local-voice/synthesize","/api/local-voice/cancel","/api/vision/prepare","/api/vision/analyze","/api/vision/cancel"}:
                if not self._origin_guard(required=True):return
                # Only the authenticated local shell has access to resource
                # installation, microphone data and screen frames. No bridge.
                operations={"/api/resources/start":e.resources.start,"/api/resources/cancel":e.resources.cancel,
                    "/api/local-voice/transcribe":e.local_voice.transcribe,"/api/local-voice/synthesize":e.local_voice.synthesize,"/api/local-voice/cancel":e.local_voice.cancel,
                    "/api/vision/prepare":e.vision.prepare,"/api/vision/analyze":e.vision.analyze,"/api/vision/cancel":e.vision.cancel}
                try:value.update(operations[path](d))
                except ValueError as exc:raise EngineError(str(exc)) from None
                if not self.server.account_verified():self._access_denied();return
            elif path=="/api/ollama/start":
                try:
                    with e.lock:
                        if e.closing:raise EngineError("A Central está encerrando.")
                        if e.resources.busy():raise EngineError("Já existe uma preparação em andamento.")
                        value["job_id"]=e.ollama.start(d.get("approve"),d.get("approve_install"),d.get("model"),approve_quality=d.get("approve_quality") is True)
                except ValueError as exc:raise EngineError(str(exc)) from None
            elif path in {"/api/ollama/job","/api/ollama/cancel"}:
                try:value.update(e.ollama.job_status(d["job_id"],cancel=path.endswith("/cancel")))
                except ValueError as exc:raise EngineError(str(exc)) from None
            elif path=="/api/realtime/prepare":
                value.update(e.realtime.prepare(d["provider_id"],d.get("preferences")))
            elif path=="/api/realtime/start":
                value.update(e.realtime.start(d["provider_id"],d["consent_key"],d.get("approve")))
            elif path=="/api/realtime/stop":
                value.update(e.realtime.stop(d["session_id"]))
            elif path=="/api/consent/providers":
                value["providers"]=e.consent.save(d)
            elif path=="/api/operator/model-fallback/discover":
                value.update(e.model_pool.discover(d["provider_id"]))
            elif path=="/api/operator/model-fallback":
                value.update(e.model_pool.save(d))
            elif path=="/api/operator/computer/settings":
                value.update(e.computer_consent.save(d))
            elif path=="/api/operator/prepare":
                value.update(e.operator.prepare(d))
            elif path=="/api/operator/start":
                e.operator.start(d)
            elif path=="/api/operator/status":
                value.update(e.operator.detail(d["id"]))
            elif path=="/api/operator/cancel":
                value.update(e.operator.cancel(d["id"]))
            elif path=="/api/chat/search":
                if set(d)!={"query"}:raise EngineError("Busca inválida.")
                self._json(200,{"ids":self.server.engine.chat.search(d["query"])});return
            elif path=="/api/chat/create":
                value["id"]=e.chat.create(d.get("title",""))
            elif path=="/api/chat/delete":
                value.update(e.chat.delete(d["id"]))
            elif path=="/api/chat/profile":
                value["profile"]=e.chat.profile_save(d)
            elif path=="/api/chat/prepare":
                value.update(e.chat.prepare(d["id"],d.get("text"),d.get("brain"),voice=d.get("voice") is True,voice_style=d.get("voice_style","natural"),voice_maturity=d.get("voice_maturity","neutral")))
            elif path=="/api/chat/instant":
                value.update(e.chat.instant(d["id"],d.get("text")))
            elif path=="/api/ollama/bootstrap":
                if not self._origin_guard(required=True):return
                if type(d.get("enabled")) is not bool:raise EngineError("Escolha se deseja preparar a IA automaticamente.")
                value.update(e.ollama.set_auto_enabled(d["enabled"]))
            elif path=="/api/chat/send":
                value["job_id"]=e.chat.send(d)
            elif path=="/api/chat/status":
                value.update(e.chat.status(d["id"],d["job_id"]))
            elif path=="/api/chat/cancel":
                value.update(e.chat.status(d["id"],d["job_id"],cancel=True))
            elif path=="/api/chat/mission/prepare":
                value.update(e.chat.mission_prepare(d))
            elif path=="/api/provider/save":
                value["id"]=e.provider_save(d)
            elif path=="/api/provider/discover":
                value.update(e.provider_discover(d))
            elif path=="/api/provider/test":
                value.update(e.provider_test(d))
            elif path=="/api/provider/test/start":
                value["job_id"]=e.provider_test_start(d)
            elif path=="/api/provider/test/status":
                value.update(e.provider_test_status(d["job_id"]))
            elif path=="/api/provider/test/cancel":
                value.update(e.provider_test_status(d["job_id"],cancel=True))
            elif path=="/api/provider/resolve":
                value["provider"]=e.provider_resolve(d["id"],refresh=True)
            elif path=="/api/mission/prepare":
                value.update(e.mission_prepare(d["id"]))
            elif path=="/api/agent/save":
                value["id"]=e.agent_save(d)
            elif path=="/api/agent/delete":
                e.agent_delete(d["id"])
            elif path=="/api/mission/create":
                value["id"]=e.mission_create(d)
            elif path=="/api/mission/quick_prepare":
                value.update(e.mission_quick_prepare(d.get("objective")))
            elif path=="/api/mission/settings":
                e.mission_settings(d)
            elif path=="/api/mission/start":
                e.start(d["id"],d["objective"],d.get("approve_egress"),d.get("approved_providers"),d.get("standing"))
            elif path=="/api/mission/pause":
                e.pause(d["id"])
            elif path=="/api/mission/resume":
                e.resume(d["id"])
            elif path=="/api/mission/cancel":
                e.cancel(d["id"])
            elif path=="/api/action/preview":
                value["preview"]=e.preview(d["mission_id"],d["action_id"])
            elif path=="/api/action/execute":
                value["result"]=e.execute(d["mission_id"],d["action_id"],d.get("approved"),d.get("expected_hash"))
            elif path=="/api/action/reject":
                e.reject(d["mission_id"],d["action_id"])
            elif path=="/api/action/context":
                e.add_context(d["mission_id"],d["action_id"],d.get("approved"))
            elif path=="/api/context/clear":
                e.clear_context(d["mission_id"])
            elif path=="/api/action/manual":
                value["id"]=e.add_manual(d["mission_id"],d)
            elif path=="/api/command/check":
                from .intent import command_route
                value.update(command_route(d.get("text")))
            elif path=="/api/mission/open_folder":
                value["path"]=e.mission_open_folder(d["id"])
            elif path=="/api/mission/export":
                value["path"]=e.export(d["id"],d["output"],d.get("approved"))
            else:
                self._json(404,{"ok":False,"error":"Operação não encontrada."});return
            self._json(200,value)
        except LoginRateLimited as exc:
            self._json(429,{"ok":False,"error":str(exc)})
        except LocalAuthError as exc:
            self._json(400,{"ok":False,"error":str(exc)})
        except (EngineError,StoreError,ProviderError,ActionError,ChatError,OperatorError,RealtimeError,UpdateError,RemoteError,VisionError,LocalVoiceError) as exc:
            self._json(400,{"ok":False,"error":str(exc)})
        except (KeyError,ValueError,TypeError):
            self._json(400,{"ok":False,"error":"Dados incompletos ou inválidos."})
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception:
            self._json(500,{"ok":False,"error":"Falha local. Não repita uma ação com efeito externo sem verificar seu resultado."})
