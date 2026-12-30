"""Recurring goals. The Central owns the instance lock, even in headless mode."""
import threading
import time
from ..autonomy import JOB_TERMINAL,KIND
from ..access_gate import account_allowed
from ..store import StoreError
from ..storage.audit_trail import log

class Goals:
    def __init__(self,engine):
        self.engine=engine
        self.store=engine.store
        self.stop=threading.Event()
        self.thread=threading.Thread(target=self.loop,name="Goals",daemon=True)

    def create(self,text,minutes,term):
        if type(minutes) is not int or not 5<=minutes<=525600:
            raise StoreError("Escolha um intervalo de 5 minutos a 1 ano.")
        policy=self.engine.autonomy._policy()
        valid,reason=self.engine.autonomy._check_valid(policy,"mission")
        if not valid:raise StoreError(reason)
        return self.store.create("goal",dict(text=text,interval=minutes*60,term=term,
            due=int(time.time()),revision=policy["revision"],enabled=True,job="",status="Agendada",alert=""))

    def tick(self):
        with self.engine.lock:
            if self.engine.closing or not account_allowed(self.engine):return
            for g in self.store.all("goal"):
                if not g["enabled"]:continue
                def save(**data):
                    self.store.modify("goal",g["id"],lambda row:row.update(data))
                if g["job"]:
                    try:j=self.store.get(KIND,g["job"])
                    except StoreError:
                        save(enabled=False,status="Histórico indisponível. Revise a fila.")
                        continue
                    if j["status"] not in JOB_TERMINAL:continue
                    matched=g["term"].casefold() in j["result"].casefold()
                    alert=(j["error"] or j["result"])[:2000] if matched or j["status"]!="success" else ""
                    save(job="",status=j["status"],alert=alert,enabled=j["status"]=="success")
                    log(self.store,g["id"],"goal",j["status"],match=matched)
                    continue
                if g["due"]>time.time():continue
                policy=self.engine.autonomy._policy()
                if policy.get("revision")!=g["revision"] or not policy.get("enabled"):
                    save(enabled=False,status="Autorização alterada. Cadastre novamente.")
                    continue
                if policy.get("paused"):continue
                try:
                    job=self.engine.autonomy.enqueue(dict(objective=g["text"],request_id=f'goal_{g["id"]}_{g["due"]}'))
                except ValueError as error:
                    save(status=str(error),enabled=False)
                    continue
                save(job=job["id"],due=int(time.time())+g["interval"],status="Na fila",alert="")

    def loop(self):
        while not self.stop.wait(5):
            try:
                if not account_allowed(self.engine):continue
                from ..channels.approvals import consume
                consume(self.engine)
                self.tick()
            except Exception:
                log(self.store,"goals","tick","ERROR")
