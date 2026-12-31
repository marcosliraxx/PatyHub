"""Opt-in HTTPS relay for the existing locally authorized autonomy queue.

No inbound listener, arbitrary API proxy, remote shell, screen or credential
transfer. The owner's hosting server is a trusted intermediary, not E2EE.
"""
from __future__ import annotations
import base64, binascii, hashlib, json, re, secrets, threading, time, ssl, socket
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlencode
from .remote_dashboard import RemoteError, _job, _submit_allowed, _queue_receipt
from .store import StoreError, protect, unprotect
from .hosted_chat_sync import ChatMirror
from .hosted_work_sync import WorkMirror, build as build_work

CONFIG = "hosted-mobile"
DEFAULT_ORIGIN = "https://patyhub.digital.log.br"
ACCOUNT_ENDPOINT = DEFAULT_ORIGIN + "/index.php?account_api=1"
ACCOUNT_DEVICES = DEFAULT_ORIGIN + "/?view=devices"
NATIVE_AUTHORIZATION = DEFAULT_ORIGIN + "/index.php?device_authorization=1"
NATIVE_TOKEN = DEFAULT_ORIGIN + "/index.php?device_token=1"
NATIVE_VERIFICATION = DEFAULT_ORIGIN + "/?view=native_authorize&request="
NATIVE_CLIENT = "patyhub-windows"
NATIVE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
NATIVE_UA = "PatyHubPremium/4.0.34 (native device authorization)"


def account_mode(rec):
    return rec.get("mode") == "account"

def safe_account(value):
    if not isinstance(value,dict):return None
    name,email=value.get("name"),value.get("email")
    if not isinstance(name,str) or not isinstance(email,str):return None
    name,email=name.strip(),email.strip()
    if not name or len(name)>120 or not re.fullmatch(r"[^@\s]{1,128}@[^@\s]{1,128}",email):return None
    if any(ord(ch)<32 or ord(ch)==127 for ch in name+email):return None
    out={"name":name,"email":email}
    plan=value.get("plan")
    if isinstance(plan,str) and 0<len(plan)<=120 and not any(ord(c)<32 or ord(c)==127 for c in plan):out["plan"]=plan
    if type(value.get("id")) is int and 0<value["id"]<2**63:out["id"]=value["id"]
    avatar=value.get("avatar")
    prefix="data:image/jpeg;base64,"
    # No untrusted URL, SVG, HTML, custom MIME type or oversized images.
    if isinstance(avatar,str) and avatar.startswith(prefix) and len(avatar)<=175000:
        try:
            raw=base64.b64decode(avatar[len(prefix):],validate=True)
            if len(raw)<=131072 and raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"):
                out["avatar"]=prefix+base64.b64encode(raw).decode("ascii")
        except (ValueError,binascii.Error):pass
    return out

def device_name(value):
    if not isinstance(value,str):raise RemoteError("Nome do computador inválido.")
    value=value.strip()
    if not value or len(value)>80 or any(ord(ch)<32 or ord(ch)==127 for ch in value):
        raise RemoteError("Informe um nome de computador de até 80 caracteres.")
    return value
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")
RID = re.compile(r"[a-f0-9]{32}\Z")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def origin(value):
    if not isinstance(value,str) or len(value)>250:raise RemoteError("Endereço HTTPS inválido.")
    try:p=urlsplit(value.strip())
    except ValueError:raise RemoteError("Endereço HTTPS inválido.") from None
    if p.scheme!="https" or not p.hostname or p.netloc!=p.hostname or p.path not in ("","/") or p.query or p.fragment or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?",p.hostname) or "." not in p.hostname:
        raise RemoteError("Informe apenas o endereço HTTPS do subdomínio.")
    return "https://"+p.hostname

class HostedMobile:
    def __init__(self,engine,request=None,seal=protect,unseal=unprotect,start=True,oauth_request=None):
        self.engine=engine; self.store=engine.store; self.request=request or self._request
        self.seal=seal; self.unseal=unseal; self.lock=threading.RLock();self.oauth_request=oauth_request or self._oauth_request
        self.stop=threading.Event();self.wake=threading.Event();self.connected=False;self.identity_confirmed=False;self.licensed=False
        self.message="Computador não conectado.";self.last=0;self.chat_mirror=ChatMirror();self.work_mirror=WorkMirror()
        from .remote_update import RemoteUpdates
        self.remote_updates=RemoteUpdates(self)
        from .remote_settings import RemoteSettings
        self.remote_settings=RemoteSettings(self);self._settings_priority=False
        from .remote_power import RemotePower
        self.remote_power=RemotePower(self)
        self._portal_ack=None;self._portal_ack_at=0.0;self._portal_ack_generation=None;self._config_state="waiting";self._config_total=0
        self.thread=threading.Thread(target=self._loop,name="PatyHub-HostedMobile",daemon=True)
        if start:self.thread.start()

    def _record(self):
        try:return self.store.get("remote",CONFIG)
        except StoreError:return {"id":CONFIG,"enabled":False,"origin":DEFAULT_ORIGIN,"jobs":{},"task_controls":{},"generation":""}

    def _write(self,rec):
        try:self.store.modify("remote",CONFIG,lambda d:d.update(rec))
        except StoreError:self.store.create("remote",rec)

    def _request(self,url,data):
        endpoint=ACCOUNT_ENDPOINT if url==ACCOUNT_ENDPOINT else origin(url)+"/index.php?api=1"
        if data.get("action")=="enroll_account" and endpoint!=ACCOUNT_ENDPOINT:
            raise RemoteError("Servidor de conta inválido.")
        payload=dict(data)
        headers={"Content-Type":"application/json","Accept":"application/json","Cache-Control":"no-store","User-Agent":NATIVE_UA}
        # Uniform standard bearer authentication for native account requests.
        # This is never a fallback/retry of the legacy JSON-body credential.
        if endpoint==ACCOUNT_ENDPOINT and payload.get("action") in ("activate","verify","poll","ack","disable","settings_fetch","account_profile","account_profile_save","account_avatar_upload","account_avatar_remove"):
            token=payload.pop("device_token",None)
            if not isinstance(token,str) or not TOKEN.fullmatch(token):raise RemoteError("Credencial local inválida.")
            headers["Authorization"]="Bearer "+token
        body=json.dumps(payload,ensure_ascii=False).encode()
        if len(body)>800000:raise RemoteError("Mensagem muito grande.")
        req=Request(endpoint,data=body,headers=headers,method="POST")
        allowed={
            "Chave de instalação inválida.", "Servidor já associado a um computador.",
            "Código de ativação inválido ou expirado.", "Código de ativação inválido.", "Plano não autorizado.",
            "Conta ou plano não autorizado.", "Computador desativado.",
            "Dispositivo não autorizado.", "Acesso desativado.", "Hospedagem sem diretório privado reconhecido.",
            "Diretório privado indisponível.", "Armazenamento não pode ficar na pasta pública.",
            "Não foi possível criar armazenamento privado.", "Armazenamento privado indisponível.", "Configure a raiz do domínio na pasta public.",
            "Não foi possível gravar estado.", "Estado indisponível.", "Servidor indisponível. Confira a configuração de hospedagem.",
            "Servidor ocupado.", "Estado excedeu limite.", "Solicitação recusada.",
            "E-mail ou senha inválidos.", "Conta sem acesso ativo à Central.",
            "Muitas tentativas. Tente novamente mais tarde.", "Limite de computadores atingido.",
            "Credencial já existente. Desconecte a instalação anterior."
        }
        try:
            # Password enrollment always goes directly to the fixed HTTPS
            # first-party endpoint, never to an environment-selected proxy.
            handlers=[NoRedirect()]
            if data.get("action")=="enroll_account":handlers.append(ProxyHandler({}))
            with build_opener(*handlers).open(req,timeout=12) as res:
                raw=res.read(800001)
                if len(raw)>800000:raise RemoteError("Resposta muito grande.")
                result=json.loads(raw)
        except HTTPError as exc:
            try:
                err=json.loads(exc.read(8001));message=err.get("error") if isinstance(err,dict) else None
            except Exception:message=None
            if isinstance(message,str) and message in allowed:
                raise RemoteError(f"Servidor HTTP {exc.code}: {message}") from None
            if exc.code in (301,302,303,307,308):
                raise RemoteError("O servidor redirecionou a API. Confira o endereço HTTPS exato.") from None
            raise RemoteError(f"Servidor retornou HTTP {exc.code}. Confira a hospedagem e o registro de erros do subdomínio.") from None
        except URLError as exc:
            reason=exc.reason
            if isinstance(reason,ssl.SSLCertVerificationError):
                raise RemoteError("Certificado HTTPS não validado pelo Python do Windows. Confira o SSL do subdomínio e a cadeia de certificados.") from None
            if isinstance(reason,socket.gaierror):
                raise RemoteError("O Windows não conseguiu resolver o endereço do servidor (DNS).") from None
            if isinstance(reason,(TimeoutError,socket.timeout)):
                raise RemoteError("Tempo limite na conexão HTTPS com o servidor.") from None
            raise RemoteError("Falha de rede HTTPS: confira conexão, firewall e certificado.") from None
        except (TimeoutError,socket.timeout):
            raise RemoteError("Tempo limite na conexão HTTPS com o servidor.") from None
        except RemoteError:raise
        except (ValueError, UnicodeError):
            raise RemoteError("O servidor respondeu, mas não entregou o JSON esperado da API.") from None
        except OSError:
            raise RemoteError("Falha de rede HTTPS: confira conexão e certificado.") from None
        if not isinstance(result,dict) or result.get("ok") is not True:
            raise RemoteError("Servidor próprio recusou a solicitação.")
        return result

    def _oauth_request(self,url,data):
        """Explicit HTTPS form protocol for native browser consent and grant
        exchange, not a proxy/fallback for the JSON API. No redirected request,
        no browser-UA impersonation, and no secret in URL or diagnostics.
        """
        if url not in (NATIVE_AUTHORIZATION,NATIVE_TOKEN):raise RemoteError("Servidor de conta inválido.")
        body=urlencode(data).encode("ascii")
        if len(body)>8192:raise RemoteError("Solicitação de conta inválida.")
        req=Request(url,data=body,headers={"Content-Type":"application/x-www-form-urlencoded",
            "Accept":"application/json","Cache-Control":"no-store","User-Agent":NATIVE_UA},method="POST")
        try:
            with build_opener(NoRedirect(),ProxyHandler({})).open(req,timeout=12) as res:
                raw=res.read(8001)
                if len(raw)>8000:raise RemoteError("Resposta de autorização muito grande.")
                result=json.loads(raw)
        except HTTPError as exc:
            if exc.code in (301,302,303,307,308):raise RemoteError("O portal redirecionou a autorização. Confira o HTTPS oficial.") from None
            # Never reinterpret an infrastructure 406 as OAuth pending.
            if exc.code==406:raise RemoteError("Servidor retornou HTTP 406 na autorização. Confira a hospedagem; nenhuma regra foi contornada.") from None
            if exc.code in (400,429):
                try:result=json.loads(exc.read(8001))
                except Exception:result=None
                allowed={"authorization_pending","slow_down","expired_token","access_denied","invalid_grant","invalid_request","device_limit"}
                if isinstance(result,dict) and result.get("ok") is False and result.get("error") in allowed:
                    return result
            raise RemoteError(f"Servidor retornou HTTP {exc.code} na autorização. Confira a hospedagem.") from None
        except RemoteError:raise
        except (URLError,OSError,ValueError,UnicodeError):
            raise RemoteError("Falha de conexão HTTPS na autorização. Tente novamente ou confira o portal.") from None
        if not isinstance(result,dict) or type(result.get("ok")) is not bool:
            raise RemoteError("O portal não entregou a resposta esperada de autorização.")
        return result

    def _browser_pending(self,rec):
        try:
            p=json.loads(self.unseal(rec.get("browser_authorization","")))
            if (not isinstance(p,dict) or not TOKEN.fullmatch(p.get("code",""))
                or not TOKEN.fullmatch(p.get("verifier",""))
                or not RID.fullmatch(p.get("generation","")) or not isinstance(p.get("url"),str)
                or not p["url"].startswith(NATIVE_VERIFICATION)
                or not RID.fullmatch(p["url"][len(NATIVE_VERIFICATION):])
                or not isinstance(p.get("expires"),(int,float))):return None
            return p
        except Exception:return None

    def _save_browser(self,rec,pending):
        rec["browser_authorization"]=self.seal(json.dumps(pending,ensure_ascii=False)) if pending else ""
        self._write(rec)

    def _browser_receipt(self,p,message):
        return {"ok":True,"pending":True,"verification_url":p["url"],"expires_in":max(0,int(p["expires"]-time.time())),
                "retry_after":max(0,int(p.get("next_poll",0)-time.time()+1)),"interval":p["interval"],
                "account_verified":self.access_verified(),"message":message}

    def start_browser_enrollment(self,email,name,confirmed=False):
        if confirmed is not True:raise RemoteError("Confirme a conexão deste computador.")
        if not isinstance(email,str):raise RemoteError("Informe o e-mail da conta.")
        email=email.strip().lower()
        if not re.fullmatch(r"[^@\s]{1,128}@[^@\s]{1,128}",email) or len(email.encode("utf-8"))>254:
            raise RemoteError("Informe o e-mail da conta.")
        name=device_name(name)
        with self.lock:
            rec=self._record()
            binding=self._binding(rec)
            if binding is False:raise RemoteError("O perfil local está vinculado a outra conta ou precisa de recuperação.")
            if isinstance(binding,dict) and "id" not in binding and binding["email"].lower()!=email:
                raise RemoteError("Este perfil local pertence a outra conta. Use a conta anterior.")
            pending=self._browser_pending(rec)
            if pending and pending["expires"]>time.time() and pending.get("email")==email and pending.get("name")==name:
                return self._browser_receipt(pending,"Abra o portal e autorize este computador.")
            verifier=secrets.token_urlsafe(48)
            challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
            answer=self.oauth_request(NATIVE_AUTHORIZATION,{"client_id":NATIVE_CLIENT,"scope":"device.connect","email":email,
                "device_name":name,"code_challenge_method":"S256","code_challenge":challenge})
            if not isinstance(answer,dict) or answer.get("ok") is not True:raise RemoteError("O portal recusou a solicitação de autorização.")
            url=answer.get("verification_uri_complete")
            if not isinstance(url,str) or not url.startswith(NATIVE_VERIFICATION) or not RID.fullmatch(url[len(NATIVE_VERIFICATION):]):
                raise RemoteError("O portal retornou um endereço de autorização inválido.")
            code=answer.get("device_code");ttl=answer.get("expires_in");interval=answer.get("interval")
            if (not isinstance(code,str) or not TOKEN.fullmatch(code) or type(ttl) is not int or not 30<=ttl<=600
                or type(interval) is not int or not 5<=interval<=60):
                raise RemoteError("O portal retornou uma autorização inválida.")
            now=time.time()
            p={"code":code,"verifier":verifier,"generation":secrets.token_hex(16),
               "email":email,"name":name,"url":url,"expires":now+ttl,"interval":interval,"next_poll":now+interval}
            self._save_browser(rec,p)
            self.message="Abra o portal e autorize este computador."
            return self._browser_receipt(p,self.message)

    def poll_browser_enrollment(self):
        with self.lock:
            rec=self._record();p=self._browser_pending(rec)
            if not p: return {"ok":False,"pending":False,"account_verified":self.access_verified(),"message":"Inicie uma autorização no portal."}
            now=time.time()
            if p["expires"]<=now:
                self._save_browser(rec,None)
                return {"ok":False,"pending":False,"account_verified":False,"message":"Autorização expirada. Inicie outra."}
            if p.get("next_poll",0)>now:return self._browser_receipt(p,"Aguardando confirmação no portal.")
            p["next_poll"]=now+p["interval"];self._save_browser(rec,p)
            answer=self.oauth_request(NATIVE_TOKEN,{"client_id":NATIVE_CLIENT,"grant_type":NATIVE_GRANT,
                "device_code":p["code"],"code_verifier":p["verifier"],"generation":p["generation"]})
            if not isinstance(answer,dict):raise RemoteError("Resposta de autorização inválida.")
            if answer.get("ok") is not True:
                code=answer.get("error")
                if code in ("authorization_pending","slow_down"):
                    if code=="slow_down":p["interval"]=min(60,p["interval"]+5)
                    given=answer.get("interval")
                    if type(given) is int and 5<=given<=60:p["interval"]=max(p["interval"],given)
                    p["next_poll"]=time.time()+p["interval"];self._save_browser(rec,p)
                    return self._browser_receipt(p,"Aguardando confirmação no portal.")
                self._save_browser(rec,None)
                msg={"expired_token":"Autorização expirada. Inicie outra.","access_denied":"Autorização recusada ou conta sem licença ativa.",
                     "device_limit":"Limite de computadores da conta atingido.","invalid_grant":"Autorização inválida. Inicie outra."}
                return {"ok":False,"pending":False,"account_verified":False,"message":msg.get(code,"O portal recusou a autorização.")}
            ident=safe_account(answer.get("account"));token=answer.get("access_token")
            if (not isinstance(token,str) or not TOKEN.fullmatch(token) or answer.get("token_type")!="Bearer" or type(answer.get("device_id")) is not int or answer["device_id"]<=0 or not ident or "id" not in ident
                or ident["email"].lower()!=p["email"] or not self._binding_matches(rec,ident)):
                self._save_browser(rec,None)
                raise RemoteError("O servidor não confirmou a mesma conta licenciada deste perfil.")
            candidate={"id":CONFIG,"origin":DEFAULT_ORIGIN,"mode":"account","device_name":p["name"],
                "sealed":self.seal(token),"enabled":False,"jobs":{},"task_controls":{},"generation":p["generation"]}
            # Existing JSON activation remains the authentic operational path.
            # A 406 here is a blocker, not grounds for alternate/spoofed traffic.
            response=self._call(candidate,"activate",generation=p["generation"])
            identity=safe_account(response.get("account")) if isinstance(response,dict) and response.get("ok") is True else None
            if (not identity or response.get("licensed") is not True or identity.get("id")!=ident["id"]
                or identity["email"].lower()!=p["email"] or not self._binding_matches(rec,identity)):
                raise RemoteError("O portal não confirmou a licença ativa deste computador.")
            candidate.update(enabled=True,sealed_account=self.seal(json.dumps(identity,ensure_ascii=False)),
                bound_account=self._bound_seal(identity),browser_authorization="",pending_origin="",pending_sealed="",
                pending_mode="",pending_digest="",pending_generation="",enrollment_digest="",
                pending_login_identity="",pending_login_token="",pending_login_generation="")
            self._write(candidate)
            self.licensed=True;self.identity_confirmed=True;self.connected=True;self.last=time.monotonic();self.wake.set()
            if answer.get("portal_defaults") is True and not rec.get("bound_account") and not rec.get("sealed") and not any(k in rec for k in ("remote_chat_enabled","remote_settings_enabled","remote_update_enabled","sync_history")):
                self._portal_defaults(candidate)
            self.message="Computador vinculado e conta licenciada confirmada."
            return {"ok":True,"pending":False,"account_verified":True,"licensed":True,"message":self.message}

    def _call(self,rec,action,**payload):
        token=self.unseal(rec["sealed"])
        if not TOKEN.fullmatch(token):raise RemoteError("Credencial local inválida.")
        if account_mode(rec) and action in ("activate","poll","verify","account_profile","account_profile_save","account_avatar_upload","account_avatar_remove"):
            # Backwards-compatible capability; old clients never download a
            # photo. A cached image digest avoids retransmission every poll.
            payload["avatar_v"]=1;payload["identity_v"]=2;payload["plan_v"]=1
            current=self._identity(rec)
            if current and current.get("avatar"):
                payload["avatar_etag"]=hashlib.sha256(base64.b64decode(current["avatar"].split(",",1)[1])).hexdigest()
        return self.request(ACCOUNT_ENDPOINT if account_mode(rec) else rec["origin"],{"action":action,"device_token":token,**payload})

    def _identity(self,rec):
        if not account_mode(rec) or not rec.get("sealed_account"):return None
        try:return safe_account(json.loads(self.unseal(rec["sealed_account"])))
        except Exception:return None

    def _required(self):
        return bool(getattr(self.engine,"account_access_required",False))

    def access_verified(self):
        """Nonblocking gate check: only a fresh genuine licensed response."""
        return bool(self.licensed and self.identity_confirmed and self.connected and
                    0<=time.monotonic()-self.last<30 and not self.stop.is_set())

    def _binding(self,rec):
        # Separate from the link token: disconnect cannot let a different
        # account unlock this Windows profile's previous local work. Legacy
        # 4.0.3 verified identity migrates to the stable id on first verification.
        if rec.get("bound_account"):
            try:
                b=json.loads(self.unseal(rec["bound_account"]))
                if not isinstance(b,dict) or not isinstance(b.get("email"),str) or not b["email"]:
                    return False
                if "id" in b and (type(b["id"]) is not int or b["id"]<=0):return False
                return b
            except Exception:return False
        return self._identity(rec)

    def _binding_matches(self,rec,identity):
        prior=self._binding(rec)
        if prior is False:return False
        if not prior:return True
        if "id" in prior and "id" in identity:return prior["id"]==identity["id"]
        return prior["email"].lower()==identity["email"].lower()

    def _bound_seal(self,identity):
        b={"email":identity["email"]}
        if "id" in identity:b["id"]=identity["id"]
        return self.seal(json.dumps(b,ensure_ascii=False))

    def _account_from_response(self,rec,response):
        # A genuine server entitlement result, never a local label, is required
        # when gating the local profile. Preserve compatibility for old callers.
        if not account_mode(rec):self.licensed=False;self.identity_confirmed=False;return
        raw=response.get("account") if isinstance(response,dict) and response.get("ok") is True else None
        identity=safe_account(raw)
        prior=self._identity(rec)
        licensed=bool(identity and response.get("licensed") is True and "id" in identity)
        if identity and not self._binding_matches(rec,identity):identity=None;licensed=False
        if self._required() and not licensed:identity=None
        if identity and not identity.get("avatar") and prior and prior.get("avatar") and identity["email"]==prior["email"]:
            digest=hashlib.sha256(base64.b64decode(prior["avatar"].split(",",1)[1])).hexdigest()
            if raw.get("avatar_same")==digest:identity["avatar"]=prior["avatar"]
        self.identity_confirmed=bool(identity)
        self.licensed=bool(identity and licensed)
        if identity:
            changed=False
            if identity!=prior:
                rec["sealed_account"]=self.seal(json.dumps(identity,ensure_ascii=False));changed=True
            # Do not downgrade an existing stable-id binding to email only.
            binding=self._binding(rec)
            desired={"email":identity["email"],**({"id":identity["id"]} if "id" in identity else {})}
            if "id" not in desired and isinstance(binding,dict) and "id" in binding:
                desired["id"]=binding["id"]
            if not rec.get("bound_account") or not isinstance(binding,dict) or any(binding.get(k)!=v for k,v in desired.items()):
                rec["bound_account"]=self.seal(json.dumps(desired,ensure_ascii=False));changed=True
            if changed:self._write(rec)

    def verify_entitlement(self):
        """Check a bound account before any job/snapshot transfer."""
        with self.lock:
            rec=self._record()
            self.licensed=False;self.identity_confirmed=False;self.connected=False
            if not account_mode(rec) or not rec.get("enabled") or not rec.get("sealed"):
                self.message="Entre com uma conta cliente ativa no portal PatyHub."
                return self.settings()
            try:
                answer=self._call(rec,"verify",generation=rec["generation"])
                self._account_from_response(rec,answer)
                self.connected=bool(self.licensed);self.last=time.monotonic()
                self.message="Conta PatyHub verificada." if self.licensed else "O servidor não confirmou a licença desta conta."
            except RemoteError as exc:
                self.message=str(exc)
            except Exception:
                self.message="Não foi possível confirmar a licença no portal."
            return self.settings()

    def _portal_permissions(self,rec):
        """Read-only acknowledgement of actual server flags, never a new grant."""
        saved_settings=bool(account_mode(rec) and rec.get("enabled") and rec.get("generation") and
                            rec.get("settings_generation")==rec["generation"] and rec.get("remote_settings_enabled") is True)
        fresh=bool(self.access_verified() and self._portal_ack_generation==rec.get("generation") and
                   self._portal_ack is not None and 0<=time.monotonic()-self._portal_ack_at<30)
        flags=self._portal_ack if fresh else {}
        state="disabled" if not saved_settings else "unavailable" if not fresh else self._config_state
        if fresh and saved_settings and flags.get("settings") is not True:state="waiting"
        total=self._config_total if saved_settings else 0
        sent=min(total,self.remote_settings.offset) if saved_settings else 0
        if saved_settings and self.remote_settings.gen!=rec.get("generation"):sent=0;total=0
        return {"confirmed":fresh,**{key:flags.get(key) for key in ("chat","history","update","settings","control","work","work_control","power")},
                "config_state":state,"config_sent_bytes":sent,"config_total_bytes":total}

    def _record_portal_ack(self,rec,answer,snapshot):
        if not account_mode(rec) or not self.access_verified():
            self._portal_ack=None;return
        ack=answer.get("policy_ack")
        # Older servers return no acknowledgement. Never infer a server grant
        # from the client's outgoing request or a generic HTTP success.
        keys={"chat","history","update","settings"}
        if not isinstance(ack,dict) or not keys<=set(ack)<=keys|{"control","work","work_control","power"} or any(type(v) is not bool for v in ack.values()):
            self._portal_ack=None;return
        if self._portal_ack_generation!=rec["generation"]:
            self._config_state="waiting";self._config_total=0
        self._portal_ack=dict(ack);self._portal_ack_at=time.monotonic();self._portal_ack_generation=rec["generation"]
        if not ack["settings"]:
            self._config_state="waiting";self._config_total=0
        elif "config_sync" in snapshot:
            self._config_total=snapshot["config_sync"]["instructions"]["total"]
            if answer.get("config_ok") is True:
                self._config_state="confirmed" if self.remote_settings.offset>=self._config_total else "sending"
            elif answer.get("config_ok") is False:self._config_state="rejected"
    def settings(self):
        with self.lock:
            rec=self._record()
            pending=self._browser_pending(rec)
            return {"enabled":bool(rec.get("enabled")),"configured":bool(rec.get("sealed")),"origin":rec.get("origin",DEFAULT_ORIGIN),
                    "mode":rec.get("mode") or ("legacy" if rec.get("sealed") else "account"),
                    "device_name":rec.get("device_name","Computador PatyHub"),"account_url":ACCOUNT_DEVICES,
                    "account":self._identity(rec) if not self._required() or self.access_verified() else None,
                    "licensed":self.access_verified(),
                    "pending_authorization":bool(pending and pending["expires"]>time.time()),
                    "verification_url":pending["url"] if pending and pending["expires"]>time.time() else "",
                    "account_verified":bool(rec.get("enabled") and self.connected and self.identity_confirmed and time.monotonic()-self.last<30 and self._identity(rec) and (not self._required() or self.access_verified())),
                    "connected":bool(rec.get("enabled") and self.connected and time.monotonic()-self.last<30),
                    "message":self.message,"raw_screen":False,"remote_chat":self._chat_allowed(rec),"sync_history":self._history_allowed(rec),"remote_update":self.remote_updates.granted(rec),"remote_update_supported":self.remote_updates.supported(),"remote_settings":self.remote_settings.granted(rec),
                    "remote_update_saved":bool(account_mode(rec) and rec.get("enabled") and rec.get("generation") and rec.get("update_generation")==rec["generation"] and rec.get("remote_update_enabled") is True),
                    "remote_settings_saved":bool(account_mode(rec) and rec.get("enabled") and rec.get("generation") and rec.get("settings_generation")==rec["generation"] and rec.get("remote_settings_enabled") is True),
                    "remote_task_control_saved":self._task_control_saved(rec),
                    "remote_task_control":self._task_control_allowed(rec),
                    "remote_work_saved":self._work_saved(rec),
                    "remote_work":self._work_allowed(rec),
                    "remote_work_control_saved":self._work_saved(rec) and rec.get("work_control_enabled") is True,
                    "remote_work_control":self._work_control_allowed(rec),
                    "remote_power_saved":self.remote_power.saved(rec),
                    "remote_power":self.remote_power.allowed(rec),
                    "remote_power_supported":self.remote_power.adapter.supported(),
                    "portal_permissions":self._portal_permissions(rec)}

    def enroll_account(self,email,password,name):
        """Bind this installation using one explicit Windows installer login.

        No password is written to records/logs. Persist only a DPAPI-sealed
        device token and retry marker; keep the existing account untouched.
        Enrollment alone authorizes neither a remote task nor local scope.
        """
        if not isinstance(email,str) or not isinstance(password,str):
            raise RemoteError("E-mail ou senha inválidos.")
        email=email.strip().lower()
        try:
            if (not re.fullmatch(r"[^@\s]{1,128}@[^@\s]{1,128}",email)
                or len(email.encode("utf-8"))>254 or not password or len(password.encode("utf-8"))>28000):
                raise RemoteError("E-mail ou senha inválidos.")
        except UnicodeError:
            raise RemoteError("E-mail ou senha inválidos.") from None
        name=device_name(name)
        with self.lock:
            rec=self._record()
            if rec.get("enabled") or rec.get("sealed"):
                raise RemoteError("Já existe uma associação. Desconecte pela Central antes de trocar de conta.")
            marker=json.dumps([email,name],ensure_ascii=False,separators=(",",":"))
            same=False
            try:
                same=(rec.get("pending_login_identity") and self.unseal(rec["pending_login_identity"])==marker
                      and TOKEN.fullmatch(self.unseal(rec["pending_login_token"]))
                      and RID.fullmatch(rec["pending_login_generation"]))
            except Exception:
                same=False
            if same:
                sealed=rec["pending_login_token"];token=self.unseal(sealed);generation=rec["pending_login_generation"]
            else:
                token=secrets.token_urlsafe(32);sealed=self.seal(token);generation=secrets.token_hex(16)
                rec.update(pending_login_identity=self.seal(marker),pending_login_token=sealed,pending_login_generation=generation)
                self._write(rec)
            payload={"action":"enroll_account","email":email,"password":password,"device_name":name,
                     "device_token":token,"generation":generation}
            try:
                enrolled=self.request(ACCOUNT_ENDPOINT,payload)
            except RemoteError as exc:
                raise RemoteError("Cadastro: "+str(exc)) from None
            finally:
                payload.pop("password",None)
                password=""
            if (not isinstance(enrolled,dict) or enrolled.get("ok") is not True or
                type(enrolled.get("device_id")) is not int or enrolled["device_id"]<=0):
                raise RemoteError("O servidor não confirmou o cadastro deste computador.")
            # Use the exact same generation for an idempotent activation after
            # a lost response. Identity is only verified by the token response.
            candidate={"id":CONFIG,"origin":DEFAULT_ORIGIN,"mode":"account","device_name":name,
                       "sealed":sealed,"enabled":False,"jobs":{},"task_controls":{},"generation":generation}
            try:
                response=self._call(candidate,"activate",generation=generation)
            except RemoteError as exc:
                raise RemoteError("Ativação: "+str(exc)) from None
            identity=safe_account(response.get("account")) if isinstance(response,dict) and response.get("ok") is True else None
            if (not identity or identity["email"].lower()!=email or not self._binding_matches(rec,identity) or
                (self._required() and (response.get("licensed") is not True or "id" not in identity))):
                raise RemoteError("O servidor não confirmou a identidade da conta.")
            candidate.update(enabled=True,sealed_account=self.seal(json.dumps(identity,ensure_ascii=False)),
                bound_account=self._bound_seal(identity),
                pending_origin="",pending_sealed="",pending_mode="",pending_digest="",pending_generation="",
                enrollment_digest="",pending_login_identity="",pending_login_token="",pending_login_generation="")
            self._write(candidate)
            self.licensed=bool(response.get("licensed") is True and "id" in identity)
            self.identity_confirmed=True;self.connected=True;self.last=time.monotonic()
            self.message="Computador conectado à Conta PatyHub. Entre na mesma conta pelo celular."
            self.wake.set()
            return self.settings()

    def _portal_defaults(self,rec):
        """Only the documented one-time scope; arbitrary remote actions stay off."""
        generation=rec.get("generation")
        if not account_mode(rec) or not rec.get("enabled") or not generation:raise RemoteError("Computador não vinculado.")
        rec.update(remote_chat_enabled=True,sync_history=True,chat_generation=generation,
            remote_settings_enabled=True,settings_generation=generation,
            remote_update_enabled=True,update_generation=generation)
        self.chat_mirror.reset(generation);self.remote_settings.reset()
        self._write(rec);self.wake.set()

    def _account_profile(self,rec,data):
        action=data["action"]
        fields={"account_profile_save":{"action","name"},"account_avatar_upload":{"action","avatar"}}
        if set(data)!=fields.get(action,{"action"}):
            raise RemoteError("Configuração de conta inválida.")
        if not account_mode(rec) or not rec.get("enabled") or not self.access_verified():
            raise RemoteError("Confirme a conta licenciada no portal.")
        payload={"generation":rec["generation"]}
        if action=="account_profile_save":
            name=data["name"]
            if not isinstance(name,str) or not 1<=len(name.strip())<=120 or any(ord(c)<32 or ord(c)==127 for c in name):raise RemoteError("Informe um nome válido.")
            payload["name"]=name.strip()
        if action=="account_avatar_upload":
            avatar=data["avatar"]
            checked=safe_account({"name":"Foto","email":"avatar@example.invalid","avatar":avatar})
            if not checked or checked.get("avatar")!=avatar:raise RemoteError("Foto JPEG inválida ou muito grande.")
            payload["avatar"]=avatar
        answer=self._call(rec,action,**payload)
        identity=safe_account(answer.get("account")) if isinstance(answer,dict) and answer.get("ok") is True else None
        prior=self._identity(rec)
        if not identity or answer.get("licensed") is not True or not prior or identity.get("id")!=prior.get("id") or not self._binding_matches(rec,identity):
            raise RemoteError("O portal não confirmou a mesma conta licenciada.")
        if action=="account_avatar_upload" and (answer.get("avatar_changed") is not True or not identity.get("avatar")):
            raise RemoteError("O portal não confirmou a nova foto.")
        if action=="account_avatar_remove" and (answer.get("avatar_removed") is not True or identity.get("avatar") or answer.get("account",{}).get("avatar_same")):
            raise RemoteError("O portal não confirmou a remoção da foto.")
        self._account_from_response(rec,answer);self.connected=True;self.last=time.monotonic()
        raw=answer.get("plan_details")
        plan=None
        if isinstance(raw,dict) and raw.get("active") is True and isinstance(raw.get("name"),str) and raw["name"].strip() and len(raw["name"])<=120:
            desc=raw.get("description","")
            cents=raw.get("price_cents")
            plan={"name":raw["name"],"description":desc[:4000] if isinstance(desc,str) else "",
                  "price_cents":cents if type(cents) is int and 0<=cents<10000000000 else None,"active":True}
        return {"account":self._identity(rec),"plan_details":plan,"licensed":True}

    def configure(self,data):
        if not isinstance(data,dict):raise RemoteError("Configuração inválida.")
        action=data.get("action")
        with self.lock:
            rec=self._record()
            if action=="refresh":return self.settings()
            if action in ("account_profile","account_profile_save","account_avatar_upload","account_avatar_remove"):return self._account_profile(rec,data)
            if action=="remote_defaults":
                if set(data)!={"action","confirmed"} or data["confirmed"] is not True or not self.access_verified():
                    raise RemoteError("Confirme o acesso do portal.")
                self._portal_defaults(rec)
                return self.settings()
            if action=="remote_power":
                self.remote_power.configure(rec,data)
                return self.settings()
            if action=="remote_work":
                on=data.get("enabled");control=data.get("allow_control")
                if set(data)!={"action","enabled","allow_control","confirmed"} or type(on) is not bool or type(control) is not bool or data.get("confirmed") is not True or (control and not on):
                    raise RemoteError("Confirme o compartilhamento de trabalho local e, separadamente, os controles.")
                downgrade=on and not control and self._work_saved(rec)
                if on and not downgrade and (not account_mode(rec) or not rec.get("enabled") or not self.access_verified()):
                    raise RemoteError("Conecte uma Conta PatyHub antes de compartilhar o trabalho.")
                # A fresh revision invalidates stale commands even across revoke/regrant.
                rec.update(work_enabled=on,work_control_enabled=bool(on and control),work_generation=rec.get("generation") if on else "",
                           work_revision=secrets.token_hex(16) if on else "",work_controls={})
                self.work_mirror.reset()
                if isinstance(self._portal_ack,dict):
                    self._portal_ack.pop("work",None);self._portal_ack.pop("work_control",None)
                self._write(rec);self.wake.set()
                return self.settings()
            if action=="remote_task_control":
                on=data.get("enabled")
                if set(data)!={"action","enabled","confirmed"} or type(on) is not bool or data.get("confirmed") is not True:
                    raise RemoteError("Confirme o controle de tarefas enviadas pelo portal.")
                if on and (not account_mode(rec) or not rec.get("enabled") or not self.access_verified()):
                    raise RemoteError("Conecte uma Conta PatyHub antes de autorizar controles remotos.")
                rec.update(remote_task_control_enabled=on,task_control_generation=rec.get("generation") if on else "",
                           task_control_revision=secrets.token_hex(16) if on else "")
                self._write(rec);self.wake.set()
                return self.settings()
            if action=="remote_settings":
                try:self.remote_settings.configure(rec,data)
                except StoreError as exc:raise RemoteError(str(exc)) from None
                self._config_state="waiting";self._config_total=0
                return self.settings()
            if action=="remote_update":
                from .github_update import UpdateError
                try:self.remote_updates.configure(rec,data)
                except UpdateError as exc:raise RemoteError(str(exc)) from None
                return self.settings()
            if action=="remote_chat":
                on=data.get("enabled");history=data.get("sync_history",False)
                if type(history) is not bool:raise RemoteError("Informe se deseja sincronizar o histórico.")
                if type(on) is not bool:raise RemoteError("Informe se deseja permitir conversa remota.")
                if on and (data.get("confirmed") is not True or not account_mode(rec) or not rec.get("enabled") or not self.access_verified()):
                    raise RemoteError("Autorize a conversa pela conta PatyHub conectada.")
                if not on:
                    self._cancel_remote_chat(rec)
                    rec["remote_chat_enabled"]=False;rec["sync_history"]=False;self.chat_mirror.reset()
                else:
                    if rec.get("chat_generation")!=rec.get("generation"):
                        rec["chat_generation"]=rec["generation"];rec["remote_chats"]={};rec["portal_chat_id"]=""
                    rec["remote_chat_enabled"]=True
                    if history and rec.get("sync_history") is not True:self.chat_mirror.reset(rec["generation"])
                    rec["sync_history"]=history
                self._write(rec);self.wake.set()
                return self.settings()
            if action=="disable":
                self.remote_settings.revoke(rec)
                self.remote_updates.revoke(rec)
                self._cancel_remote_chat(rec)
                rec["remote_chat_enabled"]=False;rec["sync_history"]=False;self.chat_mirror.reset();rec["chat_generation"]="";rec["remote_chats"]={};rec["portal_chat_id"]=""
                # Local revocation is immediate even when the relay is offline.
                prior=self._identity(rec)
                if prior and not rec.get("bound_account"):rec["bound_account"]=self._bound_seal(prior)
                rec["enabled"]=False;rec["generation"]="";rec["jobs"]={};rec["browser_authorization"]=""
                self._write(rec);self.connected=False;self.identity_confirmed=False;self.licensed=False
                revocation_confirmed=False
                try:
                    self._call(rec,"disable")
                    revocation_confirmed=True
                except Exception:pass
                if account_mode(rec):
                    rec.update(sealed="",pending_origin="",pending_sealed="",pending_mode="",pending_digest="",pending_generation="",enrollment_digest="",sealed_account="",pending_login_identity="",pending_login_token="",pending_login_generation="")
                    self._write(rec)
                if account_mode(rec):
                    self.message=("Computador desconectado." if revocation_confirmed else
                                  "Acesso interrompido neste computador; o portal não confirmou. Confira a revogação na área Computadores.")
                else:self.message="Acesso próprio desativado neste computador."
                return self.settings()
            if action=="enable":
                if self._required():raise RemoteError("Conecte a conta pelo portal PatyHub na tela de acesso.")
                if data.get("confirmed") is not True:raise RemoteError("Confirme o acesso remoto neste computador.")
                # Legacy callers retain their historical mode; account clients opt
                # in explicitly. Activation codes are accepted only for fixed first-party HTTPS.
                mode=data.get("mode","legacy")
                if mode not in ("account","legacy"):raise RemoteError("Tipo de conexão inválido.")
                is_account=mode=="account"
                old_mode=rec.get("mode","legacy")
                if rec.get("enabled") and mode!=old_mode:
                    raise RemoteError("Desconecte a conexão atual antes de mudar de modo.")
                if is_account:
                    if "origin" in data and data["origin"] not in (DEFAULT_ORIGIN,DEFAULT_ORIGIN+"/"):
                        raise RemoteError("O código da conta só pode ser enviado ao servidor oficial PatyHub.")
                    url=DEFAULT_ORIGIN
                    name=device_name(data.get("device_name","Computador PatyHub"))
                else:
                    url=origin(data.get("origin",rec["origin"]))
                    name=""
                key=data.get("setup_key","")
                if isinstance(key,str):key=key.strip()
                # If enroll committed but activate failed, the user may retry
                # using the same code still in the form without consuming it
                # again. Never store the clear activation code.
                retry_activation=(is_account and not rec.get("enabled") and old_mode=="account"
                    and rec.get("sealed") and (not key or (isinstance(key,str) and
                    rec.get("enrollment_digest")==hashlib.sha256(key.encode()).hexdigest())))
                if not retry_activation and (not rec.get("sealed") or url!=rec.get("origin") or mode!=old_mode or key):
                    if not isinstance(key,str) or not TOKEN.fullmatch(key):
                        raise RemoteError("Informe o código de ativação da conta." if is_account else "Informe a chave de instalação privada.")
                    if rec.get("enabled"):
                        raise RemoteError("Desconecte primeiro o computador atual.")
                    # Persist a sealed pending device token and generation. Retry
                    # the same enrollment idempotently if the response was lost.
                    digest=hashlib.sha256(key.encode()).hexdigest()
                    pending_mode=rec.get("pending_mode","legacy")
                    matches=rec.get("pending_origin")==url and rec.get("pending_sealed") and pending_mode==mode
                    if is_account:matches=matches and rec.get("pending_digest")==digest
                    if matches:
                        sealed=rec["pending_sealed"];token=self.unseal(sealed)
                        generation=rec.get("pending_generation") or secrets.token_hex(16)
                    else:
                        token=secrets.token_urlsafe(32);sealed=self.seal(token)
                        generation=secrets.token_hex(16)
                    rec.update(pending_origin=url,pending_sealed=sealed,pending_mode=mode,
                               pending_digest=digest if is_account else "",pending_generation=generation)
                    self._write(rec)
                    payload={"action":"enroll","setup_key":key,"device_token":token,"generation":generation}
                    if is_account:payload["device_name"]=name
                    try:self.request(ACCOUNT_ENDPOINT if is_account else url,payload)
                    except RemoteError as exc:raise RemoteError("Cadastro: "+str(exc)) from None
                    rec={"id":CONFIG,"origin":url,"mode":mode,"device_name":name,"sealed":sealed,"enabled":False,"jobs":{},"task_controls":{},"generation":generation,
                         "pending_origin":"","pending_sealed":"","pending_mode":"","pending_digest":"","pending_generation":"","enrollment_digest":digest if is_account else "","sealed_account":""}
                    self._write(rec)
                generation=secrets.token_hex(16)
                try:response=self._call(rec,"activate",generation=generation)
                except RemoteError as exc:raise RemoteError("Ativação: "+str(exc)) from None
                rec.update(enabled=True,generation=generation,jobs={},task_controls={},enrollment_digest="")
                self._account_from_response(rec,response)
                self._write(rec);self.message="Computador conectado à Conta PatyHub. Entre na mesma conta pelo celular." if is_account else "Servidor próprio conectado. Gere um código para o celular."
                self.connected=True;self.last=time.monotonic();self.wake.set()
                return self.settings()
            if action=="pair":
                if account_mode(rec):raise RemoteError("Na Conta PatyHub, basta entrar na mesma conta pelo celular.")
                if not rec.get("enabled"):raise RemoteError("Ative o acesso próprio primeiro.")
                code=secrets.token_urlsafe(24)
                self._call(rec,"pair_code",generation=rec["generation"],digest=hashlib.sha256(code.encode()).hexdigest())
                return {**self.settings(),"pairing_code":code}
            if action=="revoke":
                self.remote_settings.revoke(rec)
                self.remote_updates.revoke(rec)
                self._cancel_remote_chat(rec)
                rec["remote_chat_enabled"]=False;rec["sync_history"]=False;self.chat_mirror.reset();rec["chat_generation"]="";rec["remote_chats"]={};rec["portal_chat_id"]=""
                if not rec.get("enabled"):raise RemoteError("Acesso próprio desativado.")
                # Rotate locally before discussing remote revocation, preventing
                # execution of previously issued commands even if server is down.
                gen=secrets.token_hex(16);rec.update(enabled=False,generation="",jobs={},task_controls={},remote_task_control_enabled=False,task_control_generation="");self._write(rec)
                self.connected=False;self.identity_confirmed=False
                response=self._call(rec,"activate",generation=gen)
                self._account_from_response(rec,response)
                rec.update(enabled=True,generation=gen);self._write(rec);self.wake.set()
                self.message="Conexão deste computador renovada; tarefas antigas foram descartadas." if account_mode(rec) else "Sessões revogadas; gere outro código."
                return self.settings()
            raise RemoteError("Operação inválida.")

    def _chat_granted(self,rec):
        return bool(account_mode(rec) and rec.get("enabled") and rec.get("remote_chat_enabled") is True and rec.get("generation")
                    and rec.get("chat_generation")==rec.get("generation") and self.access_verified())

    def _chat_allowed(self,rec):
        return self._chat_granted(rec) and not getattr(self.engine,"closing",False)

    def _history_allowed(self,rec):
        # A short updater restart is not a history opt-out; keep the mirror
        # present until the user actually revokes the account/grant.
        return self._chat_granted(rec) and rec.get("sync_history") is True

    def _cancel_remote_chat(self,rec):
        for entry in rec.get("remote_chats",{}).values():
            if isinstance(entry,dict) and entry.get("status")=="running" and entry.get("job_id"):
                try:self.engine.chat.status(entry["chat_id"],entry["job_id"],cancel=True)
                except Exception:pass
                entry.update(status="cancelled",job_id="",error="Conversa remota desativada.")

    def _chat_snapshot(self,rec):
        if not self._chat_allowed(rec):return []
        records=rec.get("remote_chats",{});result=[];changed=False
        for rid,entry in list(records.items())[-30:]:
            if not isinstance(entry,dict) or not RID.fullmatch(rid):continue
            preview=""
            if entry.get("status")=="running" and entry.get("job_id"):
                try:
                    status=self.engine.chat.status(entry["chat_id"],entry["job_id"])
                    if status["status"]=="running":
                        if isinstance(status.get("partial"),str):preview=status["partial"][:3000]
                    else:
                        text=(status.get("message") or {}).get("text","")
                        entry.update(status="completed" if status["status"]=="success" else status["status"],
                                     result=str(text)[:3000],error=str(status.get("error") or "")[:500],job_id="")
                        changed=True
                except Exception:
                    entry.update(status="interrupted",error="A Central foi reiniciada ou a conversa não está disponível.",job_id="");changed=True
            elif entry.get("status")=="starting":
                # Durable receipt reserved before dispatch; never replay after a crash.
                entry.update(status="interrupted",error="Envio interrompido. Envie novamente se necessário.");changed=True
            result.append({"request_id":rid,"kind":"chat","chat_id":entry.get("chat_id",""),"status":entry.get("status","failed"),
                           "progress":("Respondendo na IA local…" if preview else "Preparando a resposta na IA local…") if entry.get("status")=="running" else "",
                           "result":preview if entry.get("status")=="running" else str(entry.get("result",""))[:3000],"error":str(entry.get("error",""))[:500]})
        if changed:self._write(rec)
        return result

    def _process_chat(self,rec,rid,text,selected_chat=None):
        if not self._chat_allowed(rec):
            return {"id":rid,"accepted":False,"message":"Autorize Conversa pelo portal na Central local."}
        if selected_chat is not None and (not self._history_allowed(rec) or not isinstance(selected_chat,str)
                or (selected_chat and not RID.fullmatch(selected_chat))):
            return {"id":rid,"accepted":False,"message":"Autorize a sincronização do histórico nesta Central."}
        records=rec.setdefault("remote_chats",{})
        if rid in records:return {"id":rid,"accepted":True,"message":"Conversa já registrada.","chat_id":records[rid].get("chat_id","")}
        if any(x.get("status") in {"running","starting"} for x in records.values() if isinstance(x,dict)):
            self._chat_snapshot(rec)
            if any(x.get("status") in {"running","starting"} for x in records.values() if isinstance(x,dict)):
                return {"id":rid,"accepted":False,"message":"Aguarde a resposta atual neste computador."}
        entry={"status":"starting","generation":rec["generation"],"result":"","error":""}
        records[rid]=entry;rec["remote_chats"]=dict(list(records.items())[-30:]);self._write(rec)
        try:
            cid=selected_chat if selected_chat is not None else rec.get("portal_chat_id")
            if cid:
                # The selected local chat must exist on this computer. Never
                # import a remote message history or resurrect a deleted chat.
                self.store.get("chat",cid)
            else:
                cid=self.engine.chat.create("Nova conversa")
                if selected_chat is None:rec["portal_chat_id"]=cid
                self._write(rec)
            entry["chat_id"]=cid
            instant=self.engine.chat.instant(cid,text)
            if instant.get("handled"):
                entry.update(status="completed",result=str(instant["message"]["text"])[:3000])
            else:
                # Remote chat is intentionally text-only; never dispatch a
                # mission or send data to online provider accounts.
                prep=self.engine.chat.prepare(cid,text,"local")
                if prep.get("local_only") is not True:
                    raise RemoteError("A IA local não está disponível.")
                providers=[{k:p.get(k) for k in ("id","url","model","adapter")} for p in prep["providers"]]
                if not self._chat_allowed(rec):raise RemoteError("Autorização revogada.")
                jid=self.engine.chat.send({"id":cid,"text":text,"local_only":True,
                                           "consent_key":prep["consent_key"],"approved_providers":providers})
                entry.update(status="running",job_id=jid)
            self._write(rec)
            return {"id":rid,"accepted":True,"message":"Conversa registrada na Central.","chat_id":cid}
        except Exception as exc:
            from .chat import ChatError
            reason=str(exc)[:500] if isinstance(exc,ChatError) else "A IA local não respondeu. Confira a Central neste computador."
            entry.update(status="failed",error=reason)
            self._write(rec)
            return {"id":rid,"accepted":True,"message":"Conversa registrada; a IA local não está pronta.","chat_id":entry.get("chat_id","")}

    @staticmethod
    def _mixed_jobs(chats,jobs):
        from itertools import zip_longest
        # Report active work before terminal receipts, and balance the two
        # categories so a long chat never starves mission updates.
        ordered=[x for pair in zip_longest(reversed(chats),reversed(jobs)) for x in pair if x is not None]
        active={"queued","running","prepared","pending","accepted","starting","checking","installing","restarting"}
        return ([j for j in ordered if j["status"] in active]+[j for j in ordered if j["status"] not in active])[:30]

    def _snapshot(self,rec):
        auto=self.engine.autonomy
        state=auto.status()
        policy=state.get("policy",{})
        mapped=rec.get("jobs",{})
        by_id={str(j.get("id")):j for j in state.get("jobs",[])}
        jobs=[]
        # Publish only tasks submitted by this relay in the current enrollment;
        # no previous conversations, local missions, provider data, attachments.
        for rid,local_id in list(mapped.items())[-30:]:
            if local_id in by_id:
                j=_job(by_id[local_id],"queue")
                entry={"request_id":rid,"kind":j["kind"],"status":j["status"],
                             "progress":j["progress"][:300],"result":j["result"][:3000],
                             "error":j["error"][:500]}
                if account_mode(rec):
                    entry["task_receipt"]=_queue_receipt(self.store,local_id)
                    entry["hold"]=j["hold"]
                jobs.append(entry)
        enabled=not getattr(self.engine,"closing",False)
        if account_mode(rec):
            from . import __version__
            chats=self._chat_snapshot(rec)
            updates=self.remote_updates.snapshot(rec)
            setting_jobs=self.remote_settings.snapshot(rec)
            history=self._history_allowed(rec);settings=self.remote_settings.granted(rec)
            special=updates+setting_jobs
            snapshot={"policy":{"mission":enabled and _submit_allowed(policy,"mission"),"computer":enabled and _submit_allowed(policy,"computer"),"chat":self._chat_allowed(rec),"history":history,"update":self.remote_updates.allowed(rec),"settings":settings,"control":self._task_control_allowed(rec),"work":self._work_allowed(rec),"work_control":self._work_control_allowed(rec)},
                      "control_revision":rec["task_control_revision"] if self._task_control_allowed(rec) else "",
                      "client_version":__version__,"jobs":self._mixed_jobs(chats,jobs)[:max(0,30-len(special))]+special}
            power=self.remote_power.snapshot(rec)
            snapshot["policy"]["power"]=power is not None
            if power is not None:snapshot["power_sync"]=power
            if self._work_allowed(rec):
                try:snapshot["work_sync"]=self.work_mirror.build(self.engine,rec["generation"],rec["work_revision"],self._work_control_allowed(rec))
                except Exception:self.work_mirror.reset() # no fresh acknowledgement on unavailable snapshot
            else:self.work_mirror.reset()
            if history:snapshot["chat_sync"]=self.chat_mirror.build(self.store,rec["generation"])
            else:self.chat_mirror.reset()
            if settings and enabled:
                try:
                    config=self.remote_settings.build(rec)
                    if config is not None:
                        snapshot["config_sync"]=config
                        self._config_total=config["instructions"]["total"]
                        if self.remote_settings.offset<self._config_total or not self.remote_settings.last_sync_at:
                            self._config_state="sending"
                except Exception:self._config_state="rejected" # preserve account/chat, surface sync failure
            elif not settings:self.remote_settings.reset()
            # Alternate large mirrors instead of letting a long profile or
            # chat page exceed the relay cap and drop the licensed connection.
            def size():return len(json.dumps(snapshot,ensure_ascii=False).encode("utf-8"))
            if size()>720000 and "chat_sync" in snapshot and "config_sync" in snapshot:
                self._settings_priority=not self._settings_priority
                snapshot.pop("chat_sync" if self._settings_priority else "config_sync")
            if size()>720000:
                if snapshot.pop("config_sync",None) is not None:self._config_state="too_large"
            if size()>720000:snapshot.pop("chat_sync",None)
            # A missing work payload never asserts freshness; server requests
            # the same changed revision again if the previous update was lost.
            if size()>720000:snapshot.pop("work_sync",None)
            return snapshot
        return {"policy":{"mission":enabled and _submit_allowed(policy,"mission"),
                          "computer":enabled and _submit_allowed(policy,"computer")},"jobs":jobs}

    def _work_saved(self,rec):
        return bool(account_mode(rec) and rec.get("enabled") and rec.get("work_enabled") is True and rec.get("generation") and
                    rec.get("work_generation")==rec["generation"] and isinstance(rec.get("work_revision"),str) and RID.fullmatch(rec["work_revision"]))
    def _work_allowed(self,rec):
        return bool(self._work_saved(rec) and self.access_verified() and not getattr(self.engine,"closing",False))
    def _work_control_allowed(self,rec):
        return bool(self._work_allowed(rec) and rec.get("work_control_enabled") is True)

    def _process_work_control(self,rec,rid,obj):
        refused=lambda message:{"id":rid,"accepted":False,"message":message}
        if not self._work_control_allowed(rec):return refused("Autorize os controles de trabalho local na Central.")
        try:
            if not isinstance(obj,str) or len(obj)>50000:return refused("Controle inválido.")
            p=json.loads(obj)
            if not isinstance(p,dict) or p.get("revision")!=rec.get("work_revision"):return refused("Autorização mudou; atualize o portal.")
            source,target,op=p.get("source"),p.get("target"),p.get("operation")
            base={"source","target","operation","revision"}
            enqueue=source=="queue" and op=="enqueue" and target==""
            create=source=="mission" and op=="new" and target==""
            if create:
                if set(p)!=base|{"title","objective"} or not isinstance(p["title"],str) or len(p["title"])>100 or not isinstance(p["objective"],str) or not 0<len(p["objective"].strip())<=12000:return refused("Tarefa inválida.")
            elif enqueue:
                if set(p)!=base|{"kind","objective","not_before"} or p["kind"] not in {"mission","computer"} or not isinstance(p["objective"],str) or not 0<len(p["objective"].strip())<=12000 or not isinstance(p["not_before"],str):return refused("Tarefa inválida.")
            elif source=="template" and op=="launch":
                if set(p)!=base|{"template_revision"} or not isinstance(p.get("template_revision"),str) or not RID.fullmatch(p["template_revision"]):return refused("Modelo inválido.")
            elif set(p)!=base:return refused("Controle inválido.")
            if not enqueue and not create and (source not in {"queue","mission","operator","template","workflow"} or not isinstance(target,str) or not RID.fullmatch(target) or op not in {"cancel","pause","resume","launch","start"}):
                return refused("Controle inválido.")
            bound=hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=False).encode("utf-8")).hexdigest()
            receipts=rec.setdefault("work_controls",{})
            old=receipts.get(rid)
            if old:
                return old.get("ack") or refused("Solicitação anterior sem confirmação; confira o estado.") if old.get("digest")==bound else refused("Identificador reutilizado.")
            if len(receipts)>=200:return refused("Limite de controles desta autorização atingido; renove o acesso local.")
            with self.engine.lock:
                if not self._work_control_allowed(rec):return refused("Autorização revogada.")
                snapshot=json.loads(build_work(self.engine,True))
                if enqueue:
                    policy=snapshot["queue_policy"]
                    if not policy.get("can_computer" if p["kind"]=="computer" else "can_dispatch"):return refused("Fila sem autorização nesta classe.")
                elif not create:
                    key={"queue":"queue","mission":"missions","operator":"operators","template":"templates","workflow":"workflows"}[source]
                    row=next((x for x in snapshot[key] if x["id"]==target),None)
                    if not row or op not in row["controls"] or source=="template" and p["template_revision"]!=row["revision"]:
                        return refused("Controle ou modelo não disponível no estado atual.")
                receipts[rid]={"digest":bound};self._write(rec) # durable pre-effect marker
                auto=self.engine.autonomy
                if enqueue:
                    auto.enqueue({"kind":p["kind"],"objective":p["objective"].strip(),"not_before":p["not_before"],"request_id":"work_"+rec["generation"]+"_"+rid})
                elif source=="queue":auto.control({"id":target,"action":op})
                elif create:self.engine.mission_quick_prepare(p["objective"].strip(),title_override=p["title"].strip())
                elif source=="mission":
                    if op=="start":
                        m=self.engine.mission_detail(target)
                        if m["status"]!="rascunho" or not m.get("workspace_isolated") or not m.get("auto_routing") or m.get("context"):return refused("Rascunho fora do escopo aprovado.")
                        prep=self.engine.mission_prepare(target)
                        if not prep.get("standing_approval"):return refused("Autorize os provedores na Central local.")
                        self.engine.start(target,m["objective"],False,[{k:x.get(k) for k in ("id","url","model","adapter")} for x in prep["providers"]],standing=True)
                    else:({"cancel":self.engine.cancel,"pause":self.engine.pause,"resume":self.engine.resume}[op])(target)
                elif source=="operator":self.engine.operator.cancel(target)
                elif source=="template":auto.launch_workflow({"id":target,"revision":p["template_revision"],"approve":True,"request_id":"work_"+rec["generation"]+"_"+rid})
                elif source=="workflow":auto.cancel_workflow({"id":target,"approve":True})
                ack={"id":rid,"accepted":True,"message":"Solicitação confirmada pela Central. Acompanhe o estado real no painel."}
                receipts[rid]["ack"]=ack;self._write(rec);return ack
        except Exception:return refused("Não foi possível confirmar a solicitação; confira a Central antes de repetir.")

    def _task_control_saved(self,rec):
        return bool(account_mode(rec) and rec.get("enabled") and rec.get("generation") and
                    rec.get("remote_task_control_enabled") is True and rec.get("task_control_generation")==rec["generation"] and
                    isinstance(rec.get("task_control_revision"),str) and RID.fullmatch(rec["task_control_revision"]))

    def _task_control_allowed(self,rec):
        return bool(self._task_control_saved(rec) and self.access_verified() and not getattr(self.engine,"closing",False))

    def _control_remote_job(self,rec,rid,obj):
        """Scope controls to relay-created jobs in this exact enrollment.
        Commit an intent before dispatch so an uncertain crash never replays.
        """
        refused=lambda message:{"id":rid,"accepted":False,"message":message}
        if not self._task_control_allowed(rec):return refused("Autorize o controle de tarefas na Central deste computador.")
        try:
            if not isinstance(obj,str) or len(obj)>240:return refused("Controle inválido.")
            payload=json.loads(obj)
            if not isinstance(payload,dict) or set(payload)!={"target","operation","revision"}:return refused("Controle inválido.")
            target,operation=payload["target"],payload["operation"]
            if not isinstance(target,str) or not RID.fullmatch(target) or operation not in {"cancel","pause","resume"}:return refused("Controle inválido.")
            old=rec.setdefault("task_controls",{}).get(rid)
            if payload.get("revision")!=rec.get("task_control_revision"):return refused("Autorização de controle mudou. Solicite novamente.")
            bound=[target,operation,payload["revision"]]
            if old:
                if old.get("command")!=bound:return refused("Identificador já utilizado.")
                return old.get("ack") or refused("Controle anterior sem confirmação. Confira o estado antes de repetir.")
            local=rec.get("jobs",{}).get(target)
            if not local:return refused("Tarefa não pertence a esta conexão.")
            state=self.engine.autonomy.status()
            item=next((j for j in state.get("jobs",[]) if j.get("id")==local),None)
            if not item:return refused("Tarefa local indisponível.")
            status=item.get("status");kind=item.get("kind")
            valid=(operation=="cancel" and status in {"queued","running","paused","dispatching"} or
                   operation=="pause" and (status=="queued" and not item.get("hold") or status=="running" and kind=="mission") or
                   operation=="resume" and (status=="queued" and item.get("hold") or status=="paused" and kind=="mission"))
            if not valid:return refused("Esse controle não se aplica ao estado atual.")
            controls=rec["task_controls"]
            if len(controls)>=120:return refused("Limite de controles desta conexão atingido; confira o trabalho na Central.")
            controls[rid]={"command":bound}
            self._write(rec)
            changed=self.engine.autonomy.control({"id":local,"action":operation})
            ack={"id":rid,"accepted":True,"message":"Controle aplicado pela Central; estado: "+str(changed.get("status",""))[:40]+"."}
            controls[rid]["ack"]=ack
            self._write(rec)
            return ack
        except Exception:return refused("Não foi possível confirmar o controle. Confira o estado na Central.")

    def _process(self,rec,command):
        if not isinstance(command,dict):return None
        expected={"id","kind","objective","generation"}
        if set(command)!=expected and not (command.get("kind")=="chat" and set(command)==expected|{"chat_id"}):return None
        rid=command["id"];kind=command["kind"];obj=command["objective"]
        if not isinstance(rid,str) or not RID.fullmatch(rid) or command["generation"]!=rec["generation"]:
            return None
        if kind=="power":
            if not account_mode(rec):return None
            if self._portal_permissions(rec).get("power") is not True:
                return {"id":rid,"kind":"power","accepted":False,"message":"Autorização não confirmada nesta comunicação."}
            return self.remote_power.accept(rec,rid,obj)
        if kind=="work_control":return self._process_work_control(rec,rid,obj)
        if kind=="control":return self._control_remote_job(rec,rid,obj)
        if kind=="settings":return self.remote_settings.accept(rec,rid,obj)
        if kind=="update":return self.remote_updates.accept(rec,rid,obj)
        if kind not in ("mission","computer","chat") or not isinstance(obj,str) or not 1<=len(obj.strip())<=(24000 if kind=="chat" else 12000):
            return {"id":rid,"accepted":False,"message":"Tarefa inválida."}
        if kind=="chat":return self._process_chat(rec,rid,obj.strip(),command.get("chat_id") if "chat_id" in command else None)
        if getattr(self.engine,"closing",False) or not _submit_allowed(self.engine.autonomy.status().get("policy",{}),kind):
            return {"id":rid,"accepted":False,"message":"Esta classe de trabalho precisa de autorização na Central local."}
        try:
            # Account-mode request IDs must be isolated by the enrolled
            # generation. A later account on the same Windows profile cannot
            # map a reused remote ID to an earlier account's local result.
            # Legacy pairing retains its established retry namespace.
            request_id=("hosted_account_"+rec["generation"]+"_"+rid
                        if account_mode(rec) else "hosted_"+rid)
            job=self.engine.autonomy.enqueue({"kind":kind,"objective":obj.strip(),"request_id":request_id})
            rec.setdefault("jobs",{})[rid]=job["id"]
            rec["jobs"]=dict(list(rec["jobs"].items())[-30:]);self._write(rec)
            return {"id":rid,"accepted":True,"message":"Tarefa registrada na Central."}
        except Exception:
            return {"id":rid,"accepted":False,"message":"Fila local recusou a tarefa. Confira permissões e capacidade."}

    def tick(self):
        with self.lock:
            rec=self._record()
            if not rec.get("enabled") or self.stop.is_set():return
            if self._required():
                if not account_mode(rec):self.licensed=False;self.identity_confirmed=False;self.connected=False;return
                if not self.access_verified():
                    self.verify_entitlement()
                    if not self.access_verified():return
            try:
                snapshot=self._snapshot(rec)
                answer=self._call(rec,"poll",generation=rec["generation"],snapshot=snapshot)
                current=self._record()
                if not current.get("enabled") or current.get("generation")!=rec["generation"] or self.stop.is_set():return
                self._account_from_response(rec,answer)
                self.connected=True;self.last=time.monotonic();self.message="Computador conectado à Conta PatyHub." if account_mode(rec) else "Servidor próprio conectado."
                if "chat_sync" in snapshot and answer.get("ok") is True and answer.get("history_ok") is not False and self._history_allowed(rec):self.chat_mirror.ack(rec["generation"])
                if "config_sync" in snapshot and self.remote_settings.granted(rec):
                    if answer.get("config_ok") is True:self.remote_settings.ack(rec["generation"])
                    elif answer.get("config_ok") is False:self.remote_settings.reset()
                self._record_portal_ack(rec,answer,snapshot)
                if "work_sync" in snapshot and self._work_allowed(rec):self.work_mirror.ack(rec["generation"],snapshot["work_sync"],answer)
                command=answer.get("command")
                if self._required() and not self.access_verified():return
                if command:
                    ack=self._process(rec,command)
                    if ack:self._call(rec,"ack",generation=rec["generation"],ack=ack)
                self.remote_updates.advance(rec)
                self.remote_settings.advance(rec)
            except RemoteError as exc:
                self.connected=False;self.identity_confirmed=False;self.licensed=False;self.message=str(exc)
            except Exception:
                self.connected=False;self.identity_confirmed=False;self.licensed=False;self.message="Conta PatyHub indisponível. Confira a conta e a fila local antes de reenviar tarefas." if account_mode(rec) else "Servidor próprio indisponível. Confira a fila local antes de reenviar tarefas."

    def _poll_interval(self):
        # Only shorten polling when the authenticated relay is explicitly
        # allowed to handle conversations. Offline/server failures back off.
        with self.lock:
            rec=self._record()
            if self.connected and (any(isinstance(e,dict) and e.get("status") in {"queued","checking","starting","installing","restarting"} for e in rec.get("remote_updates",{}).values()) or any(isinstance(e,dict) and e.get("status") in {"queued","checking","applying","running"} for e in rec.get("remote_settings_jobs",{}).values())):
                return 1.0
            if self.connected and self._chat_allowed(rec):
                active=any(isinstance(e,dict) and e.get("status") in {"starting","running"}
                           for e in rec.get("remote_chats",{}).values())
                return 1.0 if active else 2.0
            return 3.0

    def _loop(self):
        while not self.stop.is_set():
            self.tick();self.wake.wait(self._poll_interval());self.wake.clear()

    def close(self):
        self.stop.set();self.wake.set()
        if self.thread.is_alive():self.thread.join(timeout=9)
