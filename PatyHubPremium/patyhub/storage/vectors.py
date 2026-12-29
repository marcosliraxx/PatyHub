"""Opt-in semantic lookup. Use only the local embedding endpoint, with no redirects."""
import json
import os
from urllib.request import Request,build_opener,ProxyHandler
from ..providers import _NoRedirect
from ..store import StoreError

def embed(model,text):
    payload=json.dumps(dict(model=model,input=text)).encode()
    req=Request("http://127.0.0.1:11434/api/embed",data=payload,headers={"Content-Type":"application/json"})
    with build_opener(ProxyHandler({}),_NoRedirect()).open(req,timeout=10) as r:
        return json.load(r)["embeddings"][0]

def search(store,query):
    facts=store.all("fact")
    model=os.getenv("PATY_EMBED_MODEL")
    if not model:
        return [f["id"] for f in facts if query.casefold() in f["text"].casefold()]
    try:
        if hasattr(store,"nearest"):
            return store.nearest(query,facts,model)
        import sqlite_vec
        with store._conn() as c:
            c.enable_load_extension(True)
            try:sqlite_vec.load(c)
            finally:c.enable_load_extension(False)
            c.execute("CREATE TEMP TABLE vectors(id TEXT, data BLOB)")
            for f in facts:
                c.execute("INSERT INTO vectors VALUES(?,?)",(f["id"],sqlite_vec.serialize_float32(embed(model,f["text"]))))
            vec=sqlite_vec.serialize_float32(embed(model,query))
            return [r["id"] for r in c.execute("SELECT id FROM vectors ORDER BY vec_distance_cosine(data,?) LIMIT 10",(vec,))]
    except Exception:raise StoreError("Verifique o modelo local de embeddings e a extensão vetorial.") from None
