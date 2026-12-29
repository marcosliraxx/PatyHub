"""Revocable standing permission for text inference on exact account/model routes."""
import hashlib,hmac,json,secrets
from .store import StoreError,now
class ConsentService:
    ID="provider-text-consent"
    def __init__(self,engine):self.engine=engine;self.store=engine.store
    def _record(self):
        try:return self.store.get("consent",self.ID)
        except StoreError:
            return self.store.create("consent",{"id":self.ID,"salt":secrets.token_hex(32),"grants":{}})
    def _fingerprint(self,pair,salt):
        p,secret=pair
        # Local keyed fingerprint, never exposed; exact model and cost must match.
        value=json.dumps([p.get(k) for k in ("id","url","adapter","model","model_mode","model_policy","model_cost","consent_revision")]+[secret],ensure_ascii=False)
        return hmac.new(bytes.fromhex(salt),value.encode(),hashlib.sha256).hexdigest()
    def decorate(self,providers):
        with self.engine.lock:
            r=self._record();rows=[]
            for p in providers:
                try:token=self._fingerprint(self.engine._provider_snapshot(p["id"]),r["salt"])
                except Exception:token=""
                rows.append(dict(p,consent_token=token))
            return rows
    def allowed(self,pairs):
        with self.engine.lock:
            r=self._record();return bool(pairs) and all(hmac.compare_digest(r["grants"].get(p["id"],""),self._fingerprint((p,s),r["salt"])) for p,s in pairs)
    def list(self):
        with self.engine.lock:
            r=self._record();out=[]
            for p in self.store.all("provider"):
                try:enabled=self.allowed([self.engine._provider_snapshot(p["id"])])
                except Exception:enabled=False
                out.append({"id":p["id"],"name":p["name"],"url":p["url"],"adapter":p["adapter"],"model":p.get("model",""),"model_cost":p.get("model_cost","unknown"),"enabled":enabled})
            return self.decorate(out)
    def save(self,data):
        from .engine import EngineError
        if not isinstance(data.get("enabled"),bool) or not isinstance(data.get("approved_providers"),list):raise EngineError("Informe a autorização explícita.")
        with self.engine.lock:
            r=self._record();grants=dict(r["grants"])
            for route in data["approved_providers"]:
                if not isinstance(route,dict) or not isinstance(route.get("id"),str):raise EngineError("Conta inválida.")
                if not data["enabled"]:grants.pop(route["id"],None);continue
                pair=self.engine._provider_snapshot(route["id"])
                if {k:route.get(k) for k in ("id","url","adapter","model")}!={k:pair[0].get(k) for k in ("id","url","adapter","model")} or not isinstance(route.get("consent_token"),str) or not hmac.compare_digest(route["consent_token"],self._fingerprint(pair,r["salt"])):raise EngineError("A conta, credencial ou custo mudou. Confira novamente.")
                grants[route["id"]]=self._fingerprint(pair,r["salt"])
            self.store.modify("consent",self.ID,lambda d:d.update(grants=grants))
            return self.list()
