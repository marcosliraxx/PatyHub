"""Separate persistent approval for the bounded computer operator."""
from __future__ import annotations
import hmac
from pathlib import Path
from .store import StoreError,uid,now
from .chat import ChatError
class ComputerConsent:
    ID="computer-mode"
    def __init__(self,engine):self.engine=engine;self.store=engine.store
    def record(self):
        try:return self.store.get("consent",self.ID)
        except StoreError:return {"id":self.ID,"enabled":False,"scope":None,"routes":{},"revision":""}
    def current(self):
        with self.engine.lock:
            r=self.record()
            ready=self.engine.consent.decorate(self.engine._ready_auto_providers())
            # Suggestions only: no root is granted unless user confirms it.
            candidates=[Path.home()/x for x in ("Desktop","Documents","Downloads")]+[self.store.directory/"Workspaces"]
            roots=[str(p) for p in candidates if p.is_dir() and not p.is_symlink()]
            return {"enabled":r["enabled"],"scope":r.get("scope"),"providers":ready,"default_roots":roots,"standing_approval":self.allowed(r.get("scope"),ready)}
    def allowed(self,scope,providers):
        r=self.record()
        if not r.get("enabled") or scope!=r.get("scope") or not providers:return False
        approved=r.get("routes",{})
        return set(approved)=={p["id"] for p in providers} and all(isinstance(p.get("consent_token"),str) and p["consent_token"] and hmac.compare_digest(approved.get(p["id"],""),p["consent_token"]) for p in providers)
    def save(self,data):
        from .computer_mode import validate_computer_scope
        with self.engine.lock:
            r=self.record()
            enabled=data.get("enabled")
            if not isinstance(enabled,bool):raise ChatError("Informe se deseja ativar o Modo Computador.")
            if enabled:
                scope=validate_computer_scope(data.get("scope"))
                ready=self.engine.consent.decorate(self.engine._ready_auto_providers())
                expected={p["id"]:{k:p.get(k) for k in ("id","url","adapter","model","consent_token")} for p in ready}
                submitted=data.get("approved_providers")
                if not ready or not isinstance(submitted,list) or any(not isinstance(x,dict) for x in submitted):raise ChatError("Confirme as contas que poderão receber observações.")
                if len(submitted)!=len(expected) or any(x!=expected.get(x.get("id")) for x in submitted) or len({x["id"] for x in submitted})!=len(expected):
                    raise ChatError("As contas ou os custos mudaram. Confira novamente.")
                result={"enabled":True,"scope":scope,"routes":{p["id"]:p["consent_token"] for p in ready},"revision":uid(),"approved_at":now()}
            else:result={"enabled":False,"scope":r.get("scope"),"routes":{},"revision":uid(),"approved_at":now()}
            try:self.store.modify("consent",self.ID,lambda d:d.update(result))
            except StoreError:self.store.create("consent",{"id":self.ID,**result})
            # Changed or revoked scope cancels any prior computer operator.
            op=self.engine.operator
            with op.lock:
                for id in list(op.active):
                    if op.detail(id)["scope"].get("mode")=="computer":op.cancel(id)
            return self.current()
