"""Ed25519 signed messages. Transport must provide TLS. Contacts pinned by owner."""
import base64
import json
import secrets
import sqlite3
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

def encode(d):
    return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

class Peer:
    def __init__(self,identity,key,db):
        if not identity.startswith('paty://'):raise ValueError()
        self.identity,self.key,self.db=identity,key,db
        with sqlite3.connect(db) as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS peers(name TEXT PRIMARY KEY,pub BLOB,free INTEGER);
            CREATE TABLE IF NOT EXISTS seen(id TEXT PRIMARY KEY,received INTEGER);
            """)

    def pair(self,name,public,allow_free=False):
        Ed25519PublicKey.from_public_bytes(public)
        with sqlite3.connect(self.db) as c:
            c.execute("INSERT OR REPLACE INTO peers VALUES(?,?,?)",(name,public,int(allow_free)))

    def sign(self,to,kind,slots,ref=""):
        d=dict(sender=self.identity,to=to,kind=kind,slots=slots,ref=ref,
               ts=int(time.time()),nonce=secrets.token_hex(16))
        return dict(message=d,signature=base64.b64encode(self.key.sign(encode(d))).decode())

    def verify(self,packet):
        d=packet["message"]
        if d["to"]!=self.identity or abs(time.time()-d["ts"])>180:raise PermissionError()
        if not isinstance(d["slots"],list) or len(d["slots"])>100 or not all(type(x) is int for x in d["slots"]):
            raise ValueError()
        with sqlite3.connect(self.db) as c:
            row=c.execute("SELECT pub,free FROM peers WHERE name=?",(d["sender"],)).fetchone()
            if not row or not row[1]:raise PermissionError()
            Ed25519PublicKey.from_public_bytes(row[0]).verify(base64.b64decode(packet["signature"],validate=True),encode(d))
            c.execute("DELETE FROM seen WHERE received<?",(time.time()-400,))
            if not c.execute("INSERT OR IGNORE INTO seen VALUES(?,?)",(d["nonce"],int(time.time()))).rowcount:
                raise PermissionError()
        return d

    def propose(self,packet,free_hours):
        d=self.verify(packet)
        if d["kind"]!="availability":raise ValueError()
        common=sorted(set(d["slots"]).intersection(free_hours))
        return self.sign(d["sender"],"proposal",common[:1],d["nonce"])

    def approve(self,proposal,approved):
        if approved is not True:raise PermissionError()
        d=self.verify(proposal)
        if d["kind"]!="proposal" or len(d["slots"])!=1:raise ValueError()
        return self.sign(d["sender"],"approval",d["slots"],d["nonce"])
