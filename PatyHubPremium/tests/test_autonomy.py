"""Queue tests: actual scoped Engine mission, requests, crash markers and revocation."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from patyhub.autonomy import AutonomyService, KIND, MAX_PENDING
from patyhub.engine import Engine, EngineError
from patyhub.store import Store

class AutonomyTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"data")
        self.release=threading.Event();self.release.set()
        self.entered=threading.Event();self.calls=[]
        self.add_review=False
        def caller(p,key,system,prompt,cancel):
            self.calls.append((p["id"],prompt));self.entered.set()
            self.release.wait(3)
            if "diretor/coordenador" in system:return json.dumps({"mensagem":"Plano","tarefas":[]})
            if "especialista" in system:return "Relatório de teste"
            actions=[{"tipo":"criar","caminho":"evidencia.txt","conteudo":"Confirmado"}]
            if self.add_review:actions.append({"tipo":"editar","caminho":"privado.txt","conteudo":"Mudado"})
            return json.dumps({"mensagem":"Relatório final simulado","acoes":actions})
        self.engine=Engine(self.store,caller=caller)
        self.pid=self.engine.provider_save({"name":"Fixture","url":"http://127.0.0.1:1234/v1","adapter":"openai",
            "model":"mock","model_mode":"manual","secret":"synthetic"})
        self.store.modify("provider",self.pid,lambda p:p.update(model_cost="free"))
        self.queue=AutonomyService(self.engine,autostart=False,desktop_probe=lambda:False)
        self.engine.autonomy=self.queue

    def tearDown(self):
        self.release.set();self.queue.shutdown();self.engine.shutdown();self.tmp.cleanup()

    def configure(self,computer=False):
        c=self.queue.configuration()
        self.engine.consent.save({"enabled":True,"approved_providers":c["route_confirmation"]})
        if computer:
            self.engine.computer_consent.save({"enabled":True,"scope":{"mode":"computer","roots":[self.tmp.name],
                "allow_apps":True,"allow_browser":False},"approved_providers":c["route_confirmation"]})
        c=self.queue.configuration()
        return self.queue.configure({"approve":True,"enabled":True,
            "approved_providers":c["route_confirmation"],"allow_computer":computer,
            "computer_revision":c["computer_revision"]})

    def enqueue(self,kind="mission",**extra):
        return self.queue.enqueue({"objective":"Criar arquivo de evidência","kind":kind,**extra})

    def finish(self,job):
        deadline=time.monotonic()+7
        while self.engine.active and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(self.engine.active)
        self.queue.tick()
        return next(x for x in self.queue.status()["jobs"] if x["id"]==job["id"])

    def test_requires_explicit_policy_and_saved_consent(self):
        with self.assertRaises(EngineError):self.enqueue()
        c=self.queue.configuration()
        with self.assertRaises(EngineError):self.queue.configure({"enabled":True,"approve":True,"approved_providers":c["route_confirmation"]})
        self.configure()
        job=self.enqueue(request_id="once-012345")
        self.assertEqual(self.enqueue(request_id="once-012345")["id"],job["id"])
        with self.assertRaises(EngineError):
            self.queue.enqueue({"objective":"Outra","kind":"mission","request_id":"once-012345"})
        self.assertNotIn("consent_token",json.dumps(self.queue.status()))
        self.assertFalse(self.calls)

    def test_actual_scoped_engine_file_job(self):
        self.configure();j=self.enqueue();self.queue.tick()
        finished=self.finish(j)
        self.assertEqual(finished["status"],"success",finished)
        m=self.store.get("mission",finished["mission_id"])
        self.assertTrue(m["workspace_isolated"])
        self.assertEqual((Path(m["workspace"])/"evidencia.txt").read_text(),"Confirmado")
        self.assertEqual(finished["result"],"Relatório final simulado")
        self.assertTrue(finished["evidence"])

    def test_does_not_approve_pending_action(self):
        self.configure();self.add_review=True;j=self.enqueue()
        self.queue.tick();finished=self.finish(j)
        self.assertEqual(finished["status"],"review",finished)
        m=self.store.get("mission",finished["mission_id"])
        self.assertEqual(m["actions"][-1]["status"],"pendente")
        self.assertFalse((Path(m["workspace"])/"privado.txt").exists())

    def test_revoke_and_route_change_blocks_queued(self):
        self.configure();j=self.enqueue()
        self.store.set_secret(self.pid,"changed")
        self.queue.tick()
        self.assertEqual(self.store.get(KIND,j["id"])["status"],"blocked")
        self.assertFalse(self.calls)

    def test_cancel_active_after_revoking_grant(self):
        self.configure();self.release.clear();j=self.enqueue();self.queue.tick()
        self.assertTrue(self.entered.wait(2))
        self.queue.configure({"enabled":False,"approve":True})
        self.assertEqual(self.store.get(KIND,j["id"])["status"],"cancelling")
        self.release.set();finished=self.finish(j)
        self.assertEqual(finished["status"],"cancelled",finished)
        self.assertEqual(len(self.calls),1)

    def test_pause_and_scheduled_and_locked_desktop(self):
        self.configure(computer=True);a=self.enqueue("computer")
        b=self.enqueue(not_before=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat())
        c=self.enqueue();self.queue.control({"id":c["id"],"action":"pause"})
        self.queue.tick()
        jobs={j["id"]:j for j in self.queue.status()["jobs"]}
        self.assertIn("desktop",jobs[a["id"]]["progress"])
        self.assertTrue(jobs[c["id"]]["hold"]);self.assertFalse(self.calls)
        self.queue.control({"id":c["id"],"action":"resume"})
        self.queue.pause_queue({"paused":True});self.queue.tick();self.assertFalse(self.calls)
        self.queue.pause_queue({"paused":False});self.queue.tick()
        finished=self.finish(c)
        self.assertEqual(finished["status"],"success")
        self.assertEqual(self.store.get(KIND,a["id"])["status"],"queued")
        self.assertEqual(self.store.get(KIND,b["id"])["status"],"queued")

    def test_operator_guard_stops_when_desktop_locks_or_policy_changes(self):
        from patyhub.engine import Cancelled
        self.configure(computer=True)
        j=self.enqueue("computer")
        self.queue.desktop_probe=lambda:True
        self.queue._change(j["id"],"dispatching",operator_id="operator-fixture")
        cancel=threading.Event();self.engine.operator.active["operator-fixture"]=cancel
        try:
            self.queue.guard_operator("operator-fixture")
            self.assertFalse(cancel.is_set())
            self.queue.desktop_probe=lambda:False
            with self.assertRaises(Cancelled):self.queue.guard_operator("operator-fixture")
            self.assertTrue(cancel.is_set())
            self.queue.desktop_probe=lambda:True;cancel.clear()
            self.store.set_secret(self.pid,"changed")
            with self.assertRaises(Cancelled):self.queue.guard_operator("operator-fixture")
            self.assertTrue(cancel.is_set())
        finally:self.engine.operator.active.pop("operator-fixture",None)
    def test_real_queued_operator_rechecks_desktop_after_model_call(self):
        self.configure(computer=True);self.queue.desktop_probe=lambda:True
        actions=[]
        class Session:
            def __init__(self,scope,cancel):pass
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def observe(self):return {"mode":"computer","active":None}
            def act(self,action):actions.append(action);return {"ok":True,"observation":{}}
        self.engine.operator.computer_factory=Session
        def operator_caller(*args):
            self.entered.set()
            self.release.wait(3)
            return json.dumps({"action":"done","result":"Concluído"})
        self.engine.caller=operator_caller
        self.release.clear()
        job=self.queue.enqueue({"kind":"computer","objective":"Verifique a configuração do aplicativo de exemplo"})
        try:
            self.queue.tick();self.assertTrue(self.entered.wait(2))
            # No queue polling between the loss of desktop and model return.
            self.queue.desktop_probe=lambda:False;self.release.set()
            end=time.monotonic()+3
            while self.engine.operator.active and time.monotonic()<end:time.sleep(.01)
            self.assertFalse(self.engine.operator.active)
            self.queue.tick()
            self.assertEqual(self.store.get(KIND,job["id"])["status"],"cancelled")
            self.assertFalse(actions)
        finally:self.release.set()
    def test_failed_executor_evidence_is_failure_not_interrupted(self):
        self.configure()
        j=self.enqueue("mission")
        c=self.engine.chat.create("fixture")
        op=self.store.create("operator",{"chat_id":c,"status":"failed","error":"Erro confirmado","events":[],"result":""})
        self.queue._change(j["id"],"running",operator_id=op["id"])
        self.queue._finish_from_evidence(self.store.get(KIND,j["id"]),fallback="interrupted")
        self.assertEqual(self.store.get(KIND,j["id"])["status"],"failed")
    def test_interruption_and_round_answer_do_not_report_old_success(self):
        self.configure();j=self.enqueue();self.queue.tick();finished=self.finish(j)
        self.assertEqual(finished["status"],"success")
        mid=finished["mission_id"]
        self.store.modify("mission",mid,lambda m:m.update(status="interrompida",round_event_start=len(m["events"]),round_action_ids=[m["actions"][0]["id"]]))
        self.store.modify("mission",mid,lambda m:m["actions"][0].update(status="incerta"))
        self.store.event(mid,"system","Nova rodada interrompida")
        # This fixture is a second tracked round, with an interrupted action.
        self.queue._change(j["id"],"running",mission_round_start=self.store.get("mission",mid)["round_event_start"])
        self.queue._finish_from_evidence(self.store.get(KIND,j["id"]),fallback="interrupted")
        view=self.queue._public_job(self.store.get(KIND,j["id"]))
        self.assertEqual(view["status"],"interrupted")
        self.assertEqual(view["result"],"")
        self.assertNotIn("Relatório final simulado",str(view.get("evidence",[])))

    def test_terminal_queue_and_receipt_survive_actual_mission_rerun(self):
        from patyhub.remote_dashboard import _task_receipt
        self.configure();j=self.enqueue();self.queue.tick();finished=self.finish(j)
        self.assertEqual(finished["status"],"success")
        original=self.store.get(KIND,j["id"])
        receipt=_task_receipt(self.store,original,"queue")
        self.assertEqual(receipt["artifacts"][0]["name"],"evidencia.txt")
        mid=finished["mission_id"]
        def new_caller(p,key,system,prompt,cancel):
            if "diretor/coordenador" in system:return json.dumps({"mensagem":"Novo plano","tarefas":[]})
            if "especialista" in system:return "Novo relatório"
            return json.dumps({"mensagem":"Nova rodada","acoes":[{"tipo":"criar","caminho":"outro.txt","conteudo":"Outro arquivo"}]})
        self.engine.caller=new_caller
        prep=self.engine.mission_prepare(mid)
        approved=[{k:r[k] for k in ("id","url","model","adapter")} for r in prep["providers"]]
        self.engine.start(mid,"Criar outro arquivo",True,approved)
        new=self.finish(j)
        self.assertTrue((Path(self.store.get("mission",mid)["workspace"])/"outro.txt").is_file())
        self.assertEqual(new["result"],finished["result"])
        self.assertEqual(new["evidence"],finished["evidence"])
        self.assertEqual(_task_receipt(self.store,self.store.get(KIND,j["id"]),"queue"),receipt)
        legacy=dict(original);legacy.pop("terminal_receipt",None);legacy.pop("terminal_evidence",None);legacy.pop("mission_round_start",None)
        self.assertEqual(_task_receipt(self.store,legacy,"queue"),{})
        self.assertNotIn("Nova rodada",str(self.queue._public_job(legacy)))

    def test_recover_never_replays_dispatched(self):
        self.configure();a=self.enqueue();b=self.enqueue()
        self.queue._change(a["id"],"dispatching","Crash marker")
        again=AutonomyService(self.engine,autostart=False)
        self.assertEqual(self.store.get(KIND,a["id"])["status"],"interrupted")
        self.assertEqual(self.store.get(KIND,b["id"])["status"],"queued")
        self.assertFalse(self.calls)
        again.shutdown()

    def test_workspace_and_provider_snapshot_revocation_guard(self):
        self.configure();a=self.enqueue();self.release.clear();self.queue.tick()
        self.assertTrue(self.entered.wait(2))
        m=self.store.get(KIND,a["id"])["mission_id"]
        self.engine.consent.save({"enabled":False,"approved_providers":[{"id":self.pid}]})
        from patyhub.engine import Cancelled
        with self.assertRaises(Cancelled):self.queue.guard(m)
        self.assertTrue(self.engine.active[m].cancel.is_set())
        self.release.set();self.finish(a)

    def test_revocation_during_preview_never_executes_effect(self):
        from patyhub import actions
        self.configure();job=self.enqueue()
        preview_entered,preview_release=threading.Event(),threading.Event()
        original=actions.preview_action
        def pause_preview(*args,**kwargs):
            preview_entered.set()
            if not preview_release.wait(3):raise RuntimeError("test preview timeout")
            return original(*args,**kwargs)
        try:
            with patch("patyhub.engine.action_tools.preview_action",side_effect=pause_preview),patch("patyhub.engine.action_tools.execute_action", wraps=actions.execute_action) as effect:
                self.queue.tick();self.assertTrue(preview_entered.wait(2))
                self.queue.configure({"approve":True,"enabled":False})
                preview_release.set();finished=self.finish(job)
                self.assertFalse(effect.called)
                mid=finished["mission_id"]
                m=self.store.get("mission",mid)
                self.assertFalse((Path(m["workspace"])/"evidencia.txt").exists())
                self.assertEqual(m["actions"][0]["status"],"pendente")
                self.assertEqual(m["status"],"cancelada")
                self.assertEqual(finished["status"],"cancelled")
        finally:preview_release.set()

    def test_worker_shutdown_does_not_dispatch_held_or_pending(self):
        self.configure();a=self.enqueue()
        self.queue.control({"id":a["id"],"action":"pause"})
        self.queue.start()
        self.queue.shutdown()
        self.assertFalse(self.queue.thread.is_alive())
        self.assertFalse(self.calls)
        self.queue.tick()
        self.assertEqual(self.store.get(KIND,a["id"])["status"],"queued")

    def test_queue_bound(self):
        self.configure()
        for _ in range(MAX_PENDING):self.enqueue()
        with self.assertRaises(EngineError):self.enqueue()

    def test_real_http_owner_entrypoint(self):
        from urllib.request import Request,urlopen,ProxyHandler,build_opener
        from urllib.error import HTTPError
        from patyhub.server import HubServer
        server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        client=build_opener(ProxyHandler({}))
        def req(path,data=None,auth=True):
            headers={"X-Paty-Token":server.token} if auth else {}
            body=json.dumps(data).encode() if data is not None else None
            if body is not None:headers["Content-Type"]="application/json"
            with client.open(Request(server.origin+path,data=body,headers=headers),timeout=4) as r:
                return json.load(r)
        try:
            with self.assertRaises(HTTPError) as error:req("/api/autonomy/configuration",auth=False)
            self.assertEqual(error.exception.code,403)
            config=req("/api/autonomy/configuration")
            req("/api/consent/providers",{"enabled":True,"approved_providers":config["route_confirmation"]})
            req("/api/autonomy/configure",{"approve":True,"enabled":True,"approved_providers":config["route_confirmation"]})
            j=req("/api/autonomy/enqueue",{"objective":"Criar arquivo de teste","kind":"mission","request_id":"http-123456"})
            self.queue.tick();self.finish(j)
            self.assertEqual(req("/api/autonomy")["jobs"][0]["status"],"success")
            with client.open(server.origin+"/autonomy.js",timeout=4) as r:self.assertIn(b"patyAutonomy",r.read())
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)

    def test_workstation_preferences_optional(self):
        with self.assertRaises(EngineError):self.queue.workstation({"approve":False,"keep_awake":True,"start_at_login":True})
        if __import__("os").name!="nt":
            with self.assertRaises(EngineError):self.queue.workstation({"approve":True,"keep_awake":True,"start_at_login":False})
            self.assertFalse(self.queue.workstation({"approve":True,"keep_awake":False,"start_at_login":False})["start_at_login"])

if __name__=="__main__":unittest.main()
