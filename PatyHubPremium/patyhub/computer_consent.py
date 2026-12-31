"""One persistent bounded operator grant and separately enforced exclusion rules."""
from __future__ import annotations
import hmac
from pathlib import Path
from .store import StoreError,uid,now
from .chat import ChatError

class ComputerConsent:
    ID="computer-mode"
    RULES_ID="computer-rules"
    def __init__(self,engine):self.engine=engine;self.store=engine.store
    def record(self):
        try:return self.store.get("consent",self.ID)
        except StoreError:return {"id":self.ID,"enabled":False,"scope":None,"routes":{},"revision":"","rules_revision":""}
    def rules(self):
        try:r=self.store.get("consent",self.RULES_ID)
        except StoreError:r={}
        return {"excluded_roots":r.get("excluded_roots",[]),"block_apps":r.get("block_apps",False),
                "block_browser":r.get("block_browser",False),"revision":r.get("revision","")}
    def defaults(self):
        from .computer_mode import _existing_folder,OperatorError
        # Known personal work areas only. Never a whole volume/profile or
        # a junction, network location, credentials or application data.
        candidates=[Path.home()/x for x in ("Desktop","Documents","Downloads","Pictures","Videos","Music")]+[self.store.directory/"Workspaces"]
        roots=[]
        for raw in candidates:
            try:p=str(_existing_folder(str(raw)))
            except OperatorError:continue
            if p not in roots:roots.append(p)
        return roots
    def basic_enabled(self):
        r=self.record()
        return bool(r.get("basic_enabled",not r.get("revision") or r.get("enabled")) and not self.rules()["block_apps"])
    def basic_scope(self):
        return {"mode":"computer","roots":[],"allow_apps":True,"allow_browser":False}
    def basic_revision(self):
        return (self.record().get("revision",""), self.rules()["revision"])
    def allowed_basic(self,scope):
        return self.basic_enabled() and scope==self.basic_scope()
    def current(self):
        with self.engine.lock:
            r=self.record();ready=self.engine.consent.decorate(self.engine._ready_auto_providers())
            return {"enabled":r["enabled"],"scope":r.get("scope"),"base_scope":r.get("base_scope",r.get("scope")),
                    "rules":self.rules(),"providers":ready,"default_roots":self.defaults(),
                    "local_approval":self.allowed_local(r.get("scope")),"basic_enabled":self.basic_enabled(),
                    "standing_approval":self.allowed(r.get("scope"),ready)}
    def allowed_local(self,scope):
        r=self.record()
        return bool(r.get("enabled") and scope is not None and scope==r.get("scope")
                    and r.get("rules_revision","")==self.rules()["revision"])
    def allowed(self,scope,providers):
        r=self.record()
        if not self.allowed_local(scope) or not isinstance(providers,list) or not providers:return False
        approved=r.get("routes",{})
        return set(approved)=={p["id"] for p in providers} and all(isinstance(p.get("consent_token"),str) and p["consent_token"] and hmac.compare_digest(approved.get(p["id"],""),p["consent_token"]) for p in providers)
    def _cancel(self):
        # Changed/revoked rules or scope cancel work before new actions.
        op=self.engine.operator
        with op.lock:
            for id in list(op.active):
                if op.detail(id)["scope"].get("mode")=="computer":op.cancel(id)
    def _save_record(self,result):
        try:self.store.modify("consent",self.ID,lambda d:d.update(result))
        except StoreError:self.store.create("consent",{"id":self.ID,**result})
    def save_rules(self,data):
        from .computer_mode import validate_exclusions
        if not isinstance(data,dict) or set(data)!={"excluded_roots","block_apps","block_browser"}:
            raise ChatError("Informe as regras do piloto.")
        if type(data["block_apps"]) is not bool or type(data["block_browser"]) is not bool:
            raise ChatError("Informe as regras de aplicativos e navegador.")
        changes={"excluded_roots":validate_exclusions(data["excluded_roots"]),"block_apps":data["block_apps"],"block_browser":data["block_browser"]}
        with self.engine.lock:
            old=self.rules()
            if all(old[k]==v for k,v in changes.items()):return self.current()
            changes["revision"]=uid()
            try:self.store.modify("consent",self.RULES_ID,lambda d:d.update(changes))
            except StoreError:self.store.create("consent",{"id":self.RULES_ID,**changes})
            # Changing the rules never silently widens a live grant. Keep
            # prior base scope for a new single-click authorization.
            r=self.record()
            self._save_record({"enabled":False,"scope":r.get("scope"),"base_scope":r.get("base_scope",r.get("scope")),
                               "routes":{},"revision":uid(),"rules_revision":changes["revision"],"approved_at":now()})
            self._cancel()
            return self.current()
    def save(self,data):
        from .computer_mode import validate_computer_scope,excluded_path
        if "rules" in data:
            if set(data)!={"rules"}:raise ChatError("Salve as regras separadamente da autorização.")
            return self.save_rules(data["rules"])
        with self.engine.lock:
            r=self.record()
            enabled=data.get("enabled")
            if set(data)=={"basic_enabled"}:
                if type(data["basic_enabled"]) is not bool:raise ChatError("Informe se deseja liberar comandos básicos.")
                self._save_record({**r,"basic_enabled":data["basic_enabled"],"revision":uid()})
                self._cancel()
                return self.current()
            if not isinstance(enabled,bool):raise ChatError("Informe se deseja ativar o Modo Piloto.")
            rules=self.rules()
            if enabled:
                if data.get("rules_revision","")!=rules["revision"]:
                    raise ChatError("As Regras mudaram. Confira novamente o alcance do piloto.")
                proposed=data.get("scope")
                if not isinstance(proposed,dict):raise ChatError("Informe o alcance do piloto.")
                base=validate_computer_scope({k:proposed.get(k) for k in ("mode","roots","allow_apps","allow_browser")})
                scope=dict(base,allow_apps=base["allow_apps"] and not rules["block_apps"],
                           allow_browser=base["allow_browser"] and not rules["block_browser"],
                           excluded_roots=rules["excluded_roots"])
                scope["roots"]=[p for p in scope["roots"] if not excluded_path(scope,p)]
                scope=validate_computer_scope(scope)
                ready=self.engine.consent.decorate(self.engine._ready_auto_providers())
                expected={p["id"]:{k:p.get(k) for k in ("id","url","adapter","model","consent_token")} for p in ready}
                submitted=data.get("approved_providers")
                # An empty exact roster is legitimate: deterministic commands
                # run without IA. New AI routes still require authorization.
                if not isinstance(submitted,list) or any(not isinstance(x,dict) or not isinstance(x.get("id"),str) for x in submitted):
                    raise ChatError("Confirme as contas que poderão receber observações.")
                if len(submitted)!=len(expected) or any(x!=expected.get(x.get("id")) for x in submitted) or len({x["id"] for x in submitted})!=len(expected) or any(not p.get("consent_token") for p in ready):
                    raise ChatError("As contas ou os custos mudaram. Confira novamente.")
                result={"enabled":True,"base_scope":base,"scope":scope,"routes":{p["id"]:p["consent_token"] for p in ready},
                        "revision":uid(),"rules_revision":rules["revision"],"approved_at":now()}
            else:
                result={"enabled":False,"basic_enabled":False,"scope":r.get("scope"),"base_scope":r.get("base_scope",r.get("scope")),"routes":{},
                        "revision":uid(),"rules_revision":rules["revision"],"approved_at":now()}
            self._save_record(result);self._cancel()
            return self.current()
