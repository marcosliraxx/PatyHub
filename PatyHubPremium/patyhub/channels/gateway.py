"""Separate loopback webhook listener behind a TLS reverse proxy. No application token."""
import json
import os
import time
import hmac
import hashlib
import sqlite3
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .inbound_email import inbound
from .whatsapp_telegram import parse
from ..store import default_dir,now

def deliver(db,record):
    with sqlite3.connect(db) as c:
        c.execute("BEGIN IMMEDIATE")
        if "ref" in record:
            existing=c.execute("SELECT doc FROM records WHERE kind='approval' AND id=?",(record["ref"],)).fetchone()
            if not existing:raise PermissionError()
            doc=json.loads(existing[0])
            if doc["state"]!="ASK_USER" or doc["expires"]<=time.time():raise PermissionError()
            doc["state"]="approved" if record["approved"] else "denied"
            c.execute("UPDATE records SET doc=?,updated_at=? WHERE kind='approval' AND id=?",(json.dumps(doc),now(),record["ref"]))
        else:
            record.update(created_at=now(),updated_at=now())
            if c.execute("INSERT OR IGNORE INTO records VALUES(?,?,?,?,?)",("delivery",record["id"],"{}",now(),now())).rowcount:
                c.execute("INSERT INTO records VALUES(?,?,?,?,?)",("inbox",record["id"],json.dumps(record),now(),now()))

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        from urllib.parse import urlsplit,parse_qs
        p=urlsplit(self.path)
        q=parse_qs(p.query)
        expected=os.getenv("PATY_VERIFY_TOKEN")
        if p.path!="/whatsapp" or not expected or not hmac.compare_digest(expected,q.get("hub.verify_token",[""])[0]):
            self.send_error(403);return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(q.get("hub.challenge",[""])[0].encode())

    def do_POST(self):
        try:
            self.connection.settimeout(8)
            n=int(self.headers["Content-Length"])
            if not 0<n<=5_000_000:raise ValueError()
            body=self.rfile.read(n)
            channel=self.path.strip("/")
            if channel not in ("email","telegram","whatsapp"):raise PermissionError()
            secret=os.environ["PATY_"+channel.upper()+"_SECRET"]
            if channel=="email":
                if not secret or not hmac.compare_digest(self.headers.get("X-Paty-Signature",""),hmac.new(secret.encode(),body,"sha256").hexdigest()):raise PermissionError()
                record=inbound(body)
            else:record=parse(channel,body,self.headers,secret,os.environ["PATY_"+channel.upper()+"_OWNER"])
            deliver(self.server.db,record)
            self.send_response(200)
        except Exception:self.send_response(403)
        self.end_headers()

if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",8789),Handler) as server:
        server.db=Path(os.environ.get("PATY_DATA",default_dir()))/"patyhub.sqlite3"
        if not server.db.is_file():raise SystemExit("Inicie a Central primeiro.")
        if os.getenv("PATY_WHATSAPP_TOKEN"):
            import threading
            from .approvals import send_pending
            def worker():
                while True:
                    try:send_pending(server.db)
                    except Exception:print("Falha no envio do cartão. Confira o painel antes de tentar novamente.",flush=True)
                    time.sleep(5)
            threading.Thread(target=worker,daemon=True).start()
        server.serve_forever()
