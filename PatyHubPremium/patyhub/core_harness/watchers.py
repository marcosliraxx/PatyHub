"""Local change notifications. No unattended provider call or automatic reply."""
import hashlib
import threading
import time
from datetime import datetime
from .research import read
from ..access_gate import account_allowed
from ..operator_tools import _url
from ..sandbox_runtime.browser_stream import gate
from ..sentinel_security.sentinel_daemon import check
from ..store import StoreError
from ..storage.audit_trail import log

class Watchers:
    def __init__(self,engine):
        self.engine=engine
        self.store=engine.store
        self.thread=threading.Thread(target=self.loop,name="Watchers",daemon=True)

    def register(self,url,minutes):
        if type(minutes)!=int or not 15<=minutes<=525600:raise StoreError("Use pelo menos 15 minutos.")
        url=_url(url)
        if "?" in url or "#" in url:raise StoreError("Use uma página pública sem parâmetros.")
        return self.store.create("watch",dict(text=url,interval=minutes*60,due=0,digest="",status="Aguardando primeira leitura"))

    def tick(self):
        if self.engine.closing or gate.blind or not account_allowed(self.engine):return
        for w in self.store.all("watch"):
            if self.engine.closing or gate.blind or not account_allowed(self.engine):return
            if w["due"]>time.time():continue
            if not check(self.store,w["id"],"pesquisa",w["text"]):continue
            self.store.modify("watch",w["id"],lambda r:r.update(due=time.time()+w["interval"]))
            if not account_allowed(self.engine):return
            text=read(w["text"])
            if not text.startswith("<untrusted_data"):
                self.store.modify("watch",w["id"],lambda r:r.update(status="Leitura indisponível"))
                continue
            digest=hashlib.sha256(text.encode()).hexdigest()
            changed=bool(w["digest"] and w["digest"]!=digest)
            self.store.modify("watch",w["id"],lambda r:r.update(status="Alteração detectada" if changed else "Em observação",digest=digest))
            if changed:self.store.create("inbox",dict(channel="watch",text="Alteração em "+w["text"]+"\n"+text[:7000]))

    def brief(self,when):
        if when.hour<7 or not account_allowed(self.engine):return
        key=when.strftime("%Y%m%d")+("-manha" if when.hour<18 else "-noite")
        try:self.store.get("brief",key);return
        except StoreError:pass
        goals=self.store.all("goal")
        jobs=self.store.all("autonomy_job")
        watched=self.store.all("watch")
        if not (goals or jobs or watched):return
        done=sum(j["status"]=="success" and datetime.fromisoformat(j["updated_at"]).astimezone().date()==when.date() for j in jobs)
        pending=sum(a["status"]=="pendente" for m in self.store.all("mission") for a in m["actions"])
        text=f'Resumo de {when:%d/%m} · {done} tarefas concluídas hoje, {pending} ações aguardando revisão e {len(watched)} páginas monitoradas.'
        for g in goals:
            if g["alert"]:text+="\n"+g["text"][:100]+" — "+g["alert"][:200]
        self.store.create("brief",dict(id=key))
        self.store.create("inbox",dict(channel="brief",text=text[:11000]))

    def loop(self):
        while not self.engine.goals.stop.wait(15):
            try:
                if not account_allowed(self.engine):continue
                self.brief(datetime.now())
                self.tick()
            except Exception:
                log(self.store,"watch","tick","ERROR")
