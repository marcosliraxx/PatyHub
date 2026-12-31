"""A private, narrowly scoped mobile dashboard. Never proxy the Central API.

Tailscale Serve supplies HTTPS and verified user identity. A separately paired
device gets limited access to the existing autonomy queue, not a Windows
credential or a generic API/desktop proxy. The listener is loopback only.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import threading
import time
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .store import StoreError, now
from .access_gate import account_allowed,MESSAGE as ACCESS_MESSAGE

SERVICE_PORT = 8765
HTTPS_PORT = 8443
PAIR_TTL = 600
SESSION_TTL = 30 * 86400
PREVIEW_TTL = 30
MAX_PREVIEW = 2_000_000
MAX_SESSIONS = 6
CONFIG_ID = "private-mobile-dashboard"
COOKIE_NAME = "__Host-paty-mobile"
DOCS_URL = "https://tailscale.com/download"
_HOST = re.compile(r"[a-z0-9](?:[a-z0-9.-]{1,247}[a-z0-9])?\.ts\.net\Z", re.I)
_TOKEN = re.compile(r"[A-Za-z0-9_-]{24,128}\Z")
_SECRETS = re.compile(
    r"(?i)(?:sk-(?:proj-|or-v1-)?[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9_-]{20,}|"
    r"AIza[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_-]{25,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"Bearer\s+[A-Za-z0-9_.-]{20,}|(?:password|senha|api[_ -]?key|token|secret)\s*[:=]\s*[^\s,;]{5,})"
)
_ALLOWED_QUEUE_ACTIONS = {"cancel", "pause", "resume"}

def _submit_allowed(policy, kind):
    if not policy.get("enabled"):
        return False
    # Pausing the dispatcher is not revoking permission. The queue service
    # independently validates the actual policy again and permits queuing.
    if kind=="computer":
        return bool(policy.get("allow_computer") and (policy.get("can_computer") or
            (policy.get("paused") and policy.get("computer_reason")=="")))
    return bool(policy.get("can_dispatch") or (policy.get("paused") and policy.get("reason")==""))


class RemoteError(ValueError):
    pass

def _digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()

def _clean(value, limit=1000):
    """Show bounded text only. Known token formats are redacted; user still
    explicitly consents to seeing the task contents on their paired phone."""
    return _SECRETS.sub("[redigido]", str(value or "")[:limit])

def _read_status(data, target, port=HTTPS_PORT):
    """Inspect Tailscale CLI JSON. Only our exact private HTTPS proxy qualifies.
    Conflicting configurations are never overwritten."""
    if not isinstance(data, dict):
        return "unavailable"
    tcp, web, funnel = (data.get(k) or {} for k in ("TCP", "Web", "AllowFunnel"))
    if not all(isinstance(x, dict) for x in (tcp, web, funnel)):
        return "unavailable"
    key = str(port)
    for nested in (data.get("Foreground") or {},data.get("Services") or {}):
        if not isinstance(nested,dict):
            return "unavailable"
        for scope in nested.values():
            if not isinstance(scope,dict):
                continue
            if key in (scope.get("TCP") or {}) or any(
                isinstance(k,str) and k.rsplit(":",1)[-1]==key for k in (scope.get("Web") or {})
            ):
                return "conflict"
    matching_web = {k:v for k,v in web.items() if isinstance(k,str) and k.rsplit(":",1)[-1] == key}
    if any(v for k,v in funnel.items() if isinstance(k,str) and k.rsplit(":",1)[-1] == key):
        return "public"
    if key not in tcp and not matching_web:
        return "free"
    conf=tcp.get(key)
    if not isinstance(conf,dict) or conf.get("HTTPS") is not True or any(
        v for k,v in conf.items() if k != "HTTPS"
    ) or len(matching_web) != 1:
        return "conflict"
    proxy = next(iter(matching_web.values()))
    handlers = proxy.get("Handlers",{}) if isinstance(proxy,dict) else {}
    if not isinstance(handlers,dict) or set(handlers) != {"/"}:
        return "conflict"
    rule = handlers["/"]
    if not isinstance(rule,dict) or rule.get("Proxy") not in {target, target+"/"} or any(
        v for k,v in rule.items() if k != "Proxy"
    ):
        return "conflict"
    return "private"

class TailscaleBridge:
    def __init__(self, local_port, runner=None):
        self.local_port=local_port
        self.target=f"http://127.0.0.1:{local_port}"
        self.runner=runner or self._run

    def executable(self):
        if os.name == "nt":
            # Avoid invoking an arbitrary tailscale.exe from the current folder
            # or a writable PATH entry. The normal official install lives here.
            for root in {os.environ.get("ProgramW6432",""),os.environ.get("ProgramFiles",r"C:\Program Files")}:
                if not root:
                    continue
                candidate=Path(root)/"Tailscale"/"tailscale.exe"
                if candidate.is_file():
                    return str(candidate)
            return None
        return shutil.which("tailscale")

    def _run(self, args, timeout=4):
        exe=self.executable()
        if not exe:
            raise FileNotFoundError("tailscale")
        options={"stdin":subprocess.DEVNULL,"stdout":subprocess.PIPE,"stderr":subprocess.PIPE,
                 "check":False,"timeout":timeout,"encoding":"utf-8","errors":"replace"}
        if os.name=="nt":
            options["creationflags"]=getattr(subprocess,"CREATE_NO_WINDOW",0)
        return subprocess.run([exe,*args],**options)

    def _json(self, args):
        result=self.runner(args,4)
        if result.returncode:
            raise RemoteError("O Tailscale não respondeu.")
        if len(result.stdout)>2_000_000:
            raise RemoteError("Resposta de configuração inválida.")
        return json.loads(result.stdout)

    def inspect(self):
        base={"connected":False,"private":False,"state":"unavailable","url":"","owner":"","message":""}
        try:
            data=self._json(["status","--json"])
            if not isinstance(data,dict) or data.get("BackendState")!="Running":
                return {**base,"state":"signin_required","message":"Entre no Tailscale deste computador."}
            myself=data.get("Self",{})
            dns=str(myself.get("DNSName","")).rstrip(".").lower()
            users=data.get("User",{})
            owner=str(users.get(str(myself.get("UserID")),{}).get("LoginName","")).casefold()
            if not _HOST.fullmatch(dns) or not owner or len(owner)>320 or any(ord(c)<32 for c in owner):
                return {**base,"state":"signin_required","message":"Não foi possível identificar a conta e o DNS privado do computador."}
            authority=f"{dns}:{HTTPS_PORT}"
            url="https://"+authority
            base.update(connected=True,url=url,owner=owner)
            config=self._json(["serve","status","--json"])
            state=_read_status(config,self.target)
            # The handler must belong to the expected DNS identity.
            expected=(config.get("Web") or {}).get(authority) if isinstance(config,dict) else None
            if state=="private" and not isinstance(expected,dict):
                state="conflict"
            messages={
                "private":"Conexão privada configurada no Tailscale. Verifique no celular.",
                "free":"Tailscale conectado; a Central ainda não está compartilhada.",
                "conflict":"A porta HTTPS 8443 já pertence a outro serviço ou configuração.",
                "public":"A porta HTTPS 8443 está pública. Desative o Funnel para essa porta antes de configurar.",
                "unavailable":"Não foi possível conferir com segurança a configuração do Serve.",
            }
            return {**base,"state":state,"private":state=="private","message":messages[state]}
        except FileNotFoundError:
            return {**base,"state":"not_installed","message":"Instale e entre no Tailscale neste computador e no celular."}
        except (RemoteError,ValueError,TypeError,KeyError,OSError,AttributeError,subprocess.SubprocessError):
            return {**base,"message":"Não foi possível verificar o Tailscale. Confira se está instalado, conectado e com MagicDNS/HTTPS habilitados."}

    def activate(self):
        current=self.inspect()
        if current["private"]:
            return current
        if current["state"]!="free":
            raise RemoteError(current["message"])
        try:
            result=self.runner(["serve","--bg",f"--https={HTTPS_PORT}",self.target],12)
        except (OSError,subprocess.SubprocessError):
            raise RemoteError("Não foi possível configurar o Serve. Ative HTTPS em DNS no painel Tailscale; se persistir, use o comando privado indicado em Terminal como administrador.") from None
        # Do not log/return CLI output; it may contain a private login URL.
        current=self.inspect()
        if result.returncode or not current["private"]:
            raise RemoteError(
                "A conexão privada ainda não foi confirmada. Pode ser necessário habilitar HTTPS no Tailscale e executar o comando mostrado, em um Terminal de Administrador."
            )
        return current

# A deliberately restrictive screenshot of a known isolated browser page.
# No native desktop capture, browser profiles, windows, audio or credentials.
# The DOM check is read-only; masks exclude all inputs and non-text surfaces.
_PREVIEW_INSPECT = r"""
() => {
  const body = document.body;
  if (!body) return null;
  const text = body.innerText || "";
  if (text.length > 60000) return null;
  return {
    url: location.href, title: document.title || "", text,
    suspicious: !!document.querySelector('input[type="password"],input[type="email"],input[type="tel"],input[autocomplete*="password"],input[autocomplete="one-time-code"],input[autocomplete*="cc-"],iframe,frame,object,embed'),
    count: document.querySelectorAll('*').length
  }
}
"""
_PREVIEW_SENSITIVE = re.compile(r"(?i)password|senha|passcode|secret|otp|token|captcha|session|auth|api.?key|credit.?card|cart[aã]o|cvv|\bpin\b|login|entrar|sign.?in|register|cadastro|\be.?mail\b|telefone|phone")
_PREVIEW_MASK = "input,textarea,select,button,[contenteditable],img,svg,canvas,video,audio,iframe,frame,object,embed"
_PREVIEW_STYLE = r"""
* { background-image: none !important; }
*::before,*::after { content: none !important; }
input,textarea,select,button,[contenteditable],img,svg,canvas,video,audio,iframe,frame,object,embed {
  visibility: hidden !important;
}
"""

from .sandbox_runtime.browser_stream import gate
def _capture_browser(session):
    with gate.cv:
        if gate.blind:return None
        return _capture_visible(session)

def _capture_visible(session):
    # Called by the same sync Playwright worker, never from the HTTP thread.
    from .operator_tools import _Browser
    backend=getattr(session,"_backend",None) or getattr(session,"_active",None)
    if not isinstance(backend,_Browser):
        return None
    page=backend.page
    if page is None or len(backend.context.pages)!=1 or len(page.frames)!=1:
        return None
    def observe():
        session._gate()
        backend.session._gate()
        backend._allowed(page.url)
        parts=urlsplit(page.url)
        # Query strings or fragments might carry secrets; don't preview them.
        if parts.query or parts.fragment or parts.username or parts.password:
            return None
        state=page.evaluate(_PREVIEW_INSPECT)
        if not isinstance(state,dict) or state.get("url")!=page.url or state.get("suspicious") or len(page.frames)!=1 or len(backend.context.pages)!=1:
            return None
        sample=state.get("title","")+"\n"+state.get("text","")+"\n"+parts.path
        if _PREVIEW_SENSITIVE.search(sample) or _SECRETS.search(sample):
            return None
        return state
    before=observe()
    if not before:
        return None
    raw=page.screenshot(type="png",full_page=False, timeout=2500,animations="disabled",caret="hide",
                        mask=[page.locator(_PREVIEW_MASK)],style=_PREVIEW_STYLE)
    after=observe()
    if before!=after or not isinstance(raw,bytes) or not raw.startswith(b"\x89PNG\r\n\x1a\n") or not 32<=len(raw)<=MAX_PREVIEW:
        return None
    return raw

class _Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True

    def __init__(self, dashboard, port):
        self.dashboard=dashboard
        super().__init__(("127.0.0.1",port),_Handler)

class RemoteDashboard:
    """Owner management is called exclusively via the existing local API guard."""
    def __init__(self, engine, web_dir, port=SERVICE_PORT, bridge=None, clock=time.time):
        self.engine=engine
        self.store=engine.store
        self.web_dir=Path(web_dir)
        self.clock=clock
        self.lock=threading.RLock()
        self.pair_digest=None
        self.pair_expires=0
        self.attempts=[]
        self._rates=[]
        self._net=None
        self._net_checked=-1e20
        self.preview=None
        self.preview_generation=0
        self.live=None
        self.server=None
        self.thread=None
        self.bridge=bridge
        self.error=""
        try:
            self.server=_Server(self,port)
        except OSError:
            self.error="A porta local do painel móvel já está em uso."
        if self.bridge is None:
            self.bridge=TailscaleBridge(self.server.server_port if self.server else port)
        if self.server:
            self.thread=threading.Thread(target=self.server.serve_forever,name="PatyHub-Mobile",daemon=True)
            self.thread.start()

    def _record(self):
        try:
            return self.store.get("remote",CONFIG_ID)
        except StoreError:
            return {"id":CONFIG_ID,"enabled":False,"url":"","owner":"","sessions":[]}

    def _write(self, values):
        try:
            return self.store.modify("remote", CONFIG_ID, lambda d:d.update(values))
        except StoreError:
            return self.store.create("remote", {"id":CONFIG_ID,**values})

    def _network(self, fresh=False):
        if fresh or self._net is None or self.clock()-self._net_checked>=8:
            self._net=self.bridge.inspect()
            self._net_checked=self.clock()
        return self._net

    def settings(self):
        with self.lock:
            rec=self._record()
            network=self._network(fresh=True) if self.server else {"private":False,"connected":False,"state":"unavailable","message":self.error,"url":"","owner":""}
            ready=bool(self.server and rec.get("enabled") and network["private"] and
                       network["url"]==rec.get("url") and network["owner"]==rec.get("owner"))
            return {
                "enabled":bool(rec.get("enabled")),
                "ready":ready,
                "connected":network["connected"],
                "tailscale_state":network["state"],
                "message":network["message"],
                "url":network.get("url","") if network["private"] else "",
                "pairing_pending":bool(self.pair_digest and self.clock()<self.pair_expires),
                "paired_devices":sum(1 for x in rec.get("sessions",[]) if x.get("expires",0)>self.clock()),
                "download_url":DOCS_URL,
                "serve_command":f"tailscale serve --bg --https={HTTPS_PORT} {self.bridge.target}",
                "raw_screen":False,
                "browser_preview_enabled":bool(rec.get("browser_preview")),
                "service_available":bool(self.server),
            }

    def configure(self, data):
        """Local only. A new pairing secret is returned once, never saved or put
        in the URL; revocation and disable delete every token digest."""
        if not isinstance(data,dict):
            raise RemoteError("Configuração inválida.")
        action=data.get("action")
        with self.lock:
            if action in ("preview_on","preview_off"):
                rec=self._record()
                if action=="preview_on" and (data.get("confirmed") is not True or not self.settings()["ready"]):
                    raise RemoteError("Confirme localmente o compartilhamento opcional de imagens somente do navegador público isolado.")
                self.preview_generation+=1
                self.preview=None
                self._write({**rec,"browser_preview":action=="preview_on"})
                return self.settings()
            if action in ("disable","revoke"):
                self.preview_generation+=1
                self.preview=None
                self.pair_digest=None
                self.pair_expires=0
                rec=self._record()
                self._write({**rec,"enabled":False if action=="disable" else rec.get("enabled",False),
                             "sessions":[],"browser_preview":False})
                return self.settings()
            if action not in {"enable","pair","refresh"}:
                raise RemoteError("Operação inválida.")
            if action=="refresh":
                return self.settings()
            if not self.server:
                raise RemoteError(self.error or "Painel local indisponível.")
            if action=="enable":
                if data.get("confirmed") is not True:
                    raise RemoteError("Confirme no computador o compartilhamento privado com o celular.")
                network=self.bridge.activate()
                self._net=network
                self._net_checked=self.clock()
                if not network["private"] or not network.get("url") or not network.get("owner"):
                    raise RemoteError("A conexão privada não foi confirmada.")
                rec=self._record()
                sessions=rec.get("sessions",[]) if rec.get("enabled") and rec.get("owner")==network["owner"] and rec.get("url")==network["url"] else []
                self._write({"enabled":True,"url":network["url"],"owner":network["owner"],"sessions":sessions,
                             "browser_preview":bool(sessions and rec.get("browser_preview"))})
            elif not self.settings()["ready"]:
                raise RemoteError("Ative a conexão privada primeiro.")
            token=secrets.token_urlsafe(18)
            self.pair_digest=_digest(token)
            self.pair_expires=self.clock()+PAIR_TTL
            self.attempts=[]
            return {**self.settings(),"pairing_code":token,"pairing_expires_seconds":PAIR_TTL}

    def _access(self, handler):
        if not account_allowed(self.engine):raise RemoteError(ACCESS_MESSAGE)
        rec=self._record()
        if not rec.get("enabled"):
            raise RemoteError("O painel móvel está desativado.")
        net=self._network()
        if not net.get("private") or net.get("url")!=rec.get("url") or net.get("owner")!=rec.get("owner"):
            raise RemoteError("A conexão privada não está confirmada.")
        host=urlsplit(rec["url"]).netloc
        hosts=handler.headers.get_all("Host") or []
        if hosts != [host]:
            raise RemoteError("Endereço privado inválido.")
        login=handler.headers.get_all("Tailscale-User-Login") or []
        if len(login)!=1 or login[0].casefold()!=rec["owner"]:
            raise RemoteError("Acesso exclusivo da conta Tailscale do proprietário.")
        origins=handler.headers.get_all("Origin") or []
        if handler.command=="POST":
            if origins != [rec["url"]]:
                raise RemoteError("Origem da solicitação inválida.")
        elif origins and origins != [rec["url"]]:
            raise RemoteError("Origem da solicitação inválida.")
        return rec

    def allow_request(self, handler):
        with self.lock:
            rec=self._access(handler)
            t=self.clock()
            self._rates=[ts for ts in self._rates if ts>=t-60]
            if len(self._rates)>=180:
                raise RemoteError("Limite de solicitações; aguarde.")
            self._rates.append(t)
            return rec

    def pair(self, code, handler):
        with self.lock:
            rec=self._access(handler)
            t=self.clock()
            self.attempts=[ts for ts in self.attempts if ts>=t-600]
            if len(self.attempts)>=8:
                raise RemoteError("Muitas tentativas. Gere um novo código no computador.")
            self.attempts.append(t)
            if (not isinstance(code,str) or not _TOKEN.fullmatch(code) or not self.pair_digest or
                self.pair_expires<=t or not hmac.compare_digest(self.pair_digest,_digest(code))):
                raise RemoteError("Código de pareamento inválido, expirado ou já usado.")
            token=secrets.token_urlsafe(32)
            csrf=secrets.token_urlsafe(32)
            sessions=[x for x in rec.get("sessions",[]) if x.get("expires",0)>t][-MAX_SESSIONS+1:]
            sessions.append({"digest":_digest(token),"csrf":csrf,"expires":t+SESSION_TTL})
            self._write({**rec,"sessions":sessions})
            self.pair_digest=None
            self.pair_expires=0
            self.attempts=[]
            return token

    def _session(self, handler):
        rec=self._access(handler)
        cookies=handler.headers.get_all("Cookie") or []
        try:
            if len(cookies)!=1:
                return rec,None
            cookie=SimpleCookie()
            cookie.load(cookies[0])
            token=cookie[COOKIE_NAME].value
        except (CookieError,KeyError,ValueError):
            return rec,None
        if not _TOKEN.fullmatch(token):
            return rec,None
        digest=_digest(token)
        return rec,next((x for x in rec.get("sessions",[]) if x.get("expires",0)>self.clock() and
                         hmac.compare_digest(str(x.get("digest","")),digest)),None)

    def session(self, handler, csrf_required=False):
        with self.lock:
            rec,session=self._session(handler)
            if not session:
                raise RemoteError("Pareie este aparelho com o código gerado no computador.")
            if csrf_required:
                tokens=handler.headers.get_all("X-Paty-Mobile-CSRF") or []
                if len(tokens)!=1 or not hmac.compare_digest(tokens[0],str(session["csrf"])):
                    raise RemoteError("Sessão inválida. Atualize o painel móvel.")
            return rec,session

    def logout(self, handler):
        with self.lock:
            rec,session=self.session(handler,True)
            self._write({**rec,"sessions":[x for x in rec["sessions"] if x["digest"]!=session["digest"]]})

    def clear_operator_preview(self, operator_id=None):
        with self.lock:
            self.preview_generation+=1
            if operator_id is None or self.preview is None or self.preview[0]==operator_id:
                self.preview=None

    def publish_operator_preview(self, operator_id, session):
        # Optional assistance must never impede or fail a mission if capture
        # is unsupported, unsafe or a stale/revoked preview.
        try:
            with self.lock:
                self.preview_generation+=1
                generation=self.preview_generation
                self.preview=None
                rec=self._record()
                if not rec.get("enabled") or not rec.get("browser_preview") or not any(
                    x.get("expires",0)>self.clock() for x in rec.get("sessions",[])
                ) or not self.server:
                    return
            raw=_capture_browser(session)
            if not raw:
                return
            with self.lock:
                rec=self._record()
                if self.preview_generation!=generation or not rec.get("enabled") or not rec.get("browser_preview") or not self.server:
                    return
                if not any(x.get("expires",0)>self.clock() for x in rec.get("sessions",[])):
                    return
                self.preview=(operator_id,secrets.token_urlsafe(12),self.clock(),raw)
        except Exception:
            pass

    def _preview_metadata(self, rec):
        if gate.blind:return None
        if (not rec.get("browser_preview") or not self.preview or
            self.clock()-self.preview[2]>=PREVIEW_TTL):
            return None
        operator_id,version,t,_=self.preview
        # Require the exact operator to still be running; never show an old frame.
        try:
            if self.store.get("operator",operator_id).get("status")!="running":
                return None
        except StoreError:
            return None
        return {"id":operator_id,"version":version,"timestamp":t}

    def stream(self,handler,body):
        with self.lock:
            rec,session=self.session(handler,True)
            if not rec.get("browser_preview") or gate.blind or not isinstance(body.get("sdp"),str):
                raise RemoteError("Ative a prévia e devolva o controle primeiro.")
            if not self.live:
                from .sandbox_runtime.live import Live
                self.live=Live(self)
        try:return self.live.offer(body["sdp"],session["digest"])
        except Exception:raise RemoteError("WebRTC indisponível. Confira aiortc ou use a prévia.") from None

    def preview_image(self, handler):
        with self.lock:
            rec,_=self.session(handler)
            meta=self._preview_metadata(rec)
            query=parse_qs(urlsplit(handler.path).query)
            if not meta or query!={"v":[meta["version"]]}:
                raise RemoteError("Nenhuma prévia atual do navegador público está disponível.")
            return self.preview[3]

    def status(self, handler):
        with self.lock:
            rec,session=self.session(handler)
            auto=getattr(self.engine,"autonomy",None)
            if auto is None:
                raise RemoteError("A fila autônoma ainda não está disponível.")
            state=auto.status()
            policy=state.get("policy",{})
            missions=[]
            operators=[]
            queue_ids=set()
            jobs=[]
            for item in list(state.get("jobs",[]))[:100]:
                queue_ids.update(str(item.get(k)) for k in ("mission_id","operator_id") if item.get(k))
                jobs.append(_job(item,"queue")|{"task_receipt":_queue_receipt(self.store,item["id"])})
            # Existing manually started work is visible too; only stopping it is permitted.
            for kind,dest in (("mission",missions),("operator",operators)):
                existing=self.store.all(kind)
                for x in sorted(existing,key=lambda t:t.get("updated_at",""),reverse=True)[:20]:
                    if str(x.get("id")) not in queue_ids:
                        dest.append(_job(x,kind)|{"task_receipt":_task_receipt(self.store,x,kind)})
            return {
                "csrf":session["csrf"],
                "policy":{**{k:bool(policy.get(k)) for k in ("enabled","allow_computer","can_dispatch","paused")},
                          "can_submit_mission":_submit_allowed(policy,"mission"),
                          "can_submit_computer":_submit_allowed(policy,"computer")},
                "jobs":jobs,"missions":missions,"operators":operators,"raw_screen":False,
                "browser_preview_enabled":bool(rec.get("browser_preview")),
                "blind":gate.blind,"browser_preview":self._preview_metadata(rec),"checked_at":now(),
            }

    def submit(self, data, handler):
        with self.lock:
            self.session(handler,True)
            auto=getattr(self.engine,"autonomy",None)
            if auto is None:
                raise RemoteError("A fila autônoma ainda não está disponível.")
            kind=data.get("kind","mission")
            objective=data.get("objective")
            request_id=data.get("request_id")
            if kind not in {"mission","computer"} or not isinstance(objective,str) or not 1<=len(objective.strip())<=12000:
                raise RemoteError("Informe uma tarefa válida, com até 12.000 caracteres.")
            # No provider/paths/approvals or policy can be included in a remote request.
            if set(data)-{"kind","objective","request_id"} or (request_id is not None and
               (not isinstance(request_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,80}",request_id))):
                raise RemoteError("Solicitação inválida.")
            policy=auto.status().get("policy",{})
            if getattr(self.engine,"closing",False):
                raise RemoteError("A Central está encerrando. Aguarde sua reabertura.")
            if not _submit_allowed(policy,kind):
                raise RemoteError("Autorize essa classe de trabalho na Central do computador antes de enviar pelo celular.")
            # Service must independently re-check policy during enqueue and dispatch.
            job=auto.enqueue({"kind":kind,"objective":objective.strip(),**({"request_id":request_id} if request_id else {})})
            return _job(job,"queue")

    def control(self, data, handler):
        with self.lock:
            self.session(handler,True)
            if set(data)!={"id","source","action"} or not isinstance(data.get("id"),str) or len(data["id"])>128:
                raise RemoteError("Solicitação inválida.")
            source,id,action=data["source"],data["id"],data["action"]
            if source=="privacy" and action in ("blind","return"):
                gate.set(action=="blind")
                self.clear_operator_preview()
                return {"blind":gate.blind}
            if source=="queue" and action in _ALLOWED_QUEUE_ACTIONS:
                auto=getattr(self.engine,"autonomy",None)
                if auto is None:
                    raise RemoteError("A fila autônoma está indisponível.")
                return _job(auto.control({"id":id,"action":action}),"queue")
            if action=="cancel" and source=="operator":
                self.engine.operator.cancel(id)
                return _job(self.store.get("operator",id),"operator")
            if action in {"cancel","pause"} and source=="mission":
                (self.engine.cancel if action=="cancel" else self.engine.pause)(id)
                return _job(self.store.get("mission",id),"mission")
            raise RemoteError("Controle remoto não autorizado.")

    def close(self):
        self.clear_operator_preview()
        if self.live:
            self.live.close()
            self.live=None
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)
        self.server=None
        self.pair_digest=None
        self.pair_expires=0

def _queue_receipt(store, id):
    # Public queue summaries intentionally omit persisted internal round data.
    # Missing/dropped rows have no verified receipt, not a failed status poll.
    try:return _task_receipt(store,store.get("autonomy_job",id),"queue")
    except StoreError:return {}

def _task_receipt(store, value, source):
    """Only measured counters and file receipts, never bytes or local paths."""
    try:
        if source=="queue":
            if value.get("status") in {"success","failed","cancelled","blocked","review","interrupted"}:
                # Legacy terminal jobs did not bind a receipt to their round.
                # Do not attribute a later mission rerun to that old queue item.
                frozen=value.get("terminal_receipt")
                return frozen if isinstance(frozen,dict) else {}
            mid=value.get("mission_id")
            if not mid:return {}
            mission=store.get("mission",mid)
            if value.get("mission_round_start")!=mission.get("round_event_start"):return {}
            value=mission
        elif source!="mission":return {}
        records=value.get("actions",[])
        ids=value.get("round_action_ids")
        records=[a for a in records if isinstance(a,dict) and (ids is None or a.get("id") in ids)]
        counts={st:sum(a.get("status")==st for a in records) for st in ("concluida","pendente","bloqueada","incerta","recusada")}
        counts["agents_total"]=len(value.get("runs",[]))
        counts["agents_done"]=sum(x.get("status")=="concluido" for x in value.get("runs",[]) if isinstance(x,dict))
        artifacts=[]
        for a in records:
            e=a.get("evidence")
            if a.get("status")!="concluida" or a.get("tipo") not in {"criar","editar"} or not isinstance(e,dict) or e.get("validated") is not True:continue
            raw=e.get("path")
            if not isinstance(raw,str) or not raw or raw!=a.get("caminho") or raw not in value.get("changed",[]) or raw.startswith(("/",chr(92))) or ":" in raw:continue
            name=raw.replace(chr(92),"/").split("/")[-1]
            fmt=e.get("format");digest=e.get("sha256");size=e.get("bytes")
            if not name or name in {".",".."} or len(name.encode("utf-8"))>180 or any(ord(c)<32 or ord(c)==127 for c in name) or _clean(name,180)!=name:continue
            if not isinstance(fmt,str) or not re.fullmatch(r"[A-Z0-9]{1,12}",fmt) or not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest) or type(size) is not int or not 0<=size<=1_000_000:continue
            artifacts.append({"name":name,"format":fmt,"sha256":digest,"bytes":size,"validated":True})
            if len(artifacts)>=32:break
        return {"artifacts":artifacts,"counts":counts,"delivery_incomplete":value.get("delivery_incomplete") is True}
    except Exception:return {}

def _job(value, source):
    # Explicit allowlist: never return raw scopes, provider configuration,
    # model credentials, consent keys, arbitrary file contents, or screenshots.
    events=[]
    for e in (list(value.get("events") or [])+list(value.get("evidence") or []))[-15:]:
        if isinstance(e,dict):
            events.append({"time":_clean(e.get("time"),40),"text":_clean(e.get("text"),350)})
    result=value.get("result") or value.get("summary") or ""
    if not result and source=="mission":
        events_for_round=value.get("events",[])
        start=value.get("round_event_start",0)
        if type(start) is not int or not 0<=start<=len(events_for_round):start=len(events_for_round)
        result=next((e.get("text","") for e in reversed(events_for_round[start:])
                     if isinstance(e,dict) and e.get("kind")=="answer"),"")
    # Avoid exposing arbitrary structured nested provider responses.
    if not isinstance(result,str):
        result=""
    return {
        "id":_clean(value.get("id"),128),
        "source":source,
        "kind":_clean(value.get("kind"),40),
        "objective":_clean(value.get("objective") or value.get("title"),1000),
        "status":_clean(value.get("status"),60),
        "created_at":_clean(value.get("created_at"),40),
        "updated_at":_clean(value.get("updated_at"),40),
        "events":events,
        "result":_clean(result,12000),
        "hold":bool(value.get("hold")),
        "progress":_clean(value.get("progress"),500),
        "error":_clean(value.get("error"),1200),
    }

class _Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    def setup(self):
        super().setup()
        self.connection.settimeout(6)

    def log_message(self,*args):
        pass

    @property
    def dashboard(self):
        return self.server.dashboard

    def _headers(self,status,size,ctype,cookie=None):
        self.send_response(status)
        self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(size))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
        if cookie:
            self.send_header("Set-Cookie",cookie)
        self.end_headers()

    def _json(self,status,data,cookie=None):
        body=json.dumps(data,ensure_ascii=False,separators=(",",":")).encode("utf-8")
        self._headers(status,len(body),"application/json; charset=utf-8",cookie)
        self.wfile.write(body)

    def _body(self):
        if self.headers.get("Content-Type","").split(";",1)[0].lower()!="application/json":
            raise RemoteError("Solicitação JSON obrigatória.")
        try:
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length") or [])!=1:
                raise ValueError()
            n=int(self.headers["Content-Length"])
            if not 0<n<=50000:
                raise ValueError()
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict):
                raise ValueError()
            return d
        except (KeyError,ValueError,TypeError,RecursionError,UnicodeError):
            raise RemoteError("Solicitação inválida.") from None

    def _static(self,path):
        assets={"/":("remote.html","text/html; charset=utf-8"),
                "/remote.js":("remote.js","text/javascript; charset=utf-8"),
                "/remote.css":("remote.css","text/css; charset=utf-8")}
        file,ctype=assets[path]
        data=(self.dashboard.web_dir/file).read_bytes()
        self._headers(200,len(data),ctype)
        self.wfile.write(data)

    def do_GET(self):
        path=urlsplit(self.path).path
        try:
            self.dashboard.allow_request(self)
            if path in {"/","/remote.js","/remote.css"}:
                self._static(path)
            elif path=="/api/mobile/status":
                self._json(200,{"ok":True,**self.dashboard.status(self)})
            elif path=="/api/mobile/preview":
                raw=self.dashboard.preview_image(self)
                self._headers(200,len(raw),"image/png")
                self.wfile.write(raw)
            else:
                self._json(404,{"ok":False,"error":"Página não encontrada."})
        except RemoteError as e:
            self._json(403,{"ok":False,"error":str(e)})
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            pass
        except Exception:
            self._json(500,{"ok":False,"error":"Painel remoto indisponível. Confira a Central."})

    def do_POST(self):
        path=urlsplit(self.path).path
        try:
            self.dashboard.allow_request(self)
            body=self._body()
            if path=="/api/mobile/pair":
                if set(body)!={"code"}:
                    raise RemoteError("Solicitação inválida.")
                token=self.dashboard.pair(body["code"],self)
                cookie=f"{COOKIE_NAME}={token}; Max-Age={SESSION_TTL}; Path=/; Secure; HttpOnly; SameSite=Strict"
                self._json(200,{"ok":True},cookie)
            elif path=="/api/mobile/logout":
                self.dashboard.logout(self)
                self._json(200,{"ok":True},f"{COOKIE_NAME}=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict")
            elif path=="/api/mobile/submit":
                self._json(200,{"ok":True,"job":self.dashboard.submit(body,self)})
            elif path=="/api/mobile/live":
                self._json(200,{"ok":True,**self.dashboard.stream(self,body)})
            elif path=="/api/mobile/control":
                self._json(200,{"ok":True,"job":self.dashboard.control(body,self)})
            else:
                self._json(404,{"ok":False,"error":"Operação não permitida."})
        except RemoteError as e:
            self._json(403,{"ok":False,"error":str(e)})
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            pass
        except Exception:
            # Errors from the existing mission system may contain sensitive
            # destinations: keep the remote error generic.
            self._json(400,{"ok":False,"error":"A tarefa não pôde ser aceita ou controlada. Confira a fila antes de repetir."})

    def do_OPTIONS(self):
        self._json(405,{"ok":False,"error":"Método não permitido."})
