"""SQLite-backed local records and current-user Windows DPAPI credentials."""
from __future__ import annotations
import base64
import copy
import ctypes
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import threading
import uuid

class StoreError(ValueError):
    pass

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def uid():
    return uuid.uuid4().hex

def default_dir():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "PatyHubPremium"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "PatyHubPremium"

class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

def _dpapi(value: bytes, decrypt=False) -> bytes:
    if os.name != "nt":
        raise StoreError("DPAPI é exclusivo do Windows.")
    from ctypes import wintypes
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    pblob = ctypes.POINTER(_BLOB)
    crypt.CryptProtectData.argtypes = [pblob, wintypes.LPCWSTR, pblob, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pblob]
    crypt.CryptProtectData.restype = wintypes.BOOL
    crypt.CryptUnprotectData.argtypes = [pblob, ctypes.c_void_p, pblob, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pblob]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    raw = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
    incoming = _BLOB(len(value), ctypes.cast(raw, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = _BLOB()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN, current Windows user (not machine-global).
        f = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
        arg2 = None if decrypt else "PATY HUB Premium"
        if not f(ctypes.byref(incoming), arg2, None, None, None, 1, ctypes.byref(outgoing)):
            raise StoreError("Não foi possível acessar a chave pelo DPAPI deste usuário Windows.")
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        ctypes.memset(raw, 0, len(value))
        if outgoing.pbData:
            ctypes.memset(outgoing.pbData, 0, outgoing.cbData)
            kernel.LocalFree(outgoing.pbData)

def protect(value):
    return base64.b64encode(_dpapi(value.encode("utf-8"))).decode("ascii")

def unprotect(value):
    return _dpapi(base64.b64decode(value, validate=True), True).decode("utf-8")

DEFAULT_PROVIDERS = [
    ("OpenAI","https://api.openai.com/v1","openai"),
    ("Anthropic","https://api.anthropic.com/v1","anthropic"),
    ("Google Gemini","https://generativelanguage.googleapis.com/v1beta","gemini"),
    ("OpenRouter","https://openrouter.ai/api/v1","openai"),
    ("Ollama local","http://localhost:11434/v1","openai"),
]
DEFAULT_AGENTS = [
    ("Arquitetura","Planejar arquitetura, integrações, contratos, dependências e migrações."),
    ("Interface","Projetar interface, experiência, responsividade e acessibilidade."),
    ("Motor","Criar propostas técnicas completas, regras de negócio, APIs e banco."),
    ("Produto","Avaliar requisitos, alternativas, custos, riscos e proposta de valor."),
    ("Qualidade","Planejar testes, inspeção de regressões, segurança e casos extremos; nunca alegar testes não realizados."),
    ("Revisão","Revisar contratos, riscos, eficiência e prontidão. Registrar dependências e limitações."),
]
DEFAULT_PERMISSIONS = {"auto_read":False,"auto_create":False,"auto_browser":False,"browser_domains":[]}

class InstanceLock:
    """One running Central per data directory; OS releases lock on process exit."""
    def __init__(self,directory):
        self.directory=Path(directory)
        self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.handle=open(self.directory/"instance.lock","a+b")
        try:
            if os.name=="nt":
                import msvcrt
                self.handle.seek(0,2)
                if self.handle.tell()==0:
                    self.handle.write(b"1");self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            raise StoreError("Já existe uma Central aberta nesta pasta de dados.") from None
    def close(self):
        if self.handle.closed:return
        try:
            if os.name=="nt":
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_UN)
        finally:
            self.handle.close()

class Store:
    def __init__(self, directory=None):
        self.directory = Path(directory or default_dir()).expanduser()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.directory / "patyhub.sqlite3"
        self.lock = threading.RLock()
        self.volatile = {}
        with self._conn() as c:
            if isinstance(c,sqlite3.Connection):c.execute("PRAGMA journal_mode=WAL")
            c.execute("""CREATE TABLE IF NOT EXISTS records(
                kind TEXT NOT NULL,id TEXT NOT NULL,doc TEXT NOT NULL,
                created_at TEXT NOT NULL,updated_at TEXT NOT NULL,
                PRIMARY KEY(kind,id))""")
            c.execute("CREATE INDEX IF NOT EXISTS records_by_kind ON records(kind,updated_at DESC)")
            c.execute("CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            from .storage.audit_trail import install
            if isinstance(c,sqlite3.Connection):install(c)
            seeded=c.execute("SELECT value FROM metadata WHERE key='seeded'").fetchone()
            if not seeded:
                for name,url,adapter in DEFAULT_PROVIDERS:
                    self._insert(c,"provider", {"id":uid(),"name":name,"url":url,"model":"","adapter":adapter,"timeout":60,"max_tokens":4096,"secret_enc":""})
                for name,role in DEFAULT_AGENTS:
                    self._insert(c,"agent", {"id":uid(),"name":name,"role":role,"provider_id":None,"enabled":True})
                c.execute("INSERT INTO metadata VALUES('seeded','1')")
        try:
            if os.name!="nt" and not hasattr(self,"pool"):
                self.path.chmod(0o600)
        except OSError:
            pass
        for mission in self.all("mission"):
            if mission.get("status") in {"planejando","executando","sintetizando","pausada","cancelando","aplicando"}:
                self.modify("mission",mission["id"],lambda m: self._interrupt(m))
            elif any(a.get("status")=="executando" for a in mission.get("actions",[])):
                self.modify("mission",mission["id"],lambda m: self._interrupt_actions(m))
    def _interrupt(self,m):
        m["status"]="interrompida"
        for run in m.get("runs",[]):
            if run.get("status") in {"aguardando","executando","pausada"}:
                run["status"]="interrompido"
        self._interrupt_actions(m)
        m["events"].append({"time":now(),"kind":"system","text":"Execução interrompida pelo encerramento anterior. Nova chamada exige autorização."})
    def _interrupt_actions(self,m):
        for a in m.get("actions",[]):
            if a.get("status")=="executando":
                a["status"]="incerta"
                a["resultado"]="Execução interrompida; confira o destino antes de repetir."
    def _conn(self):
        c=sqlite3.connect(self.path,timeout=15,isolation_level="DEFERRED")
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA busy_timeout=15000")
        return c
    def _insert(self,c,kind,doc):
        d=copy.deepcopy(doc)
        d.setdefault("id",uid())
        d.setdefault("created_at",now())
        d["updated_at"]=now()
        c.execute("INSERT INTO records(kind,id,doc,created_at,updated_at) VALUES(?,?,?,?,?)",
                  (kind,d["id"],json.dumps(d,ensure_ascii=False),d["created_at"],d["updated_at"]))
        return d
    def create(self,kind,doc):
        with self.lock,self._conn() as c:
            return self._insert(c,kind,doc)
    def get(self,kind,id):
        with self.lock,self._conn() as c:
            row=c.execute("SELECT doc FROM records WHERE kind=? AND id=?",(kind,str(id))).fetchone()
            if not row:
                raise StoreError("Registro não encontrado.")
            return json.loads(row["doc"])
    def all(self,kind):
        with self.lock,self._conn() as c:
            rows=c.execute("SELECT doc FROM records WHERE kind=? ORDER BY created_at,id",(kind,)).fetchall()
            return [json.loads(r["doc"]) for r in rows]
    def modify(self,kind,id,fn):
        with self.lock,self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT doc FROM records WHERE kind=? AND id=?",(kind,str(id))).fetchone()
            if not row:
                raise StoreError("Registro não encontrado.")
            d=json.loads(row["doc"])
            fn(d)
            d["updated_at"]=now()
            c.execute("UPDATE records SET doc=?,updated_at=? WHERE kind=? AND id=?",
                      (json.dumps(d,ensure_ascii=False),d["updated_at"],kind,str(id)))
            return d
    def delete(self,kind,id):
        with self.lock,self._conn() as c:
            r=c.execute("DELETE FROM records WHERE kind=? AND id=?",(kind,str(id)))
            if not r.rowcount:
                raise StoreError("Registro não encontrado.")
            self.volatile.pop(str(id),None)
    def secret(self,p):
        with self.lock:
            if p["id"] in self.volatile:
                return self.volatile[p["id"]]
            if os.getenv("PATY_EGRESS_SOCKET") and p.get("surrogate"):
                return p["surrogate"]
            if p.get("secret_enc"):
                return unprotect(p["secret_enc"])
            return ""
    def set_secret(self,id,value):
        with self.lock:
            if os.getenv("PATY_EGRESS_SOCKET"):
                import re
                if value and not re.fullmatch(r"surrogate_[0-9a-f]{48}",value):
                    raise StoreError("Use apenas uma referência do cofre.")
                self.modify("provider",id,lambda p:p.update(surrogate=value,secret_enc="",consent_revision=uid()))
                return
            if value and os.name!="nt":
                self.volatile[str(id)]=value
                self.modify("provider",id,lambda p:p.update(secret_enc="",consent_revision=uid()))
            else:
                encrypted=protect(value) if value else ""
                self.volatile.pop(str(id),None)
                self.modify("provider",id,lambda p:p.update(secret_enc=encrypted,consent_revision=uid()))
    def public_provider(self,p):
        d={k:v for k,v in p.items() if k not in ("secret_enc","surrogate")}
        d.setdefault("model_mode","manual" if d.get("model") else "auto")
        d.setdefault("model_policy","free_first")
        d.setdefault("model_cost","unknown")
        d["connection_status"]="pending" if d.get("generation_pending") is True else ("tested" if d.get("connection_tested_at") and d.get("connection_tested_model")==d.get("model") else "configured")
        d["has_secret"]=bool(p.get("secret_enc") or p.get("surrogate") or self.volatile.get(p["id"]))
        return d
    def mission_new(self,title,workspace,provider_id,fallback_provider_ids=None):
        return self.create("mission",{"title":title,"workspace":workspace,"provider_id":provider_id,
            "fallback_provider_ids":list(fallback_provider_ids or []),"status":"rascunho","objective":"","permissions":copy.deepcopy(DEFAULT_PERMISSIONS),
            "events":[],"runs":[],"actions":[],"changed":[],"context":[]})
    def event(self,id,kind,text):
        from .storage.audit_trail import log
        log(self,id,kind,"EVENT")
        text=str(text)[:120000]
        return self.modify("mission",id,lambda m:m["events"].append({"time":now(),"kind":kind,"text":text}))
