"""Explicit runtime same-account fallback grants; only verified zero-cost models."""
from __future__ import annotations
import copy
import hmac
import secrets
import time
from .store import StoreError,uid
from .providers import ProviderError,list_models,model_cost,recommend_model

MAX_FALLBACK=2
MAX_ATTEMPTS=3
RECEIPT_SECONDS=600
VERIFY_SECONDS=60

def _specific_free(row):
    return model_cost(row)=="free" and isinstance(row.get("id"),str) and row["id"].casefold() not in {"openrouter/free","openrouter/auto"}

class ModelPool:
    ID="runtime-model-fallback"
    def __init__(self,engine):
        self.engine=engine;self.store=engine.store;self.receipts={}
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
    def call(self,pairs,snapshot,system,prompt,cancel,deadline,event,gate):
        last=None;attempts=0
        for p,key in pairs:
            pair=(p,key);pid=p["id"];grant=snapshot["approved"].get(pid)
            valid=bool(grant and self._valid(pair,grant))
            primary=p["model"];preferred=snapshot["preferred"].get(pid)
            models=[preferred,primary] if valid and preferred and preferred in snapshot["verified"].get(pid,[]) else [primary]
            tried=set()
            if valid and (pid,primary) in snapshot["failed"]:
                models.extend(x for x in self._verified(pair,grant,snapshot,cancel,deadline,event,gate) if x not in models)
            while models and attempts<MAX_ATTEMPTS:
                model=models.pop(0)
                if model in tried or (pid,model) in snapshot["failed"]:continue
                tried.add(model)
                gate()
                if cancel.is_set():raise ProviderError("Solicitação cancelada.",kind="cancelled")
                remaining=int(deadline-time.monotonic())
                if remaining<5:raise ProviderError("Prazo da operação encerrado.",kind="timeout")
                if model!=primary and (not valid or not self._valid(pair,grant) or model not in self._verified(pair,grant,snapshot,cancel,deadline,event,gate) or not self._valid(pair,grant)):continue
                if cancel.is_set():raise ProviderError("Solicitação cancelada.",kind="cancelled")
                remaining=int(deadline-time.monotonic())
                if remaining<5:raise ProviderError("Prazo da operação encerrado.",kind="timeout")
                timeout=min(20,int(p.get("timeout",60)),remaining,grant["timeout"] if valid else 15)
                cfg=dict(p,model=model,timeout=max(5,timeout))
                attempts+=1;event(f"Tentativa {attempts}/{MAX_ATTEMPTS}: {p['name']} / {model} (até {cfg['timeout']} s).")
                try:
                    reply=self.engine.caller(cfg,key,system,prompt,cancel)
                    if cancel.is_set():raise ProviderError("Solicitação cancelada.",kind="cancelled")
                    if time.monotonic()>=deadline:raise ProviderError("Prazo da operação encerrado.",kind="timeout")
                    gate()
                    if model!=primary:
                        if not self._valid(pair,grant):raise ProviderError("Autorização da alternativa revogada.",kind="cancelled")
                        snapshot["preferred"][pid]=model
                    return reply,cfg,key
                except ProviderError as exc:
                    last=exc;event(f"Modelo {model}: {exc}")
                    if cancel.is_set() or exc.kind=="cancelled":raise
                    eligible=(exc.kind in {"timeout","transport","rate_limit","model_response"} or exc.status==404 or (exc.status is not None and 500<=exc.status<600) or (exc.kind=="provider" and exc.retryable))
                    if eligible:
                        snapshot["failed"].add((pid,model))
                        if valid and attempts<MAX_ATTEMPTS:
                            ids=self._verified(pair,grant,snapshot,cancel,deadline,event,gate)
                            models.extend(x for x in ids if x not in tried and x not in models)
                    else:
                        # No same-account fallback for auth/quota or malformed request.
                        if not exc.retryable:raise
                        break
            if attempts>=MAX_ATTEMPTS:break
        raise last or ProviderError("Nenhum provedor/modelo autorizado disponível nesta operação.",kind="provider")
