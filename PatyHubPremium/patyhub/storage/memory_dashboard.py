from ..store import StoreError

def active(store):
    facts=sorted(store.all("fact"),key=lambda f:not f["pinned"])
    return [f["text"] for f in facts if f["enabled"]]

def save(store,data,text):
    fields=dict(text=text,enabled=data.get("enabled") is True,pinned=data.get("pinned") is True,
                source="Usuário",confidence=1.0)
    if data.get("id"):
        return store.modify("fact",data["id"],lambda r:r.update(fields))
    if len(store.all("fact"))>=30:raise StoreError("Limite de 30 memórias.")
    return store.create("fact",fields)
