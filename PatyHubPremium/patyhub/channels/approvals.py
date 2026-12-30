"""One-time, content-bound approvals for short local file creations."""
import json
import os
import re
import sqlite3
import time
from urllib.request import Request,build_opener,ProxyHandler
from .whatsapp_telegram import card
from ..providers import _NoRedirect
from ..store import StoreError
from ..access_gate import account_allowed
from ..storage.audit_trail import log
from ..sentinel_security.injection_guard import AUTH,LINK

def ask(engine,mid,aid):
    with engine.lock:
        p=engine.preview(mid,aid)
        m,a=engine._get_action(mid,aid)
        if a["tipo"]!="criar":raise StoreError("Apenas criação de arquivo novo.")
        summary=f'Criar arquivo em {m["workspace"]}\nCaminho: {a["caminho"]}\nConteúdo integral:\n{a["conteudo"]}'
        if len(summary)>900 or AUTH.search(summary) or LINK.search(summary):
            raise StoreError("Revise este conteúdo diretamente na Central.")
        return engine.store.create("approval",dict(mid=mid,aid=aid,summary=summary,
            digest=p["hash"],state="queued",expires=time.time()+600))

def send_pending(db):
    owner=os.environ["PATY_WHATSAPP_OWNER"]
    phone=os.environ["PATY_WHATSAPP_PHONE"]
    token=os.environ["PATY_WHATSAPP_TOKEN"]
    if not re.fullmatch(r"\d+",phone):raise ValueError()
    with sqlite3.connect(db) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT doc FROM records WHERE kind='approval' AND json_extract(doc,'$.state')='queued' AND json_extract(doc,'$.expires')>?",(time.time(),)).fetchone()
        if not row:return
        doc=json.loads(row[0])
        doc["state"]="ASK_USER"
        c.execute("UPDATE records SET doc=? WHERE kind='approval' AND id=?",(json.dumps(doc),doc["id"]))
    req=Request(f"https://graph.facebook.com/v23.0/{phone}/messages",
        data=json.dumps(card(owner,doc["id"],doc["summary"])).encode(),
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    with build_opener(ProxyHandler({}),_NoRedirect()).open(req,timeout=12) as response:
        if not json.load(response).get("messages"):raise ValueError()

def consume(engine):
    if not account_allowed(engine):return
    for doc in engine.store.all("approval"):
        if not account_allowed(engine):return
        state=doc["state"]
        if state not in ("approved","denied"):continue
        def claim(row):
            if row["state"]!=state:raise StoreError("Já processado.")
            row["state"]="claimed"
        engine.store.modify("approval",doc["id"],claim)
        try:
            if doc["expires"]<=time.time():raise StoreError("Expirado.")
            if state=="approved":
                engine.execute(doc["mid"],doc["aid"],True,doc["digest"])
            else:engine.reject(doc["mid"],doc["aid"])
            final="applied" if state=="approved" else "denied_final"
        except Exception:final="review"
        engine.store.modify("approval",doc["id"],lambda row:row.update(state=final))
        log(engine.store,doc["mid"],"WhatsApp",final)
