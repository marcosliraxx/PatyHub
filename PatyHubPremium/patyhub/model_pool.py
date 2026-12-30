"""Fair routing across approved accounts, plus explicit verified zero-cost model alternatives."""
from __future__ import annotations
import copy
import hmac
import secrets
import time
from .store import StoreError,uid
from .providers import ProviderError,list_models,model_cost,recommend_model

MAX_FALLBACK=2
MAX_ATTEMPTS=3
RATE_COOLDOWN=60
QUOTA_COOLDOWN=300
RECEIPT_SECONDS=600
VERIFY_SECONDS=60

def _specific_free(row):
    return model_cost(row)=="free" and isinstance(row.get("id"),str) and row["id"].casefold() not in {"openrouter/free","openrouter/auto"}

class ModelPool:
    ID="runtime-model-fallback"
    def __init__(self,engine):
        self.engine=engine;self.store=engine.store;self.receipts={};self.cooldowns={}
    def _record(self):
        try:return self.store.get("consent",self.ID)
        except StoreError:return self.store.create("consent",{"id":self.ID,"salt":secrets.token_hex(32),"grants":{}})
    def _fingerprint(self,pair,record):
        return self.engine.consent._fingerprint(pair,record["salt"])
    def public(self):
        with self.engine.lock:
            record=self._record();rows=[]
            for p in self.store.all("provider"):
                try:
                    pair=self.engine._provider_snapshot(p["id"])
                    token=self._fingerprint(pair,record)
                except Exception:token=""
                grant=record["grants"].get(p["id"],{})
                valid=bool(token) and hmac.compare_digest(grant.get("fingerprint",""),token)
                rows.append({"id":p["id"],"name":p["name"],"url":p["url"],"model":p.get("model",""),"model_cost":p.get("model_cost","unknown"),
                             "enabled":valid and bool(grant.get("model_ids")),"model_ids":grant.get("model_ids",[]) if valid else [],
                             "timeout":grant.get("timeout",15) if valid else 15,"policy":"free_only","consent_token":token})
            return {"providers":rows}
    def discover(self,provider_id):
        if not isinstance(provider_id,str):raise ProviderError("Conta inválida.")
        with self.engine.lock:
            pair=self.engine._provider_snapshot(provider_id);record=self._record();token=self._fingerprint(pair,record)
        p,key=pair
        rows=list_models(dict(p,timeout=10),key)
        free=[dict(row,cost="free") for row in rows if row.get("id")!=p["model"] and _specific_free(row)]
        ordered=[]
        while free:
            chosen=recommend_model(free,"","free_only")
            if not chosen:break
            row=next(r for r in free if r["id"]==chosen)
            ordered.append(row);free.remove(row)
            if len(ordered)>=100:break
        with self.engine.lock:
            if self._fingerprint(self.engine._provider_snapshot(provider_id),record)!=token:raise ProviderError("A conta mudou. Atualize os modelos.")
            stamp=time.monotonic();self.receipts={k:v for k,v in self.receipts.items() if v["expires"]>stamp}
            if len(self.receipts)>=64:self.receipts.pop(next(iter(self.receipts)))
            receipt=secrets.token_urlsafe(24)
            self.receipts[receipt]={"provider_id":provider_id,"fingerprint":token,"ids":{r["id"] for r in ordered},"expires":stamp+RECEIPT_SECONDS}
        return {"provider_id":provider_id,"models":ordered,"receipt":receipt,"consent_token":token,"policy":"free_only"}
    def save(self,data):
        if not isinstance(data,dict) or not isinstance(data.get("provider_id"),str) or type(data.get("enabled")) is not bool:
            raise ProviderError("Informe a autorização explícita da conta.")
        pid=data["provider_id"]
        with self.engine.lock:
            record=self._record();grants=dict(record["grants"])
            if not data["enabled"]:
                grants.pop(pid,None)
            else:
                receipt=self.receipts.get(data.get("receipt",""))
                pair=self.engine._provider_snapshot(pid);token=self._fingerprint(pair,record)
                ids=data.get("model_ids");timeout=data.get("timeout",15)
                if data.get("policy","free_only")!="free_only" or type(timeout) is not int or not 5<=timeout<=20:
                    raise ProviderError("Somente alternativas com custo zero confirmado; tempo entre 5 e 20 segundos.")
                if not isinstance(ids,list) or not 1<=len(ids)<=MAX_FALLBACK or any(not isinstance(x,str) for x in ids) or len(set(ids))!=len(ids):
                    raise ProviderError("Escolha de um a dois modelos alternativos.")
                if not receipt or receipt["expires"]<=time.monotonic() or receipt["provider_id"]!=pid or receipt["fingerprint"]!=token or data.get("consent_token")!=token or not all(x in receipt["ids"] for x in ids):
                    raise ProviderError("Descubra novamente os modelos e confirme as alternativas gratuitas.")
                grants[pid]={"fingerprint":token,"model_ids":ids,"timeout":timeout,"revision":uid(),"policy":"free_only"}
                self.receipts.pop(data["receipt"],None)
            self.store.modify("consent",self.ID,lambda d:d.update(grants=grants))
        return self.public()
    def snapshot(self,pairs):
        # Internal operation state; no keys or new routes in public responses.
        with self.engine.lock:
            record=self._record();approved={}
            for pair in pairs:
                p,secret=pair;grant=record["grants"].get(p["id"])
                if grant and hmac.compare_digest(grant.get("fingerprint",""),self._fingerprint(pair,record)):
                    approved[p["id"]]=copy.deepcopy(grant)
            return {"approved":approved,"verified":{},"verified_at":{},"preferred":{},"failed":set()}
    def _valid(self,pair,grant):
        with self.engine.lock:
            record=self._record();current=record["grants"].get(pair[0]["id"])
            if current!=grant:return False
            try:latest=self.engine._provider_snapshot(pair[0]["id"])
            except Exception:return False
            return hmac.compare_digest(grant["fingerprint"],self._fingerprint(pair,record)) and hmac.compare_digest(grant["fingerprint"],self._fingerprint(latest,record))
    def _verified(self,pair,grant,snapshot,cancel,deadline,event,gate):
        pid=pair[0]["id"]
        if pid in snapshot["verified"] and time.monotonic()-snapshot["verified_at"].get(pid,0)<VERIFY_SECONDS:return snapshot["verified"][pid]
        gate()
        if cancel.is_set() or deadline-time.monotonic()<10 or not self._valid(pair,grant):return []
        event("Conferindo alternativas gratuitas no catálogo da mesma conta.")
        try:
            rows=list_models(dict(pair[0],timeout=5),pair[1],cancel,deadline=min(deadline,time.monotonic()+10))
            free={r["id"] for r in rows if _specific_free(r)}
            ids=[x for x in grant["model_ids"] if x in free]
        except ProviderError:
            ids=[];event("Não foi possível verificar o custo atual das alternativas; nenhuma será usada.")
        snapshot["verified"][pid]=ids
        snapshot["verified_at"][pid]=time.monotonic()
        return ids
    def _cooldown_key(self,pair):
        return self._fingerprint(pair,self._record())
    def call(self,pairs,snapshot,system,prompt,cancel,deadline,event,gate):
        # Every explicitly authorized account gets its primary/known-good attempt
        # before any one account spends the remaining retry budget.
        last=None;attempts=0;alternates=[]
        pairs=list(pairs)
        budget=max(MAX_ATTEMPTS,len(pairs)+MAX_FALLBACK)
        def cooldown(pair,seconds=None):
            with self.engine.lock:
                stamp=time.monotonic()
                self.cooldowns={k:v for k,v in self.cooldowns.items() if v>stamp}
                token=self._cooldown_key(pair)
                if seconds:
                    self.cooldowns[token]=stamp+seconds
                return self.cooldowns.get(token,0)>stamp
        def valid_grant(pair):
            grant=snapshot["approved"].get(pair[0]["id"])
            return grant if grant and self._valid(pair,grant) else None
        def check():
            gate()
            if cancel.is_set():raise ProviderError("Solicitação cancelada.",kind="cancelled")
            if deadline-time.monotonic()<5:raise ProviderError("Prazo da operação encerrado.",kind="timeout")
        def attempt(pair,model,reserved=0,grant=None):
            nonlocal attempts,last
            p,key=pair;pid=p["id"];primary=p["model"]
            check()
            remaining=int(deadline-time.monotonic())-reserved
            if remaining<5:return None,"skipped"
            if model!=primary and (not grant or not self._valid(pair,grant) or model not in snapshot["verified"].get(pid,[])):
                return None,"skipped"
            timeout=min(20,int(p.get("timeout",60)),remaining,grant["timeout"] if grant else 15)
            # A sole loopback model may need time for an initial cold start.
            from .providers import is_ollama_local
            if is_ollama_local(p) and grant is None:timeout=min(int(p.get("timeout",60)),remaining,45)
            cfg=dict(p,model=model,timeout=max(5,timeout))
            attempts+=1;event(f"Tentativa {attempts}/{budget}: {p['name']} / {model} (até {cfg['timeout']} s).")
            try:
                reply=self.engine.provider_health.observe(self.engine.caller,p,cfg,key,system,prompt,cancel)
                if not isinstance(reply,str) or not reply.strip():raise ProviderError("Resposta vazia.",retryable=True,kind="model_response")
                if cancel.is_set():raise ProviderError("Solicitação cancelada.",kind="cancelled")
                if time.monotonic()>=deadline:raise ProviderError("Prazo da operação encerrado.",kind="timeout")
                gate()
                if model!=primary:
                    if not self._valid(pair,grant):raise ProviderError("Autorização da alternativa revogada.",kind="cancelled")
                    snapshot["preferred"][pid]=model
                event(f"Resposta recebida de {p['name']} / {model}.")
                return (reply,cfg,key),"success"
            except ProviderError as exc:
                last=exc;event(f"{p['name']} / {model}: {exc}")
                if cancel.is_set() or exc.kind=="cancelled":raise
                if exc.kind in {"quota","rate_limit"} or exc.status in {402,429}:
                    cooldown(pair,QUOTA_COOLDOWN if exc.kind=="quota" or exc.status==402 else RATE_COOLDOWN)
                    event(f"Conta {p['name']} temporariamente indisponível por cota/limite; tentando outra conta autorizada.")
                    return None,"account"
                eligible=(exc.kind in {"timeout","transport","model_response","tokens"} or exc.status==404 or
                          (exc.status is not None and 500<=exc.status<600) or (exc.kind=="provider" and exc.retryable))
                if eligible:
                    snapshot["failed"].add((pid,model))
                    return None,"model"
                if exc.retryable:return None,"account"
                # Preserve fail-closed behavior for invalid/unexpected requests.
                raise
        for index,pair in enumerate(pairs):
            p,key=pair;pid=p["id"]
            if cooldown(pair):
                event(f"Conta {p['name']} em pausa por limite/cota; tentando outra conta autorizada.")
                continue
            grant=valid_grant(pair);primary=p["model"];preferred=snapshot["preferred"].get(pid)
            model=primary
            if grant and preferred and preferred in snapshot["verified"].get(pid,[]) and (pid,preferred) not in snapshot["failed"]:
                # Verify the cost again when cached catalogue expires.
                if preferred in self._verified(pair,grant,snapshot,cancel,deadline-5*(len(pairs)-index-1),event,gate):model=preferred
            if (pid,model) not in snapshot["failed"]:
                result,state=attempt(pair,model,5*(len(pairs)-index-1),grant)
                if result:return result
            else:state="model"
            if grant and state=="model":
                alternates.append((pair,grant,model))
        for pair,grant,model in alternates:
            if attempts>=budget:break
            if cooldown(pair):continue
            p,key=pair;pid=p["id"]
            if not self._valid(pair,grant):continue
            ids=self._verified(pair,grant,snapshot,cancel,deadline,event,gate)
            for alt in ids:
                if attempts>=budget:break
                if alt==model or (pid,alt) in snapshot["failed"]:continue
                result,state=attempt(pair,alt,grant=grant)
                if result:return result
                if state=="account":break
        raise last or ProviderError("Nenhum provedor/modelo autorizado disponível nesta operação; contas em pausa por limite/cota ou sem resposta.",kind="provider")
