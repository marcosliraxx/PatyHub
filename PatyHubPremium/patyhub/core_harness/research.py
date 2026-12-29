"""Explicit research jobs only. The operator cannot choose additional domains."""
import csv
import io
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from ..operator_tools import _url,_Browser,validate_scope,OperatorSession
from ..sandbox_runtime.browser_stream import gate
from ..sentinel_security.injection_guard import envelope
from ..store import StoreError

_pool=threading.BoundedSemaphore(3)

def read(url):
    with _pool:
        session=OperatorSession(validate_scope(dict(mode="browser",start_url=_url(url),allow_search=False)))
        backend=_Browser(session)
        try:
            if gate.blind:raise StoreError("Controle manual ativo.")
            backend.open()
            data=backend.observe()
            return envelope(url,data["title"]+"\n"+data["text"][:3500])
        except Exception:
            return "Leitura indisponível ou bloqueada."
        finally:backend.close()

def data_report(raw):
    rows=list(csv.reader(io.StringIO(raw),delimiter=";"))
    if not rows:return ""
    out=[f"{len(rows)-1} linhas de dados"]
    for i,name in enumerate(rows[0][:40]):
        nums=[float(r[i].replace(",",".")) for r in rows[1:] if len(r)>i and re.fullmatch(r"-?\d{1,14}([.,]\d{1,6})?",r[i])]
        if nums:out.append(f"{name[:80]} · soma {sum(nums):.2f} · média {sum(nums)/len(nums):.2f} · {len(nums)} valores")
    return "\n".join(out)

def investigate(urls,table,question):
    links=list(dict.fromkeys(_url(u.strip()) for u in urls.splitlines() if u.strip()))
    if len(links)>20:raise StoreError("Até 20 fontes por pesquisa.")
    if not links and not table:raise StoreError("Informe uma URL ou tabela.")
    with ThreadPoolExecutor(max_workers=4) as pool:
        stats=pool.submit(data_report,table)
        docs=list(pool.map(read,links))
    terms=set(re.findall(r"\w{4,}",question.casefold()))
    lines=[question,stats.result()]
    for i,(url,doc) in enumerate(zip(links,docs),1):
        sentences=re.split(r"(?<=[.!?])\s+|\n",doc)
        ranked=sorted(sentences,key=lambda s:len(set(s.casefold().split())&terms),reverse=True)
        lines.append(f"[{i}] {url}\n"+" ".join(ranked[:3])[:850])
    return "\n\n".join(lines)[:11500]
