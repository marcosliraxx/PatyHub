"""Opt-in HTTPS relay for the existing locally authorized autonomy queue.

No inbound listener, arbitrary API proxy, remote shell, screen or credential
transfer. The owner's hosting server is a trusted intermediary, not E2EE.
"""
from __future__ import annotations
import hashlib, json, re, secrets, threading, time, ssl, socket
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from .remote_dashboard import RemoteError, _job, _submit_allowed
from .store import StoreError, protect, unprotect

CONFIG = "hosted-mobile"
DEFAULT_ORIGIN = "https://patyhub.digital.log.br"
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
        self.stop=threading.Event();self.wake=threading.Event();self.connected=False
        self.message="Acesso próprio desativado.";self.last=0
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
        req=Request(url+"/index.php?api=1",data=body,headers={"Content-Type":"application/json","Accept":"application/json","Cache-Control":"no-store"},method="POST")
        allowed={
            "Chave de instalação inválida.", "Servidor já associado a um computador.",
            "Dispositivo não autorizado.", "Acesso desativado.", "Hospedagem sem diretório privado reconhecido.",
            "Diretório privado indisponível.", "Armazenamento não pode ficar na pasta pública.",
            "Não foi possível criar armazenamento privado.", "Armazenamento privado indisponível.", "Configure a raiz do domínio na pasta public.",
            "Não foi possível gravar estado.", "Estado indisponível.", "Servidor indisponível. Confira a configuração de hospedagem.",
            "Servidor ocupado.", "Estado excedeu limite.", "Solicitação recusada."
        }
        try:
            with build_opener(NoRedirect()).open(req,timeout=12) as res:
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
        return self.request(rec["origin"],{"action":action,"device_token":token,**payload})

    def settings(self):
        with self.lock:
            rec=self._record()
            return {"enabled":bool(rec.get("enabled")),"configured":bool(rec.get("sealed")),"origin":rec.get("origin",DEFAULT_ORIGIN),
                    "connected":bool(rec.get("enabled") and self.connected and time.monotonic()-self.last<30),
                    "message":self.message,"raw_screen":False}

    def configure(self,data):
        if not isinstance(data,dict):raise RemoteError("Configuração inválida.")
        action=data.get("action")
        with self.lock:
            rec=self._record()
            if action=="refresh":return self.settings()
            if action=="disable":
                # Local revocation is immediate even when the relay is offline.
                rec["enabled"]=False;rec["generation"]="";rec["jobs"]={};self._write(rec);self.connected=False
                try:self._call(rec,"disable")
                except Exception:pass
                self.message="Acesso próprio desativado neste computador."
                return self.settings()
            if action=="enable":
                if data.get("confirmed") is not True:raise RemoteError("Confirme o acesso remoto neste computador.")
                url=origin(data.get("origin",rec["origin"]))
                key=data.get("setup_key","")
                if isinstance(key,str):key=key.strip()
                if not rec.get("sealed") or url!=rec.get("origin") or key:
                    if not isinstance(key,str) or not TOKEN.fullmatch(key):raise RemoteError("Informe a chave de instalação privada.")
                    # Persist a sealed pending token first. A lost enrollment response
                    # can be retried with the same key/token, never a second device.
                    if rec.get("pending_origin")==url and rec.get("pending_sealed"):
                        sealed=rec["pending_sealed"];token=self.unseal(sealed)
                    else:
                        token=secrets.token_urlsafe(32);sealed=self.seal(token)
                        rec.update(pending_origin=url,pending_sealed=sealed)
                        self._write(rec)
                    generation=secrets.token_hex(16)
                    try:self.request(url,{"action":"enroll","setup_key":key,"device_token":token,"generation":generation})
                    except RemoteError as exc:raise RemoteError("Cadastro: "+str(exc)) from None
                    rec={"id":CONFIG,"origin":url,"sealed":sealed,"enabled":False,"jobs":{},"generation":generation,
                         "pending_origin":"","pending_sealed":""}
                    self._write(rec)
                generation=secrets.token_hex(16)
                try:self._call(rec,"activate",generation=generation)
                except RemoteError as exc:raise RemoteError("Ativação: "+str(exc)) from None
                rec.update(enabled=True,generation=generation,jobs={})
                self._write(rec);self.message="Servidor próprio conectado. Gere um código para o celular."
                self.connected=True;self.last=time.monotonic();self.wake.set()
                return self.settings()
            if action=="pair":
                if not rec.get("enabled"):raise RemoteError("Ative o acesso próprio primeiro.")
                code=secrets.token_urlsafe(24)
                self._call(rec,"pair_code",generation=rec["generation"],digest=hashlib.sha256(code.encode()).hexdigest())
                return {**self.settings(),"pairing_code":code}
            if action=="revoke":
                if not rec.get("enabled"):raise RemoteError("Acesso próprio desativado.")
                # Rotate locally before discussing remote revocation, preventing
                # execution of previously issued commands even if server is down.
                gen=secrets.token_hex(16);rec.update(enabled=False,generation="",jobs={});self._write(rec)
                self.connected=False
                self._call(rec,"activate",generation=gen)
                rec.update(enabled=True,generation=gen);self._write(rec);self.wake.set()
                self.message="Sessões revogadas; gere outro código."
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
            job=self.engine.autonomy.enqueue({"kind":kind,"objective":obj.strip(),"request_id":"hosted_"+rid})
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
                self.connected=True;self.last=time.monotonic();self.message="Servidor próprio conectado."
                command=answer.get("command")
                if command:
                    ack=self._process(rec,command)
                    if ack:self._call(rec,"ack",generation=rec["generation"],ack=ack)
            except Exception:
                self.connected=False;self.message="Servidor próprio indisponível. Confira a fila local antes de reenviar tarefas."

    def _loop(self):
        while not self.stop.is_set():
            self.tick();self.wake.wait(3);self.wake.clear()

    def close(self):
        self.stop.set();self.wake.set()
        if self.thread.is_alive():self.thread.join(timeout=9)
