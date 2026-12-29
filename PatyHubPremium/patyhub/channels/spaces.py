"""Isolated collaboration endpoint. Each invitation is scoped to one SQLite space."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import secrets
from ..storage.shared_spaces import access,change
from ..store import default_dir,now

def issue(store,key,role):
    if role not in ("viewer","editor") or hasattr(store,"pool"):raise ValueError()
    secret=secrets.token_urlsafe(32)
    actor=hashlib.sha256(secret.encode()).hexdigest()
    store.modify("space",key,lambda space:space["members"].update({actor:role}))
    return f"{key}.{secret}"

def request(db,token,op,text="",task=False,item=""):
    key,secret=token.split(".",1)
    actor=hashlib.sha256(secret.encode()).hexdigest()
    with sqlite3.connect(db,timeout=5) as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT doc FROM records WHERE kind='space' AND id=?",(key,)).fetchone()
        if not row:raise PermissionError()
        space=json.loads(row[0])
        access(space,actor)
        if op!="view":
            if op not in ("note","toggle") or not isinstance(text,str) or len(text)>4000:raise PermissionError()
            change(space,actor,op,dict(task=task is True,item=item),text)
            space["updated_at"]=now()
            c.execute("UPDATE records SET doc=?,updated_at=? WHERE kind='space' AND id=?",(json.dumps(space),now(),key))
        return {"title":space["text"],"role":space["members"][actor],
                "items":[{k:x[k] for k in ("id","task","text","done")} for x in space["items"]]}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,mime):
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        files={"/":("space.html","text/html; charset=utf-8"),"/space.js":("space.js","text/javascript"),"/hub.css":("hub.css","text/css")}
        if self.path not in files:return self.send_error(404)
        name,mime=files[self.path]
        self.reply((Path(__file__).resolve().parents[2]/"web"/name).read_bytes(),mime)
    def do_POST(self):
        try:
            self.connection.settimeout(6)
            n=int(self.headers["Content-Length"])
            if self.path!="/space" or not 0<n<32000:raise PermissionError()
            auth=self.headers["Authorization"]
            if not auth.startswith("Bearer "):raise PermissionError()
            payload=json.loads(self.rfile.read(n))
            data=request(self.server.db,auth[7:],**payload)
        except Exception:return self.send_error(403)
        self.reply(json.dumps(data).encode(),"application/json")

if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",8791),Handler) as service:
        service.db=Path(os.environ.get("PATY_DATA",default_dir()))/"patyhub.sqlite3"
        if not service.db.is_file():raise SystemExit("Inicie a Central primeiro.")
        service.serve_forever()
