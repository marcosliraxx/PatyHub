from ..store import StoreError,uid

def access(space,actor,write=False):
    role=space["members"].get(actor)
    if role not in ({"owner","editor"} if write else {"owner","editor","viewer"}):
        raise StoreError("Sem acesso a este espaço.")

def change(space,actor,op,data,text):
    access(space,actor,True)
    if op=="member":
        if space["members"][actor]!="owner" or text=="local":
            raise StoreError("Apenas o proprietário administra colaboradores.")
        if data.get("role") in ("editor","viewer"):
            space["members"][text]=data["role"]
        else:space["members"].pop(text,None)
    elif op=="toggle":
        for item in space["items"]:
            if item["id"]==data["item"]:
                item["done"]=not item["done"]
                return
        raise StoreError("Tarefa ausente.")
    elif op=="note":
        space["items"].append(dict(id=uid(),author=actor,text=text,done=False,task=data.get("task") is True))
    else:raise StoreError("Ação inválida.")
