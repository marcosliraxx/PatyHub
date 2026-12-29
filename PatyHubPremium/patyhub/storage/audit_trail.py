import json
from ..store import now

def install(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY,stamp TEXT,actor TEXT,tool TEXT,decision TEXT,details TEXT);
    CREATE TRIGGER IF NOT EXISTS audit_no_edit BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'append-only'); END;
    CREATE TRIGGER IF NOT EXISTS audit_no_drop BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'append-only'); END;
    """)

def log(store,actor,tool,decision,**meta):
    with store.lock,store._conn() as c:
        c.execute("INSERT INTO audit(stamp,actor,tool,decision,details) VALUES(?,?,?,?,?)",
                  (now(),actor,tool,decision,json.dumps(meta,ensure_ascii=False)))

def timeline(store,limit=80):
    with store._conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM audit ORDER BY seq DESC LIMIT ?",(limit,))]
