"""Durable, explicitly authorized queue for unattended local work.

One worker uses the existing scoped mission/operator APIs, never a second executor.
Pending jobs are restart-safe; a dispatched job is not automatically replayed.
"""
from __future__ import annotations

import ctypes
import datetime as dt
import hmac
import os
import re
from pathlib import Path
import threading
import time

from .engine import Cancelled, EngineError
from .access_gate import account_allowed,MESSAGE as ACCESS_MESSAGE
from .store import StoreError, now, uid
from .windows_startup import WindowsStartup, StartupError, STARTUP_NAME

POLICY_ID = "unattended-work"
WORKSTATION_ID = "unattended-workstation"
KIND = "autonomy_job"
MAX_PENDING = 30
MAX_HISTORY = 100
MAX_OBJECTIVE = 12000
TEMPLATE_KIND = "autonomy_template"
WORKFLOW_KIND = "autonomy_workflow"
MAX_TEMPLATES = 40
MAX_STEPS = 6
MAX_WORKFLOW_HISTORY = 30
JOB_TERMINAL = {"success", "failed", "cancelled", "blocked", "review", "interrupted"}
JOB_ACTIVE = {"dispatching", "running", "paused", "cancelling"}
MISSION_ACTIVE = {"planejando", "executando", "sintetizando", "aplicando", "pausada", "cancelando"}
DEFAULT_POLICY = {"enabled": False, "paused": False, "allow_computer": False,
                  "routes": {}, "computer_revision": "", "revision": ""}


def interactive_desktop():
    """Fail closed on locked/disconnected desktops. Never unlock a session."""
    if os.name != "nt":
        return False
    try:
        from ctypes import wintypes
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        api.OpenInputDesktop.restype = wintypes.HANDLE
        api.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                  wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        api.GetUserObjectInformationW.restype = wintypes.BOOL
        api.CloseDesktop.argtypes = [wintypes.HANDLE]
        api.CloseDesktop.restype = wintypes.BOOL
        handle = api.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
        if not handle:
            return False
        try:
            buf, needed = ctypes.create_unicode_buffer(256), wintypes.DWORD()
            return bool(api.GetUserObjectInformationW(handle, 2, buf, ctypes.sizeof(buf),
                                                      ctypes.byref(needed))) and buf.value.casefold() == "default"
        finally:
            api.CloseDesktop(handle)
    except Exception:
        return False


def _set_awake(enabled):
    """Thread-scoped request; no modification of Windows power policy."""
    if os.name!="nt":return False
    try:
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.SetThreadExecutionState.argtypes=[ctypes.c_uint]
        kernel.SetThreadExecutionState.restype=ctypes.c_uint
        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED; do not keep monitor on.
        return bool(kernel.SetThreadExecutionState(0x80000001 if enabled else 0x80000000))
    except Exception:return False


def _route_rows(rows):
    return [{k: p.get(k) for k in ("id", "url", "adapter", "model", "consent_token")} for p in rows]


def _approved_routes(rows):
    return {p["id"]: p["consent_token"] for p in rows}


def _stamp(value):
    if value in ("", None):
        return 0
    if not isinstance(value, str) or len(value) > 40:
        raise EngineError("Informe data e hora com fuso horário.")
    try:
        target = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if target.tzinfo is None:
            raise ValueError()
        seconds = target.timestamp()
        if seconds > time.time() + 366 * 86400:
            raise ValueError()
        return max(0, seconds)
    except (ValueError, OSError, OverflowError):
        raise EngineError("Informe uma data válida nos próximos 12 meses, com fuso horário.") from None


class AutonomyService:
    def __init__(self, engine, *, autostart=True, desktop_probe=interactive_desktop):
        self.engine, self.store = engine, engine.store
        self.stop_event, self.wake = threading.Event(), threading.Event()
        self.desktop_probe = desktop_probe
        self.thread = None
        self.awake_active = False
        self.startup=WindowsStartup(Path(__file__).resolve().parents[1],self.store.directory)
        # A previous explicit opt-in may point at an older private runtime.
        # Repair that exact owned entry only; absence is an intentional opt-out.
        self.startup.repair_enabled()
        with engine.lock:
            self._recover()
        if autostart:self.start()

    def start(self):
        # Publish before the worker can start a restored mission, so the
        # Engine's call/effect hooks cannot miss the autonomy guard at startup.
        with self.engine.lock:
            if self.stop_event.is_set():raise EngineError("A fila está encerrada.")
            existing=getattr(self.engine,"autonomy",None)
            if existing is not None and existing is not self:
                raise EngineError("Já existe uma fila de trabalho nesta Central.")
            self.engine.autonomy=self
            if self.thread is None:
                self.thread = threading.Thread(target=self._loop, name="PatyAutonomy", daemon=True)
                self.thread.start()

    def _policy(self):
        try:
            return self.store.get("consent", POLICY_ID)
        except StoreError:
            return {"id": POLICY_ID, **DEFAULT_POLICY}

    def _workstation(self):
        try:return self.store.get("consent",WORKSTATION_ID)
        except StoreError:return {"id":WORKSTATION_ID,"keep_awake":False}

    def _startup_command(self):
        return self.startup.command()

    def _startup_enabled(self):
        return bool(self.startup.summary().get("start_at_login"))

    def workstation(self,data):
        if data.get("approve") is not True:
            raise EngineError("Confirme a preferência local de funcionamento do computador.")
        # Allow the Settings drawer to modify just startup, without silently
        # changing the previously authorized keep-awake policy. The older
        # autonomy page may still save both switches together.
        requested={k:data[k] for k in ("keep_awake","start_at_login") if k in data}
        if not requested or any(type(value) is not bool for value in requested.values()):
            raise EngineError("Selecione as preferências de funcionamento.")
        if os.name!="nt" and any(requested.values()):
            raise EngineError("Inicialização automática e prevenção de suspensão disponíveis somente no Windows.")
        with self.engine.lock:
            if "start_at_login" in requested:
                try:self.startup.set(requested["start_at_login"])
                except StartupError as exc:raise EngineError(str(exc)) from None
            if "keep_awake" in requested:
                keep_awake=requested["keep_awake"]
                try:self.store.modify("consent",WORKSTATION_ID,lambda d:d.update(keep_awake=keep_awake))
                except StoreError:self.store.create("consent",{"id":WORKSTATION_ID,"keep_awake":keep_awake})
            self.wake.set()
            return self._workstation_summary()

    def _workstation_summary(self):
        return {**self.startup.summary(),"keep_awake":bool(self._workstation().get("keep_awake")),
                "awake_active":self.awake_active}

    def _update_awake(self):
        p=self._policy()
        enabled=bool(account_allowed(self.engine) and p.get("enabled") and self._workstation().get("keep_awake") and any(
                j["status"] not in JOB_TERMINAL for j in self.store.all(KIND)))
        if enabled!=self.awake_active:
            success=_set_awake(enabled)
            if success:self.awake_active=enabled

    def _rows(self):
        return self.engine.consent.decorate(self.engine._ready_auto_providers())

    def _valid(self, policy, kind, rows=None):
        if not policy.get("enabled"):
            return False, "Ative o modo autônomo na Central."
        rows = self._rows() if rows is None else rows
        tokens = _approved_routes(rows)
        routes = policy.get("routes", {})
        if (not tokens or set(tokens) != set(routes) or
                not all(t and hmac.compare_digest(t, routes[k]) for k, t in tokens.items())):
            return False, "As contas, modelos ou custos mudaram. Revise as permissões locais."
        pairs = [self.engine._provider_snapshot(p["id"]) for p in rows]
        if kind == "mission":
            if not self.engine.consent.allowed(pairs):
                return False, "Autorize permanentemente as contas de texto em Provedores."
        elif kind == "computer":
            if not policy.get("allow_computer"):
                return False, "O trabalho no computador não está autorizado nesta fila."
            grant = self.engine.computer_consent.record()
            if grant.get("revision") != policy.get("computer_revision") or not self.engine.computer_consent.allowed(grant.get("scope"),rows):
                return False, "A autorização de computador mudou. Revise as permissões locais."
        else:
            return False, "Tipo de tarefa desconhecido."
        return True, ""

    def _check_valid(self, policy, kind, rows=None):
        try:
            return self._valid(policy,kind,rows)
        except Exception:
            return False, "Não foi possível confirmar as autorizações atuais. Revise os provedores."

    def configuration(self):
        """Local owner UI only; never return this to a paired device."""
        with self.engine.lock:
            p, rows = self._policy(), self._rows()
            pairs = [self.engine._provider_snapshot(x["id"]) for x in rows]
            return {"policy": self._summary(p),
                    "providers": [{**x,"standing":self.engine.consent.allowed([pair])}
                                  for x,pair in zip(rows,pairs)],
                    "computer":self.engine.computer_consent.current(),
                    "computer_revision":self.engine.computer_consent.record().get("revision"),
                    "route_confirmation":_route_rows(rows), "workstation":self._workstation_summary()}

    def configure(self, data):
        """Explicit local-only setup; reconfiguration invalidates old jobs."""
        if data.get("approve") is not True or type(data.get("enabled")) is not bool:
            raise EngineError("Confirme a configuração explícita do modo autônomo.")
        with self.engine.lock:
            result = {"enabled":data["enabled"], "paused":False, "allow_computer":False,
                      "routes":{}, "computer_revision":"", "revision":uid(), "approved_at":now()}
            if data["enabled"]:
                rows = self._rows()
                expected = _route_rows(rows)
                submitted = data.get("approved_providers")
                try:
                    valid = bool(expected) and sorted(submitted,key=lambda x:x["id"])==sorted(expected,key=lambda x:x["id"])
                except (TypeError,KeyError,ValueError):
                    valid = False
                if not valid or any(not r.get("consent_token") for r in expected):
                    raise EngineError("Revise as contas e custos: a lista de provedores mudou.")
                pairs = [self.engine._provider_snapshot(x["id"]) for x in rows]
                if not self.engine.consent.allowed(pairs):
                    raise EngineError("Em Provedores, autorize permanentemente as contas de texto antes de ativar a fila.")
                if data.get("allow_computer") is True:
                    grant = self.engine.computer_consent.record()
                    if grant.get("revision") != data.get("computer_revision") or not self.engine.computer_consent.allowed(grant.get("scope"),rows):
                        raise EngineError("Autorize o Modo Computador nas permissões e revise seu escopo antes de ativá-lo na fila.")
                    result.update(allow_computer=True,computer_revision=grant["revision"])
                result["routes"] = _approved_routes(rows)
            try:
                self.store.modify("consent", POLICY_ID, lambda d:d.update(result))
            except StoreError:
                self.store.create("consent", {"id":POLICY_ID, **result})
            # A changed grant never silently reassociates queued jobs.
            for job in self.store.all(KIND):
                if job.get("policy_revision") == result["revision"]:
                    continue
                if job["status"] in JOB_ACTIVE:
                    self._cancel(job,"A autorização autônoma mudou; a execução foi interrompida.")
                elif job["status"] == "queued":
                    self._change(job["id"],"blocked","A autorização autônoma mudou. Envie novamente após revisar.")
            self.wake.set()
            return self._summary(result)

    def _summary(self,p):
        mission,msg = self._check_valid(p,"mission")
        computer,computer_msg = self._check_valid(p,"computer")
        return {k:p.get(k) for k in ("enabled","paused","allow_computer","revision","approved_at")} | {
            "can_dispatch":mission and not p.get("paused",False),
            "can_computer":computer and not p.get("paused",False),
            "reason":msg,
            "computer_reason":computer_msg,
            "desktop_available":bool(self.desktop_probe()),
            "limit":MAX_PENDING,
            "concurrency":1,
        }

    def enqueue(self,data):
        if not account_allowed(self.engine):raise EngineError(ACCESS_MESSAGE)
        objective = data.get("objective")
        kind = data.get("kind","mission")
        rid = data.get("request_id")
        if not isinstance(objective,str) or not 0 < len(objective.strip()) <= MAX_OBJECTIVE:
            raise EngineError(f"Descreva a missão em até {MAX_OBJECTIVE} caracteres.")
        objective = objective.strip()
        if kind not in {"mission","computer"}:
            raise EngineError("Escolha trabalho em segundo plano ou operação visível.")
        if rid is not None and (not isinstance(rid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,96}",rid)):
            raise EngineError("Identificador de solicitação inválido.")
        start_at = _stamp(data.get("not_before"))
        with self.engine.lock:
            jobs = self.store.all(KIND)
            if rid:
                for old in jobs:
                    if old.get("request_id") == rid:
                        if old["objective"]!=objective or old["kind"]!=kind or old.get("not_before",0)!=start_at:
                            raise EngineError("Identificador já utilizado para outra tarefa.")
                        return self._public_job(old)
            policy = self._policy()
            valid, reason = self._check_valid(policy,kind)
            if not valid:
                raise EngineError(reason)
            if sum(j["status"] not in JOB_TERMINAL for j in jobs) >= MAX_PENDING:
                raise EngineError("Fila cheia. Cancele ou aguarde as tarefas.")
            # Bound historical records (mission evidence remains in original records).
            terminal = [j for j in jobs if j["status"] in JOB_TERMINAL and not j.get("workflow_run_id")]
            for old in terminal[:max(0,len(terminal)-MAX_HISTORY+1)]:
                self.store.delete(KIND,old["id"])
            job = self.store.create(KIND,{"objective":objective,"kind":kind,"status":"queued",
                "policy_revision":policy["revision"],"request_id":rid or uid(),"not_before":start_at,
                "mission_id":None,"operator_id":None,"hold":False,"result":"","error":"","progress":"",
                "events":[{"time":now(),"text":"Tarefa registrada; aguardando execução."}]})
            self.wake.set()
            return self._public_job(job)

    # Templates are reusable instructions only. Saving/editing a template
    # grants no authority, makes no inference call, and executes nothing.
    @staticmethod
    def _text_field(value, maximum, label):
        if not isinstance(value,str) or not 0 < len(value.strip()) <= maximum:
            raise EngineError(f"{label}: preencha até {maximum} caracteres.")
        return value.strip()

    def save_template(self,data):
        name=self._text_field(data.get("name"),100,"Nome do modelo")
        entries=data.get("steps")
        if not isinstance(entries,list) or not 1 <= len(entries) <= MAX_STEPS:
            raise EngineError(f"Inclua de 1 a {MAX_STEPS} etapas.")
        steps=[]
        for i,entry in enumerate(entries,1):
            if not isinstance(entry,dict):raise EngineError("Etapa inválida.")
            kind=entry.get("kind","mission")
            if kind not in ("mission","computer"):
                raise EngineError("Escolha o modo de execução da etapa.")
            title=self._text_field(entry.get("title") or f"Etapa {i}",100,"Título da etapa")
            objective=self._text_field(entry.get("objective"),MAX_OBJECTIVE,"Objetivo")
            steps.append({"title":title,"objective":objective,"kind":kind})
        with self.engine.lock:
            existing_id=data.get("id")
            fields={"name":name,"steps":steps,"revision":uid()}
            if existing_id:
                old=self.store.get(TEMPLATE_KIND,existing_id)
                if old["revision"]!=data.get("revision"):
                    raise EngineError("Esse modelo foi alterado. Atualize a lista antes de salvar.")
                return self.store.modify(TEMPLATE_KIND,existing_id,lambda d:d.update(fields))
            if len(self.store.all(TEMPLATE_KIND))>=MAX_TEMPLATES:
                raise EngineError("Limite de modelos atingido. Remova um modelo que não usa mais.")
            return self.store.create(TEMPLATE_KIND,fields)

    def delete_template(self,data):
        with self.engine.lock:
            template=self.store.get(TEMPLATE_KIND,data.get("id"))
            if template["revision"]!=data.get("revision"):
                raise EngineError("Esse modelo foi alterado. Atualize a lista antes de remover.")
            self.store.delete(TEMPLATE_KIND,template["id"])
            # Existing executions retain their immutable objective snapshots.
            return {"id":template["id"],"deleted":True}

    @staticmethod
    def _run_summary(run,lookup):
        jobs=[lookup.get(id) for id in run["job_ids"]]
        statuses=[j["status"] if j else "interrupted" for j in jobs]
        if all(s=="success" for s in statuses):
            status="success"
        elif "cancelling" in statuses:
            status="cancelling"
        elif "dispatching" in statuses or "running" in statuses:
            status="running"
        elif "paused" in statuses:
            status="paused"
        elif any(s=="queued" for s in statuses):
            status="queued"
        elif any(s=="review" for s in statuses):
            status="review"
        elif any(s in {"failed","blocked","interrupted"} for s in statuses):
            status="blocked"
        else:
            status="cancelled"
        return {k:run.get(k) for k in ("id","template_id","template_revision","name","created_at","not_before")} | {
            "status":status,"completed":statuses.count("success"),"total":len(statuses),
            "steps":[{"id":id,"status":statuses[i],"title":j.get("step_title","Etapa") if j else "Etapa indisponível",
                      "kind":j.get("kind") if j else None,"error":j.get("error","") if j else ""}
                     for i,(id,j) in enumerate(zip(run["job_ids"],jobs))]
        }

    def workflows(self):
        """Owner-only endpoint; template instructions remain stored locally."""
        with self.engine.lock:
            index={j["id"]:j for j in self.store.all(KIND)}
            return {"templates":list(reversed(self.store.all(TEMPLATE_KIND))),
                    "runs":[self._run_summary(r,index) for r in reversed(self.store.all(WORKFLOW_KIND))],
                    "max_steps":MAX_STEPS,"max_templates":MAX_TEMPLATES}

    def _prune_workflows(self,conn,runs,lookup):
        # Never delete a predecessor while any step of its workflow can run.
        complete=[r for r in runs if all(lookup.get(id,{}).get("status") in JOB_TERMINAL for id in r["job_ids"])]
        for run in complete[:max(0,len(complete)-MAX_WORKFLOW_HISTORY+1)]:
            for id in run["job_ids"]:
                conn.execute("DELETE FROM records WHERE kind=? AND id=?",(KIND,id))
            conn.execute("DELETE FROM records WHERE kind=? AND id=?",(WORKFLOW_KIND,run["id"]))

    def launch_workflow(self,data):
        if data.get("approve") is not True:
            raise EngineError("Confirme a inclusão de todas as etapas na fila.")
        rid=data.get("request_id")
        if not isinstance(rid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,96}",rid):
            raise EngineError("Identificador de solicitação inválido.")
        start_at=_stamp(data.get("not_before"))
        with self.engine.lock:
            runs=self.store.all(WORKFLOW_KIND)
            jobs=self.store.all(KIND)
            lookup={j["id"]:j for j in jobs}
            for old in runs:
                if old.get("request_id")==rid:
                    if (old["template_id"],old["template_revision"],old.get("not_before",0))!=(data.get("id"),data.get("revision"),start_at):
                        raise EngineError("Identificador já utilizado para outro fluxo.")
                    return self._run_summary(old,lookup)
            template=self.store.get(TEMPLATE_KIND,data.get("id"))
            if template["revision"]!=data.get("revision"):
                raise EngineError("O modelo mudou. Confira novamente as etapas.")
            policy=self._policy()
            rows=self._rows()
            for kind in {step["kind"] for step in template["steps"]}:
                valid,reason=self._check_valid(policy,kind,rows)
                if not valid:raise EngineError(reason)
            count=len(template["steps"])
            if count+sum(j["status"] not in JOB_TERMINAL for j in jobs)>MAX_PENDING:
                raise EngineError("A fila não tem espaço para todas as etapas. Nenhuma etapa foi adicionada.")
            run={"id":uid(),"template_id":template["id"],"template_revision":template["revision"],
                 "name":template["name"],"request_id":rid,"not_before":start_at,"job_ids":[uid() for _ in range(count)]}
            # Exactly one atomic transaction for the run and its job documents,
            # using Store's backend-neutral transaction/session helpers.
            with self.store.lock,self.store._conn() as conn:
                conn.execute("BEGIN IMMEDIATE")
                self._prune_workflows(conn,runs,lookup)
                run=self.store._insert(conn,WORKFLOW_KIND,run)
                for i,step in enumerate(template["steps"]):
                    job=self.store._insert(conn,KIND,{"id":run["job_ids"][i],"objective":step["objective"],"kind":step["kind"],
                        "status":"queued","policy_revision":policy["revision"],"request_id":uid(),
                        "not_before":start_at,"mission_id":None,"operator_id":None,"hold":False,
                        "result":"","error":"","progress":"","workflow_run_id":run["id"],"workflow_name":run["name"],
                        "step_title":step["title"],"step_index":i+1,"step_count":count,
                        "depends_on":run["job_ids"][i-1] if i else None,
                        "events":[{"time":now(),"text":"Etapa registrada; aguarda a conclusão bem-sucedida da anterior." if i else "Etapa inicial registrada."}]})
                    lookup[job["id"]]=job
            self.wake.set()
            return self._run_summary(run,lookup)

    def cancel_workflow(self,data):
        if data.get("approve") is not True:
            raise EngineError("Confirme a parada do fluxo de trabalho.")
        with self.engine.lock:
            run=self.store.get(WORKFLOW_KIND,data.get("id"))
            jobs={j["id"]:j for j in self.store.all(KIND)}
            for id in run["job_ids"]:
                job=jobs.get(id)
                if job and job["status"] not in JOB_TERMINAL:
                    self._cancel(job,"Parada do fluxo solicitada. Nenhum efeito anterior será desfeito.")
            self.wake.set()
            return self._run_summary(run,{j["id"]:j for j in self.store.all(KIND)})

    def _check_predecessor(self,j,index):
        dependency=j.get("depends_on")
        if not dependency:return True
        previous=index.get(dependency)
        if previous and (previous.get("workflow_run_id")!=j.get("workflow_run_id") or
                         previous.get("step_index",0)+1!=j.get("step_index")):
            previous=None
        if previous and previous.get("status")=="success":return True
        if previous is None or previous.get("status") in JOB_TERMINAL:
            self._change(j["id"],"blocked","Etapa anterior não concluída com sucesso.",
                         error="Fluxo interrompido: confira o resultado da etapa anterior. Nenhuma etapa posterior será executada automaticamente.")
        elif j.get("progress")!="Aguardando etapa anterior":
            self._change(j["id"],None,"Aguardando conclusão da etapa anterior.",progress="Aguardando etapa anterior")
        return False

    def _change(self,id,status=None,message="",**values):
        def mutate(j):
            if status:
                j["status"] = status
            j.update(values)
            if message:
                j["events"] = (j.get("events",[])+[{"time":now(),"text":message[:1000]}])[-30:]
        return self.store.modify(KIND,id,mutate)

    def _public_job(self,job):
        view = {k:job.get(k) for k in ("id","objective","kind","status","created_at","updated_at","not_before",
                   "mission_id","operator_id","hold","result","error","progress","events",
                   "workflow_run_id","workflow_name","step_title","step_index","step_count")}
        # Read-only evidence is current, not synthetic progress. Bound payload size.
        # A completed queue item is a historical execution, not a live alias
        # for the mission which a user could run again later.
        evidence = job.get("terminal_evidence") if job["status"] in JOB_TERMINAL else self._evidence(job)
        if evidence:
            view["progress"] = evidence["progress"]
            view["result"] = evidence["result"]
            view["evidence"] = evidence["events"]
        return view

    def _evidence(self,j):
        try:
            if j.get("mission_id"):
                m = self.store.get("mission",j["mission_id"])
                if j.get("mission_round_start")!=m.get("round_event_start"):return None
                # New round answers must never appear as a replay of earlier success.
                history=m.get("events",[])
                start=m.get("round_event_start",0)
                if type(start) is not int or start<0 or start>len(history):start=len(history)
                round_events=history[start:]
                answer = next((str(e.get("text","")) for e in reversed(round_events) if e.get("kind")=="answer"),"")
                events = [{"time":e.get("time"),"text":str(e.get("text",""))[:500]} for e in round_events[-8:]]
                round_ids=m.get("round_action_ids")
                records=[a for a in m.get("actions",[]) if round_ids is None or a["id"] in round_ids]
                counts = {s:sum(a.get("status")==s for a in records) for s in ("concluida","pendente","bloqueada","incerta","recusada")}
                runs = m.get("runs",[])
                progress = f"{m['status']} · {sum(r.get('status')=='concluido' for r in runs)}/{len(runs)} agentes · {counts['concluida']} ações concluídas · {counts['pendente']} pendentes"
                return {"status":m["status"],"progress":progress,"events":events,"result":answer[:12000],"counts":counts,"delivery_incomplete":m.get("delivery_incomplete") is True}
            if j.get("operator_id"):
                o = self.store.get("operator",j["operator_id"])
                return {"status":o["status"],"progress":o["status"],"events":[{"time":e.get("time"),"text":str(e.get("text",""))[:500]} for e in o.get("events",[])[-8:]],
                        "result":str(o.get("result",""))[:12000],"error":str(o.get("error",""))[:1000],"result_source":o.get("result_source","")}
        except StoreError:
            pass
        return None

    def status(self):
        with self.engine.lock:
            p = self._policy()
            jobs = self.store.all(KIND)
            # Preserve pending/running items even with a full history.
            visible = [j for j in jobs if j["status"] not in JOB_TERMINAL] + [j for j in jobs if j["status"] in JOB_TERMINAL][-MAX_HISTORY:]
            counts={state:sum(j["status"]==state for j in jobs) for state in JOB_TERMINAL | JOB_ACTIVE | {"queued"}}
            return {"policy":self._summary(p),"jobs":[self._public_job(j) for j in reversed(visible)],
                    "counts":counts,"scheduled":sum(j["status"]=="queued" and j.get("not_before",0)>time.time() for j in jobs),
                    "held":sum(j["status"]=="queued" and j.get("hold") is True for j in jobs)}

    def _cancel(self,j,message="Cancelamento solicitado. Efeitos já realizados não serão desfeitos."):
        mid,oid=j.get("mission_id"),j.get("operator_id")
        if mid in self.engine.active:
            self.engine.cancel(mid)
            self._change(j["id"],"cancelling",message,error=message)
        elif oid in self.engine.operator.active:
            self.engine.operator.cancel(oid)
            self._change(j["id"],"cancelling",message,error=message)
        elif j["status"] in {"running","dispatching","paused","cancelling"}:
            # A worker may already have finished. Reconcile evidence rather than falsely claim cancellation.
            self._finish_from_evidence(j, fallback="interrupted")
        elif j["status"] == "queued":
            self._change(j["id"],"cancelled",message,error=message)

    def control(self,data):
        action=data.get("action")
        with self.engine.lock:
            j=self.store.get(KIND,data.get("id"))
            if action=="cancel":
                self._cancel(j)
            elif action=="pause":
                if j["status"]=="queued":
                    self._change(j["id"],None,"Tarefa em espera manual.",hold=True)
                elif j["status"]=="running" and j.get("mission_id") in self.engine.active:
                    self.engine.pause(j["mission_id"])
                    self._change(j["id"],"paused","Pausa solicitada.")
                else:
                    raise EngineError("Operações de interface não podem ser pausadas com segurança. Cancele quando necessário.")
            elif action=="resume":
                policy=self._policy()
                valid,reason=self._check_valid(policy,j["kind"])
                if not valid or policy.get("revision")!=j.get("policy_revision"):
                    raise EngineError(reason or "A autorização mudou; envie uma nova tarefa após revisar.")
                if j["status"]=="queued":
                    self._change(j["id"],None,"Tarefa liberada da espera manual.",hold=False)
                elif j["status"]=="paused" and j.get("mission_id") in self.engine.active:
                    self.engine.resume(j["mission_id"])
                    self._change(j["id"],"running","Execução retomada.")
                else:
                    raise EngineError("Não há tarefa pausada para retomar.")
            else:
                raise EngineError("Comando de fila inválido.")
            self.wake.set()
            return self._public_job(self.store.get(KIND,j["id"]))

    def pause_queue(self,data):
        if type(data.get("paused")) is not bool:
            raise EngineError("Informe se a fila deve aguardar.")
        with self.engine.lock:
            if not self._policy().get("enabled"):
                raise EngineError("O modo autônomo está desativado.")
            # Pause new dispatch only; no interruption of already running work.
            p=self.store.modify("consent",POLICY_ID,lambda d:d.update(paused=data["paused"]))
            self.wake.set()
            return self._summary(p)

    def guard(self,mission_id):
        """Called at mission dispatch/effect boundaries, not only by poller."""
        with self.engine.lock:
            # No effect on ordinary missions outside this queue.
            j=next((j for j in self.store.all(KIND) if j.get("mission_id")==mission_id and j["status"] in JOB_ACTIVE),None)
            if j is None:return
            p=self._policy()
            valid,reason=self._check_valid(p,j["kind"])
            if (not valid or p.get("revision") != j.get("policy_revision") or
                    j["status"]=="cancelling" or self.stop_event.is_set()):
                c=self.engine.active.get(mission_id)
                if c:c.cancel.set();c.wake()
                raise Cancelled(reason or "Permissão autônoma revogada.")

    def guard_operator(self, operator_id):
        """Revalidate the exact queue grant at operator call/effect boundaries.

        Non-queue operators continue using their own explicit consent. An
        unattended operator must not continue if the desktop becomes locked,
        the queue grant changes, or its linked job stops being active.
        """
        with self.engine.lock:
            job=next((j for j in self.store.all(KIND) if j.get("operator_id")==operator_id),None)
            if job is None:return
            policy=self._policy()
            valid,reason=self._check_valid(policy,"computer")
            if (not account_allowed(self.engine) or not valid or
                    policy.get("revision")!=job.get("policy_revision") or
                    job.get("status") not in {"dispatching","running"} or
                    self.stop_event.is_set() or not self.desktop_probe()):
                cancel=self.engine.operator.active.get(operator_id)
                if cancel:cancel.set()
                raise Cancelled(reason or "Autorização ou desktop interativo indisponível. Operação interrompida.")

    def _finish_from_evidence(self,j,fallback=None):
        evidence=self._evidence(j)
        if not evidence:
            if fallback:
                self._change(j["id"],fallback,"Estado da execução não confirmado; confira antes de repetir.",error="Nenhuma repetição automática foi iniciada.")
            return
        state=evidence["status"]
        if state in MISSION_ACTIVE or state in {"prepared","running"}:
            if fallback:
                self._change(j["id"],fallback,"Execução anterior sem confirmação final; confira os efeitos antes de repetir.",error="Nenhuma repetição automática foi iniciada.")
            return
        counts=evidence.get("counts",{})
        if state in {"cancelada","cancelled"}:
            status,error="cancelled",j.get("error") or "Cancelada; confira efeitos anteriores."
        elif state in {"interrompida","timeout"}:
            status,error="interrupted","Execução interrompida; confira efeitos antes de reenviar."
        elif evidence.get("delivery_incomplete"):
            status,error="review","Entrega parcial: confira o arquivo realmente produzido, o destino solicitado e a revisão pendente. Nenhuma ação externa foi presumida."
        elif state in {"aguardando_acoes","partial"} or any(counts.get(x,0) for x in ("pendente","bloqueada","incerta","recusada")):
            status="review"
            error=("A pesquisa trouxe resultados parciais; confira os links e as limitações."
                   if state=="partial" and evidence.get("result_source")=="local_search" else
                   "A conclusão da operação não foi confirmada. Confira o relato e as ações efetivamente registradas."
                   if state=="partial" else
                   "Existem ações não executadas ou de resultado incerto. Revise a missão; nenhuma aprovação foi presumida.")
        elif state in {"concluida","success"}:
            status,error="success",""
        else:
            status,error="failed" if state in {"failed","falhou"} else fallback or "failed",evidence.get("error") or "A execução não foi concluída; consulte as evidências para saber por quê."
        # Freeze the exact linked round. The receipt serializer already removes
        # local paths/content; never reconstruct it against a later rerun.
        from .remote_dashboard import _task_receipt
        receipt=_task_receipt(self.store,j,"queue") if j.get("mission_id") else {}
        self._change(j["id"],status,"Estado final confirmado: "+status,
                     progress=evidence["progress"],result=evidence["result"],error=error,
                     terminal_evidence={"progress":evidence["progress"],"result":evidence["result"],"events":evidence["events"]},
                     terminal_receipt=receipt)

    def _recover(self):
        # Queued and not-yet-dispatched tasks retain their authorization version.
        # A dispatch marker is committed before any side effects.
        for j in self.store.all(KIND):
            if j["status"] in JOB_ACTIVE:
                self._finish_from_evidence(j,fallback="interrupted")

    def _dispatch(self,j,policy,rows):
        id=j["id"]
        # Stop racing with a scheduling cycle must not launch new work.
        if self.stop_event.is_set():return
        self._change(id,"dispatching","Iniciando tarefa sob autorização permanente.")
        try:
            if j["kind"]=="mission":
                p=self.engine.mission_quick_prepare(j["objective"])
                # Engine.start records this exact pre-dispatch event offset
                # while the same engine lock is held. Durable marker before effect.
                self._change(id,None,mission_id=p["id"],mission_round_start=len(p["mission"].get("events",[])))
                # Never auto-grant custom path, context, or effects outside new workspace.
                if not p.get("standing_approval"):
                    raise EngineError("A missão não está coberta pela autorização permanente.")
                expected=[{k:x.get(k) for k in ("id","url","model","adapter")} for x in rows]
                if self.stop_event.is_set():raise EngineError("A Central está encerrando.")
                self.engine.start(p["id"],j["objective"],False,expected,standing=True)
            else:
                cid=self.engine.chat.create("Modo autônomo · " + j["objective"][:80])
                p=self.engine.operator.prepare({"chat_id":cid,"objective":j["objective"],"scope":{"kind":"computer"}})
                self._change(id,None,operator_id=p["id"])
                if not p.get("standing_approval"):
                    raise EngineError("O escopo ou os provedores mudaram.")
                # Deterministic local commands never receive a provider roster;
                # the autonomous queue's own standing approval remains checked.
                expected=[] if p.get("local_only") is True else [{k:x.get(k) for k in ("id","url","model","adapter")} for x in rows]
                if self.stop_event.is_set():raise EngineError("A Central está encerrando.")
                self.engine.operator.start({"id":p["id"],"consent_key":p["consent_key"],"standing":True,"approved_providers":expected})
            self._change(id,"running","Execução iniciada pela Central.")
        except Exception:
            # If an unexpected exception follows a handoff, do not dispatch again.
            j=self.store.get(KIND,id)
            if j.get("mission_id") in self.engine.active or j.get("operator_id") in self.engine.operator.active:
                self._change(id,"running","A inicialização retornou um erro; acompanhando o trabalho já iniciado.")
            elif j.get("mission_id") or j.get("operator_id"):
                self._finish_from_evidence(j,fallback="interrupted")
                if self.store.get(KIND,id)["status"]=="dispatching":
                    self._change(id,"blocked","Não foi possível iniciar o executor.",error="Confira as permissões e o registro da tarefa antes de reenviar.")
            else:
                self._change(id,"blocked","Não foi possível preparar o trabalho.",error="Confira provedores e permissões. Nenhuma repetição automática.")

    def tick(self):
        """Single deterministic scheduling cycle; can be unit-tested without threads."""
        if self.stop_event.is_set():return
        with self.engine.lock:
            if self.engine.closing or self.stop_event.is_set() or not account_allowed(self.engine):return
            p=self._policy()
            jobs=self.store.all(KIND)
            for j in jobs:
                if j["status"] not in JOB_ACTIVE:continue
                valid,reason=self._check_valid(p,j["kind"])
                if not valid or p.get("revision")!=j.get("policy_revision"):
                    if j["status"]!="cancelling":self._cancel(j,reason or "A autorização mudou.")
                if j.get("mission_id") not in self.engine.active and j.get("operator_id") not in self.engine.operator.active:
                    self._finish_from_evidence(self.store.get(KIND,j["id"]),fallback="interrupted")
            # Refresh durable state after reconciliation. A dependent step may
            # only begin after its predecessor has recorded a confirmed success.
            jobs=self.store.all(KIND)
            index={j["id"]:j for j in jobs}
            # Propagate known failure chains even while the global queue is paused.
            for j in sorted(jobs,key=lambda j:j.get("step_index") or 0):
                if j["status"]=="queued" and j.get("depends_on"):
                    self._check_predecessor(j,index)
                    index[j["id"]]=self.store.get(KIND,j["id"])
            if p.get("paused") or self.engine.active or self.engine.operator.active or self.engine.action_busy:return
            rows=self._rows() if p.get("enabled") else []
            for j in jobs:
                j=index[j["id"]]
                if j["status"]!="queued" or not self._check_predecessor(j,index):continue
                valid,reason=self._check_valid(p,j["kind"],rows)
                if not valid or p.get("revision")!=j.get("policy_revision"):
                    self._change(j["id"],"blocked",reason or "A autorização mudou. Envie novamente.",error=reason or "A autorização mudou.")
                    continue
                if j.get("hold") or j.get("not_before",0)>time.time():continue
                if j["kind"]=="computer" and not self.desktop_probe():
                    # Tasks not requiring a desktop can use the same queue while locked.
                    if j.get("progress")!="Aguardando desktop interativo desbloqueado":
                        self._change(j["id"],None,"A sessão interativa está bloqueada ou indisponível.",progress="Aguardando desktop interativo desbloqueado")
                    continue
                if not account_allowed(self.engine):return
                self._dispatch(j,p,rows)
                break

    def _loop(self):
        try:
            while not self.stop_event.is_set():
                try:
                    self.tick()
                    self._update_awake()
                except Exception:
                    # No log of private prompt/credential; next cycle sees durable markers.
                    pass
                self.wake.wait(1.0)
                self.wake.clear()
        finally:
            if self.awake_active:
                _set_awake(False)
                self.awake_active=False

    def shutdown(self):
        self.stop_event.set(); self.wake.set()
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=2)
