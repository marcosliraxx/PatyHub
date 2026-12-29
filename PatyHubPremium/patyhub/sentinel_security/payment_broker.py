"""Local authorization simulator. No PAN or live issuer is created."""
import secrets
import sqlite3
import time

class TestIssuer:
    def __init__(self,path):
        self.path=path
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY,merchant TEXT,cents INTEGER,expires INTEGER,state TEXT)")

    def request(self,merchant,cents):
        if not merchant or type(cents)!=int or cents<=0:raise ValueError()
        ref=secrets.token_hex(24)
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO cards VALUES(?,?,?,?,?)",(ref,merchant,cents,int(time.time())+600,"ASK_USER"))
        return dict(id=ref,merchant=merchant,cents=cents,currency="BRL")

    def decide(self,quote,approve):
        with sqlite3.connect(self.path) as c:
            changed=c.execute("UPDATE cards SET state=?,expires=? WHERE id=? AND merchant=? AND cents=? AND state='ASK_USER' AND expires>?",
                  ("issued" if approve is True else "denied",int(time.time())+600,quote["id"],quote["merchant"],quote["cents"],time.time()))
            if not changed.rowcount:raise PermissionError()

    def authorize(self,ref,merchant,cents):
        with sqlite3.connect(self.path) as c:
            return bool(c.execute("UPDATE cards SET state='spent' WHERE id=? AND merchant=? AND cents=? AND expires>? AND state='issued'",
                            (ref,merchant,cents,time.time())).rowcount)
