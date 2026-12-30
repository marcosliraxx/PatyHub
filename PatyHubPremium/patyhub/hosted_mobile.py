"""Opt-in HTTPS relay for the existing locally authorized autonomy queue.

No inbound listener, arbitrary API proxy, remote shell, screen or credential
transfer. The owner's hosting server is a trusted intermediary, not E2EE.
"""
from __future__ import annotations
import base64, binascii, hashlib, json, re, secrets, threading, time, ssl, socket
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from .remote_dashboard import RemoteError, _job, _submit_allowed
from .store import StoreError, protect, unprotect

CONFIG = "hosted-mobile"
DEFAULT_ORIGIN = "https://patyhub.digital.log.br"
ACCOUNT_ENDPOINT = DEFAULT_ORIGIN + "/index.php?account_api=1"
ACCOUNT_DEVICES = DEFAULT_ORIGIN + "/?view=devices"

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
    def __init__(self,engine,request=None,seal=protect,unseal=unprotect,start=True):
        self.engine=engine; self.store=engine.store; self.request=request or self._request
        self.seal=seal; self.unseal=unseal; self.lock=threading.RLock()
        self.stop=threading.Event();self.wake=threading.Event();self.connected=False;self.identity_confirmed=False
        self.message="Computador não conectado.";self.last=0
        self.thread=threading.Thread(target=self._loop,name="PatyHub-HostedMobile",daemon=True)
        if start:self.thread.start()

    def _record(self):
        try:return self.store.get("remote",CONFIG)
        except StoreError:return {"id":CONFIG,"enabled":False,"origin":DEFAULT_ORIGIN,"jobs":{},"generation":""}

    def _write(self,rec):
        try:self.store.modify("remote",CONFIG,lambda d:d.update(rec))
        except StoreError:self.store.create("remote",rec)

    def _request(self,url,data):
        body=json.dumps(data,ensure_ascii=False).encode()
        if len(body)>800000:raise RemoteError("Mensagem muito grande.")
        endpoint=ACCOUNT_ENDPOINT if url==ACCOUNT_ENDPOINT else origin(url)+"/index.php?api=1"
        if data.get("action")=="enroll_account" and endpoint!=ACCOUNT_ENDPOINT:
            raise RemoteError("Servidor de conta inválido.")
        req=Request(endpoint,data=body,headers={"Content-Type":"application/json","Accept":"application/json","Cache-Control":"no-store"},method="POST")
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

    def _call(self,rec,action,**payload):
        token=self.unseal(rec["sealed"])
        if not TOKEN.fullmatch(token):raise RemoteError("Credencial local inválida.")
        if account_mode(rec) and action in ("activate","poll"):
            # Backwards-compatible capability; old clients never download a
            # photo. A cached image digest avoids retransmission every poll.
            payload["avatar_v"]=1
            current=self._identity(rec)
            if current and current.get("avatar"):
                payload["avatar_etag"]=hashlib.sha256(base64.b64decode(current["avatar"].split(",",1)[1])).hexdigest()
        return self.request(ACCOUNT_ENDPOINT if account_mode(rec) else rec["origin"],{"action":action,"device_token":token,**payload})

    def _identity(self,rec):
        if not account_mode(rec) or not rec.get("sealed_account"):return None
        try:return safe_account(json.loads(self.unseal(rec["sealed_account"])))
        except Exception:return None

    def _account_from_response(self,rec,response):
        # Only a successful authenticated first-party activate/poll may verify
        # account identity. Local labels, enrollment codes and user input never do.
        if not account_mode(rec):self.identity_confirmed=False;return
        raw=response.get("account") if isinstance(response,dict) and response.get("ok") is True else None
        identity=safe_account(raw)
        prior=self._identity(rec)
        if identity and not identity.get("avatar") and prior and prior.get("avatar") and identity["email"]==prior["email"]:
            digest=hashlib.sha256(base64.b64decode(prior["avatar"].split(",",1)[1])).hexdigest()
            if raw.get("avatar_same")==digest:identity["avatar"]=prior["avatar"]
        self.identity_confirmed=bool(identity)
        if identity and identity!=prior:
            rec["sealed_account"]=self.seal(json.dumps(identity,ensure_ascii=False))
            self._write(rec)

    def settings(self):
        with self.lock:
            rec=self._record()
            return {"enabled":bool(rec.get("enabled")),"configured":bool(rec.get("sealed")),"origin":rec.get("origin",DEFAULT_ORIGIN),
                    "mode":rec.get("mode") or ("legacy" if rec.get("sealed") else "account"),
                    "device_name":rec.get("device_name","Computador PatyHub"),"account_url":ACCOUNT_DEVICES,
                    "account":self._identity(rec),
                    "account_verified":bool(rec.get("enabled") and self.connected and self.identity_confirmed and time.monotonic()-self.last<30 and self._identity(rec)),
                    "connected":bool(rec.get("enabled") and self.connected and time.monotonic()-self.last<30),
                    "message":self.message,"raw_screen":False}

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
                       "sealed":sealed,"enabled":False,"jobs":{},"generation":generation}
            try:
                response=self._call(candidate,"activate",generation=generation)
            except RemoteError as exc:
                raise RemoteError("Ativação: "+str(exc)) from None
            identity=safe_account(response.get("account")) if isinstance(response,dict) and response.get("ok") is True else None
            if not identity or identity["email"].lower()!=email:
                raise RemoteError("O servidor não confirmou a identidade da conta.")
            candidate.update(enabled=True,sealed_account=self.seal(json.dumps(identity,ensure_ascii=False)),
                pending_origin="",pending_sealed="",pending_mode="",pending_digest="",pending_generation="",
                enrollment_digest="",pending_login_identity="",pending_login_token="",pending_login_generation="")
            self._write(candidate)
            self.identity_confirmed=True;self.connected=True;self.last=time.monotonic()
            self.message="Computador conectado à Conta PatyHub. Entre na mesma conta pelo celular."
            self.wake.set()
            return self.settings()

    def configure(self,data):
        if not isinstance(data,dict):raise RemoteError("Configuração inválida.")
        action=data.get("action")
        with self.lock:
            rec=self._record()
            if action=="refresh":return self.settings()
            if action=="disable":
                # Local revocation is immediate even when the relay is offline.
                rec["enabled"]=False;rec["generation"]="";rec["jobs"]={};self._write(rec);self.connected=False;self.identity_confirmed=False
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
                    rec={"id":CONFIG,"origin":url,"mode":mode,"device_name":name,"sealed":sealed,"enabled":False,"jobs":{},"generation":generation,
                         "pending_origin":"","pending_sealed":"","pending_mode":"","pending_digest":"","pending_generation":"","enrollment_digest":digest if is_account else "","sealed_account":""}
                    self._write(rec)
                generation=secrets.token_hex(16)
                try:response=self._call(rec,"activate",generation=generation)
                except RemoteError as exc:raise RemoteError("Ativação: "+str(exc)) from None
                rec.update(enabled=True,generation=generation,jobs={},enrollment_digest="")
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
                if not rec.get("enabled"):raise RemoteError("Acesso próprio desativado.")
                # Rotate locally before discussing remote revocation, preventing
                # execution of previously issued commands even if server is down.
                gen=secrets.token_hex(16);rec.update(enabled=False,generation="",jobs={});self._write(rec)
                self.connected=False;self.identity_confirmed=False
                response=self._call(rec,"activate",generation=gen)
                self._account_from_response(rec,response)
                rec.update(enabled=True,generation=gen);self._write(rec);self.wake.set()
                self.message="Conexão deste computador renovada; tarefas antigas foram descartadas." if account_mode(rec) else "Sessões revogadas; gere outro código."
                return self.settings()
            raise RemoteError("Operação inválida.")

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
                jobs.append({"request_id":rid,"kind":j["kind"],"status":j["status"],
                             "progress":j["progress"][:300],"result":j["result"][:3000],
                             "error":j["error"][:500]})
        enabled=not getattr(self.engine,"closing",False)
        return {"policy":{"mission":enabled and _submit_allowed(policy,"mission"),
                          "computer":enabled and _submit_allowed(policy,"computer")},"jobs":jobs}

    def _process(self,rec,command):
        if not isinstance(command,dict) or set(command)!={"id","kind","objective","generation"}:
            return None
        rid=command["id"];kind=command["kind"];obj=command["objective"]
        if not isinstance(rid,str) or not RID.fullmatch(rid) or command["generation"]!=rec["generation"]:
            return None
        if kind not in ("mission","computer") or not isinstance(obj,str) or not 1<=len(obj.strip())<=12000:
            return {"id":rid,"accepted":False,"message":"Tarefa inválida."}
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
            try:
                answer=self._call(rec,"poll",generation=rec["generation"],snapshot=self._snapshot(rec))
                current=self._record()
                if not current.get("enabled") or current.get("generation")!=rec["generation"] or self.stop.is_set():return
                self._account_from_response(rec,answer)
                self.connected=True;self.last=time.monotonic();self.message="Computador conectado à Conta PatyHub." if account_mode(rec) else "Servidor próprio conectado."
                command=answer.get("command")
                if command:
                    ack=self._process(rec,command)
                    if ack:self._call(rec,"ack",generation=rec["generation"],ack=ack)
            except Exception:
                self.connected=False;self.identity_confirmed=False;self.message="Conta PatyHub indisponível. Confira a conta e a fila local antes de reenviar tarefas." if account_mode(rec) else "Servidor próprio indisponível. Confira a fila local antes de reenviar tarefas."

    def _loop(self):
        while not self.stop.is_set():
            self.tick();self.wake.wait(3);self.wake.clear()

    def close(self):
        self.stop.set();self.wake.set()
        if self.thread.is_alive():self.thread.join(timeout=9)
