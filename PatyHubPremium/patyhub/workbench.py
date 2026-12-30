"""Authenticated local workbench. The remote dashboard never receives these records."""
import base64
import importlib.util
import os
from .storage import memory_dashboard,shared_spaces,studio
from .storage.audit_trail import log,timeline
from .sandbox_runtime.browser_stream import gate
from .store import StoreError,uid

def capability_status(engine):
    """Local indicators, not a claim that optional services are deployed."""
    def available(module):
        try:return importlib.util.find_spec(module) is not None
        except (ValueError, ImportError):return False
    deps={name:available(module) for name,module in {
        "PDF":"reportlab","Excel":"openpyxl","PowerPoint":"pptx","Imagem":"PIL",
        "Vídeo":"imageio_ffmpeg","WebRTC":"aiortc","Navegador":"playwright"}.items()}
    goals=getattr(engine,"goals",None)
    thread=getattr(goals,"thread",None)
    return {"runtime":"Windows local" if os.name=="nt" else "Ambiente local de teste",
            "goals_worker_running":bool(thread and thread.is_alive()),
            "dependencies":deps,
            "external_services":{"espacos_compartilhados_configurado":bool(os.getenv("PATY_SPACES_URL")),
                                 "sentinel_socket_configurado":bool(os.getenv("PATY_SENTINEL_SOCKET"))},
            "full_vm_verified":False,"whole_desktop_stream_verified":False,"real_payments_enabled":False}


def summary(engine):
    from .storage_inspector import projects
    s=engine.store
    files=[{k:r[k] for k in ("id","title","fmt","version","created_at")} for r in s.all("artifact")]
    missions=s.all("mission")
    pending=sum(a.get("status")=="pendente" for m in missions for a in m.get("actions",[]))
    approvals=s.all("approval")
    drafts=[dict(mid=m["id"],id=a["id"],text=a["caminho"],title=m["title"],created_at=a["created_at"],
                 state=next((item["state"] for item in reversed(approvals) if item["aid"]==a["id"]),""))
            for m in missions for a in m["actions"] if a["tipo"]=="criar" and a["status"]=="pendente"]
    return dict(watches=s.all("watch"),drafts=drafts,facts=s.all("fact"),goals=s.all("goal"),spaces=s.all("space"),files=files,
                storage_projects=projects(s),audit=timeline(s),blind=gate.blind,pending=pending,inbox=s.all("inbox")[-60:],capabilities=capability_status(engine))

def handle(engine,d):
    op=d["op"]
    s=engine.store
    key=d.get("id")
    def field(name="text",limit=500):
        t=d.get(name)
        if not isinstance(t,str) or not 1<=len(t.strip())<=limit:
            raise StoreError(f"Preencha o campo com até {limit} caracteres.")
        return t.strip()
    if op=="inspect_storage":
        from .storage_inspector import inspect_project
        return {"storage":inspect_project(s,key,duplicates=d.get("duplicates",True))}
    if op=="watch":
        engine.watchers.register(field(limit=2048),d["minutes"])
        return {}
    if op=="invite":
        import os,re
        from .channels.spaces import issue
        base=os.getenv("PATY_SPACES_URL","").rstrip("/")
        if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]+)?",base):
            raise StoreError("Configure o serviço de espaços com PATY_SPACES_URL antes de convidar.")
        return {"url":base+"/#"+issue(s,key,d["role"])}
    if op=="revoke":
        s.modify("space",key,lambda row:row.update(members={"local":"owner"}))
        return {}
    if op=="search":
        from .storage.vectors import search
        return {"matches":search(s,field())}
    if op=="research":
        from .core_harness.research import investigate
        from .sentinel_security.sentinel_daemon import check
        if not check(s,"local","pesquisa") or gate.blind:raise StoreError("Pesquisa pausada.")
        result=investigate(d["urls"][:24000],d["table"][:100000],field())
        s.create("inbox",dict(channel="research",text=result))
        return {}
    if op=="parser":
        from .core_harness import tool_builder
        from .operator_tools import custom_tools
        name=field("name",40)
        col=int(d["column"])-1
        root=s.directory/"workspace"
        root.mkdir(exist_ok=True)
        if not any(t["name"]==name for t in custom_tools(root)):
            sample=";".join(str(i) for i in range(100))
            tool_builder.build(root,name,col,sample,[str(col)])
        values=tool_builder.run(root,name,field(limit=100000))
        s.create("inbox",dict(channel="parser",text=name+"\n"+"\n".join(values)[:11000]))
        log(s,"local","parser","OK")
        return {}
    if op=="whatsapp":
        from .channels.approvals import ask
        ask(engine,d["mid"],key)
        return {}
    if op=="privacy":
        gate.set(d["blind"] is True)
        remote=getattr(engine,"remote_dashboard",None)
        if remote:remote.clear_operator_preview()
        log(s,"local","privacy","PAUSE" if gate.blind else "RESUME")
        return {"blind":gate.blind}
    if op=="export":
        return {"audit":timeline(s,-1)}
    if op=="download":
        rec=s.get("artifact",key)
        path=s.directory/"studio"/(rec["id"]+"."+rec["fmt"])
        return dict(content=base64.b64encode(path.read_bytes()).decode(),body=rec["body"])
    if op=="studio":
        title=field("title",100)
        body=field(limit=100000)
        fmt=d["fmt"]
        try:raw=studio.render(title,body,fmt)
        except ImportError:raise StoreError("Instale os pacotes do Estúdio conforme o guia.") from None
        folder=s.directory/"studio"
        folder.mkdir(exist_ok=True,mode=0o700)
        fid=uid()
        with s.lock:
            version=1+sum(r["title"]==title and r["fmt"]==fmt for r in s.all("artifact"))
            with open(folder/(fid+"."+fmt),"xb") as out:out.write(raw)
            s.create("artifact",dict(id=fid,title=title,fmt=fmt,body=body,version=version))
    else:
        with engine.lock:
            if op=="fact":
                memory_dashboard.save(s,d,field())
            elif op=="goal":
                engine.goals.create(field(limit=4000),d["minutes"],str(d.get("term",""))[:100])
            elif op=="delete" and d["kind"] in ("fact","goal","space","inbox","watch"):
                s.delete(d["kind"],key)
            elif op=="space":
                s.create("space",dict(text=field(limit=100),members={"local":"owner"},items=[]))
            elif op in ("note","toggle","member"):
                text=field(limit=4000) if op!="toggle" else ""
                s.modify("space",key,lambda r:shared_spaces.change(r,"local",op,d,text))
            elif op=="enqueue":
                engine.autonomy.enqueue(dict(objective=field(limit=12000),request_id=d["request_id"]))
            else:raise StoreError("Operação indisponível.")
    log(s,"local",op,"OK")
    return {}
