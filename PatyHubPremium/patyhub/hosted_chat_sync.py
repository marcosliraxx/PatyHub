"""Incremental account-scoped mirror of text conversations; no files or secrets.

The selected computer remains authoritative. A page is acknowledged only after
the authenticated relay poll succeeds. History is never uploaded unless opted in
for this specific account/device generation.
"""
from __future__ import annotations
import json
import re

UID=re.compile(r"[a-f0-9]{32}\Z")
CATALOG_LIMIT=200
DELETED_LIMIT=200
PAGE_LIMIT=60
PAGE_BYTES=450_000

def _bound(value,limit=120):
    return str(value or "")[:limit]

def _size(value):
    return len(json.dumps(value,ensure_ascii=False,separators=(",",":")).encode("utf-8"))

def _messages(doc):
    return [m for m in doc.get("messages",[]) if isinstance(m,dict) and
            UID.fullmatch(str(m.get("id",""))) and m.get("role") in ("user","assistant")]

def _wire(m):
    # The store's text bounds are authoritative (64K characters each).
    # Exclude plan, mission, attachments, tool metadata, profiles, keys.
    return {"id":m["id"],"role":m["role"],"text":_bound(m.get("text"),64000),
            "time":_bound(m.get("time"),40),"provider":_bound(m.get("provider"),120),
            "model":_bound(m.get("model"),200)}


class ChatMirror:
    def __init__(self):
        self.generation=None
        self.sent={}
        self.seen=set()
        self.catalog_cursor=0
        self.pending=None

    def reset(self,generation=None):
        self.generation=generation
        self.sent={};self.seen=set();self.catalog_cursor=0;self.pending=None

    def build(self,store,generation):
        if generation!=self.generation:self.reset(generation)
        # Chat data only, no operator details, mission results, profile or files.
        docs=[c for c in store.all("chat") if isinstance(c,dict) and UID.fullmatch(str(c.get("id","")))]
        docs.sort(key=lambda x:str(x.get("updated_at") or ""),reverse=True)
        by_id={c["id"]:c for c in docs}
        all_ids=set(by_id)
        gone=sorted(self.seen-all_ids)
        deleted=gone[:DELETED_LIMIT]
        entries=[];msg_map={}
        for c in docs:
            msgs=_messages(c);msg_map[c["id"]]=msgs
            entries.append({"id":c["id"],"title":_bound(c.get("title"),120) or "Nova conversa",
                            "updated_at":_bound(c.get("updated_at"),40),
                            "status":_bound(c.get("status"),30),"total":len(msgs)})
        # Catalog complete is authoritative; on a large library, cycle chunks,
        # always include the selected page's metadata so the server can index it.
        complete=len(entries)<=CATALOG_LIMIT
        start=0 if complete else self.catalog_cursor%len(entries)
        catalog=entries if complete else entries[start:start+CATALOG_LIMIT-1]
        page=None;ack_positions=None
        # First deliver a newly arrived last message of the most recently used
        # conversation; then backfill any older missing messages.
        candidates=[]
        for c in docs:
            cid=c["id"];msgs=msg_map[cid];seen=self.sent.get(cid,set())
            if not msgs:continue
            missing=[i for i in range(len(msgs)) if i not in seen]
            if missing:candidates.append((missing[-1]!=len(msgs)-1,cid,missing))
        candidates.sort(key=lambda entry:entry[0])
        if candidates:
            backfill,cid,missing=candidates[0];msgs=msg_map[cid]
            if not backfill:
                # Contiguous suffix preferentially, oldest-to-newest inside page.
                end=missing[-1]+1;offset=end-1;size=_size(_wire(msgs[offset]))
                seen=self.sent.get(cid,set())
                while offset>0 and offset-1 not in seen and end-offset<PAGE_LIMIT:
                    n=_size(_wire(msgs[offset-1]))
                    if size+n>PAGE_BYTES:break
                    offset-=1;size+=n
            else:
                offset=missing[0];end=offset+1;size=_size(_wire(msgs[offset]));seen=self.sent.get(cid,set())
                while end<len(msgs) and end not in seen and end-offset<PAGE_LIMIT:
                    n=_size(_wire(msgs[end]))
                    if size+n>PAGE_BYTES:break
                    end+=1;size+=n
            page={"chat_id":cid,"offset":offset,"messages":[_wire(m) for m in msgs[offset:end]]}
            ack_positions=(cid,set(range(offset,end)))
            if not any(row["id"]==cid for row in catalog):
                catalog=[*catalog,next(row for row in entries if row["id"]==cid)]
        self.pending=(generation,all_ids|set(gone[DELETED_LIMIT:]),ack_positions,
                      (start+max(1,CATALOG_LIMIT-1)) if not complete else 0)
        result={"catalog":catalog,"catalog_complete":complete,"deleted":deleted}
        if page:result["page"]=page
        return result

    def ack(self,generation):
        if not self.pending or self.pending[0]!=generation:return
        _,all_ids,positions,next_cursor=self.pending;self.pending=None
        self.seen=all_ids
        self.sent={k:v for k,v in self.sent.items() if k in all_ids}
        if positions:
            cid,indices=positions
            self.sent.setdefault(cid,set()).update(indices)
        self.catalog_cursor=next_cursor
