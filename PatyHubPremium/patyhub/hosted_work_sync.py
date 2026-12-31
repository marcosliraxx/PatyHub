"""Explicitly opted-in work metadata mirror. No local paths, objectives, contents,
provider configuration, arbitrary API access or screen data crosses this boundary."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from .remote_dashboard import _clean, _task_receipt
from .autonomy import KIND, TEMPLATE_KIND, WORKFLOW_KIND, JOB_TERMINAL

LIMIT_BYTES=240_000
RECENT=100
ID=re.compile(r"[a-f0-9]{32}\Z")
ABS_PATH=re.compile(r"(?i)(?:[a-z]:[\\/]|\\\\|file://|(?<!\w)/(?:[a-z0-9_. -]+/)+)[^\s,;]*")
ACTIVE_MISSIONS={"planejando","executando","sintetizando","aplicando","pausada","cancelando"}

def _id(value):
    return value if isinstance(value,str) and ID.fullmatch(value) else ""
def _name(value,limit=120):
    if not isinstance(value,str):return ""
    if ABS_PATH.search(value) or re.search(r"(?i)https?://",value):return "[título com referência privada]"
    title=value
    title=_clean(title.replace("\r"," ").replace("\n"," "),limit)
    return "".join(c for c in title if ord(c)>=32 and ord(c)!=127).encode("utf-8")[:limit*2].decode("utf-8","ignore")
def _status(value):
    return value if isinstance(value,str) and re.fullmatch(r"[a-z_]{1,32}",value) else "desconhecido"
def _time(value):return value[:40] if isinstance(value,str) and re.fullmatch(r"[0-9T:+.Z -]{1,40}",value) else ""
def _stamp(value):return max(0,min(int(value),4102444800)) if type(value) in (int,float) and 0<=value<=4102444800 else 0
def _recent(rows):
    return sorted(rows,key=lambda r:(r.get("status") in ACTIVE_MISSIONS or r.get("status") in {"queued","running","paused","dispatching","cancelling"},r.get("updated_at",r.get("created_at","")),r.get("id","")),reverse=True)[:RECENT]

def allowed_controls(source,row,enabled=True):
    if not enabled:return []
    state=row.get("status");kind=row.get("kind");hold=row.get("hold") is True
    if source=="queue":
        out=[]
        if state in {"queued","running","paused","dispatching"}:out.append("cancel")
        if state=="queued" and not hold or state=="running" and kind=="mission":out.append("pause")
        if state=="queued" and hold or state=="paused" and kind=="mission":out.append("resume")
        return out
    if source=="mission":
        if state=="rascunho" and row.get("start_allowed") is True:return ["start"]
        if state in ACTIVE_MISSIONS-{"cancelando"}:return ["cancel","resume" if state=="pausada" else "pause"]
    if source=="operator" and state=="running":return ["cancel"]
    if source=="template" and row.get("launch_allowed") is True:return ["launch"]
    if source=="workflow" and state not in JOB_TERMINAL:return ["cancel"]
    return []

def _receipt(store,row,source):
    r=_task_receipt(store,row,source)
    if r:
        r["artifacts_total"]=len(r.get("artifacts",[]))
        r["artifacts"]=r.get("artifacts",[])[:3]
    return r

def build(engine,controls):
    """Consistent local snapshot. Full counts, bounded recent records."""
    store=engine.store;auto=engine.autonomy
    with engine.lock:
        missions=store.all("mission");operators=store.all("operator");agents=store.all("agent")
        jobs=store.all(KIND);templates=store.all(TEMPLATE_KIND);runs=store.all(WORKFLOW_KIND)
        lookup={j["id"]:j for j in jobs};by_mission={m["id"]:m for m in missions}
        queues={j.get("mission_id") for j in jobs if j.get("mission_id")}
        queued_operators={j.get("operator_id") for j in jobs if j.get("operator_id")}
        policy=auto._summary(auto._policy())
        result={
            "counts":{"missions":len(missions),"active":sum(m.get("status") in ACTIVE_MISSIONS-{"pausada"} for m in missions),
                      "completed":sum(m.get("status")=="concluida" for m in missions),"failed":sum(m.get("status")=="falhou" for m in missions),
                      "agents":len(agents),"agents_enabled":sum(a.get("enabled") is True for a in agents),
                      "queue_total":len(jobs),"queued":sum(j.get("status")=="queued" for j in jobs),
                      "running":sum(j.get("status") in {"dispatching","running","paused","cancelling"} for j in jobs),
                      "review":sum(j.get("status")=="review" for j in jobs),"templates":len(templates),"workflows":len(runs),"operators":len(operators)},
            "states":{"missions":dict(Counter(_status(m.get("status")) for m in missions)),
                      "queue":dict(Counter(_status(j.get("status")) for j in jobs)),
                      "operators":dict(Counter(_status(o.get("status")) for o in operators))},
            "queue_policy":{"enabled":bool(policy.get("enabled")),"paused":bool(policy.get("paused")),
                            "can_dispatch":bool(policy.get("can_dispatch")),"can_computer":bool(policy.get("can_computer")),
                            "desktop_available":bool(policy.get("desktop_available"))},
            "summary":{k:len(store.all(kind)) for k,kind in (("goals","goal"),("watches","watch"),("inbox","inbox"),("facts","fact"),("spaces","space"),("artifacts","artifact"),("approvals","approval"))},
            "missions":[],"agents":[],"queue":[],"operators":[],"templates":[],"workflows":[]}
        result["summary"]["pending_actions"]=sum(a.get("status")=="pendente" for m in missions for a in m.get("actions",[]))
        try:
            with store._conn() as conn:result["summary"]["audit_entries"]=int(conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0])
        except Exception:pass # unavailable is not a zero count
        for m in _recent(missions):
            if not _id(m.get("id")):continue
            draft=m.get("status")=="rascunho" and m.get("workspace_isolated") is True and m.get("auto_routing") is True and not m.get("context") and bool(policy.get("can_dispatch"))
            row={"id":m["id"],"title":_name(m.get("title")) or "Tarefa","status":_status(m.get("status")),
                 "created_at":_time(m.get("created_at")),"updated_at":_time(m.get("updated_at")),"team":[{"name":_name(r.get("name")),"status":_status(r.get("status"))}
                    for r in m.get("runs",[])[:6] if isinstance(r,dict)],
                 "receipt":_receipt(store,m,"mission"),"start_allowed":draft}
            row["controls"]=allowed_controls("mission",row,controls and m["id"] not in queues and (m["id"] in engine.active or draft))
            result["missions"].append(row)
        for a in _recent(agents):
            if _id(a.get("id")):result["agents"].append({"id":a["id"],"name":_name(a.get("name")) or "Agente","enabled":a.get("enabled") is True})
        for j in _recent(jobs):
            if not _id(j.get("id")):continue
            mission=by_mission.get(j.get("mission_id"),{})
            title=_name(j.get("step_title") or mission.get("title")) or ("Trabalho no computador" if j.get("kind")=="computer" else "Tarefa em segundo plano")
            result["queue"].append({"id":j["id"],"title":title,"kind":j.get("kind") if j.get("kind") in {"mission","computer"} else "mission",
                                   "status":_status(j.get("status")),"hold":j.get("hold") is True,"not_before":_stamp(j.get("not_before")),
                                   "created_at":_time(j.get("created_at")),"updated_at":_time(j.get("updated_at")),"receipt":_receipt(store,j,"queue"),
                                   "controls":allowed_controls("queue",j,controls)})
        for o in _recent(operators):
            if _id(o.get("id")):result["operators"].append({"id":o["id"],"title":"Operação no computador","status":_status(o.get("status")),
                 "created_at":_time(o.get("created_at")),"updated_at":_time(o.get("updated_at")),"controls":allowed_controls("operator",o,controls and o["id"] not in queued_operators and o["id"] in engine.operator.active)})
        for t in _recent(templates):
            if not _id(t.get("id")) or not _id(t.get("revision")):continue
            kinds={step.get("kind") for step in t.get("steps",[]) if isinstance(step,dict)}
            launch=bool(kinds and kinds<={"mission","computer"} and all(policy.get("can_computer" if k=="computer" else "can_dispatch") for k in kinds))
            row={"id":t["id"],"revision":t["revision"],"name":_name(t.get("name")) or "Modelo","steps":len(t.get("steps",[])),
                 "created_at":_time(t.get("created_at")),"updated_at":_time(t.get("updated_at")),"launch_allowed":launch}
            row["controls"]=allowed_controls("template",row,controls)
            result["templates"].append(row)
        for run in _recent(runs):
            r=auto._run_summary(run,lookup)
            if _id(r.get("id")):result["workflows"].append({"id":r["id"],"name":_name(r.get("name")) or "Fluxo","status":_status(r.get("status")),
                 "created_at":_time(r.get("created_at")),"steps":r["total"],"completed":r["completed"],"controls":allowed_controls("workflow",r,controls)})
    # Preserve exact totals and active-first ordering in a bounded mirror.
    # No unbounded histories or content. If necessary drop oldest rows, never
    # replace the counts with visible-row counts.
    for key in ("missions","queue","operators","workflows"):
        result[key].sort(key=lambda row:row.get("status") in ACTIVE_MISSIONS or row.get("status") in {"queued","running","paused","dispatching","cancelling"},reverse=True)
    def wire():return json.dumps(result,ensure_ascii=False,separators=(",",":"))
    payload=wire()
    while len(payload.encode("utf-8"))>LIMIT_BYTES:
        candidates=[key for key in ("missions","queue","operators","workflows","templates","agents") if result[key]]
        if not candidates:break
        key=max(candidates,key=lambda k:len(result[k]));result[key].pop();payload=wire()
    return payload

class WorkMirror:
    def __init__(self):self.acked=None
    def reset(self):self.acked=None
    def build(self,engine,generation,revision,control):
        data=build(engine,control)
        digest=hashlib.sha256(data.encode("utf-8")).hexdigest()
        key=(generation,revision,digest)
        result={"revision":revision,"digest":digest,"control":control}
        if key!=self.acked:result["payload"]=data
        return result
    def ack(self,generation,wire,answer):
        if isinstance(answer,dict) and answer.get("work_ack")==wire.get("digest"):
            self.acked=(generation,wire.get("revision"),wire.get("digest"))
        else:self.reset()
