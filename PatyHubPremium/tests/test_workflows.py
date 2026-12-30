"""Durable templates and workflow sequencing through the existing mission executor."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError

from patyhub.autonomy import AutonomyService, KIND, TEMPLATE_KIND, WORKFLOW_KIND, MAX_PENDING
from patyhub.engine import Engine, EngineError
from patyhub.store import Store,StoreError

class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"data")
        self.calls=[];self.review=False
        self.release=threading.Event();self.release.set()
        def caller(p,key,system,prompt,cancel):
            self.calls.append(prompt);self.release.wait(3)
            if "diretor/coordenador" in system:return json.dumps({"mensagem":"Plano","tarefas":[]})
            if "especialista" in system:return "Dados sintetizados no teste."
            actions=[{"tipo":"criar","caminho":"evidencia.txt","conteudo":"Confirmado"}]
            if self.review:actions.append({"tipo":"editar","caminho":"privado.txt","conteudo":"Mudado"})
            return json.dumps({"mensagem":"Resultado verificável do teste","acoes":actions})
        self.engine=Engine(self.store,caller=caller)
        self.pid=self.engine.provider_save({"name":"Fixture","url":"http://127.0.0.1:1234/v1","adapter":"openai",
            "model":"mock","model_mode":"manual","secret":"synthetic"})
        self.store.modify("provider",self.pid,lambda p:p.update(model_cost="free"))
        self.queue=AutonomyService(self.engine,autostart=False,desktop_probe=lambda:False)
        self.engine.autonomy=self.queue

    def tearDown(self):
        self.release.set();self.queue.shutdown();self.engine.shutdown();self.tmp.cleanup()

    def grant(self,computer=False):
        c=self.queue.configuration()
        self.engine.consent.save({"enabled":True,"approved_providers":c["route_confirmation"]})
        if computer:
            self.engine.computer_consent.save({"enabled":True,"scope":{"mode":"computer","roots":[self.tmp.name],
                "allow_apps":True,"allow_browser":False},"approved_providers":c["route_confirmation"]})
        c=self.queue.configuration()
        self.queue.configure({"approve":True,"enabled":True,"approved_providers":c["route_confirmation"],
                              "allow_computer":computer,"computer_revision":c["computer_revision"]})

    def template(self,kinds=("mission","mission")):
        return self.queue.save_template({"name":"Pesquisa e relatório",
            "steps":[{"title":"Etapa "+str(i+1),"objective":"Produzir evidência passo "+str(i+1),"kind":k} for i,k in enumerate(kinds)]})

    def launch(self,t,request_id="workflow-123456",**extra):
        return self.queue.launch_workflow({"approve":True,"id":t["id"],"revision":t["revision"],"request_id":request_id,**extra})

    def get(self,run):
        data=self.queue.workflows()
        return next(r for r in data["runs"] if r["id"]==run["id"])

    def wait_engine(self):
        deadline=time.monotonic()+5
        while self.engine.active and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(self.engine.active)

    def test_templates_not_authority_and_revision_required(self):
        t=self.template()
        self.assertEqual(self.queue.workflows()["templates"][0]["name"],"Pesquisa e relatório")
        with self.assertRaises(EngineError):self.launch(t)
        self.assertFalse(self.calls or self.store.all(KIND) or self.store.all(WORKFLOW_KIND))
        upd=self.queue.save_template({**t,"name":"Nome novo"})
        self.assertNotEqual(upd["revision"],t["revision"])
        with self.assertRaises(EngineError):self.queue.save_template(t)
        with self.assertRaises(EngineError):self.queue.delete_template(t)
        self.assertTrue(self.queue.delete_template(upd)["deleted"])

    def test_atomic_launch_idempotent_order_and_actual_file_work(self):
        self.grant();t=self.template();run=self.launch(t)
        self.assertEqual(self.launch(t)["id"],run["id"])
        self.assertEqual(len(self.store.all(KIND)),2)
        self.assertEqual(run["total"],2)
        self.release.clear()
        self.queue.tick()
        jobs=[self.store.get(KIND,x["id"]) for x in run["steps"]]
        self.assertEqual(jobs[0]["status"],"running")
        self.assertEqual(jobs[1]["status"],"queued")
        self.assertEqual(jobs[1]["depends_on"],jobs[0]["id"])
        self.queue.tick()
        self.assertIsNone(self.store.get(KIND,jobs[1]["id"])["mission_id"])
        self.release.set();self.wait_engine()
        self.queue.tick();self.wait_engine();self.queue.tick()
        self.assertEqual(self.get(run)["status"],"success")
        paths=[]
        for x in run["steps"]:
            j=self.store.get(KIND,x["id"]);m=self.store.get("mission",j["mission_id"])
            path=Path(m["workspace"])/"evidencia.txt";paths.append(path)
            self.assertEqual(path.read_text(),"Confirmado")
        self.assertNotEqual(paths[0],paths[1])
        self.queue.delete_template(t)
        self.assertEqual(self.get(run)["completed"],2)
        self.assertEqual(self.launch(t)["id"],run["id"],"retry is idempotent even if source template removed")

    def test_failed_or_review_stops_all_remaining_steps_when_paused(self):
        self.grant();self.review=True;t=self.template(("mission","mission","mission"));run=self.launch(t)
        self.queue.tick();self.wait_engine();self.queue.pause_queue({"paused":True});self.queue.tick()
        statuses=[self.store.get(KIND,x["id"])["status"] for x in run["steps"]]
        self.assertEqual(statuses,["review","blocked","blocked"])
        self.assertEqual(self.get(run)["status"],"review")
        for x in run["steps"][1:]:self.assertIsNone(self.store.get(KIND,x["id"])["mission_id"])

    def test_locked_desktop_is_not_bypassed_by_successor(self):
        self.grant(computer=True);run=self.launch(self.template(("computer","mission")))
        self.queue.tick()
        j=[self.store.get(KIND,x["id"]) for x in run["steps"]]
        self.assertIn("desktop",j[0]["progress"])
        self.assertEqual(j[1]["progress"],"Aguardando etapa anterior")
        self.assertFalse(self.calls)
        # Independent work can still begin in second plan despite locked workflow.
        standalone=self.queue.enqueue({"objective":"Tarefa independente","kind":"mission"})
        self.queue.tick();self.wait_engine();self.queue.tick()
        self.assertEqual(self.store.get(KIND,standalone["id"])["status"],"success")

    def test_capacity_all_or_nothing_and_atomic_rollback(self):
        self.grant();t=self.template()
        for _ in range(MAX_PENDING-1):self.queue.enqueue({"objective":"Aguardando","kind":"mission"})
        with self.assertRaises(EngineError):self.launch(t)
        self.assertFalse(self.store.all(WORKFLOW_KIND));self.assertEqual(len(self.store.all(KIND)),MAX_PENDING-1)
        # Deleting queued test jobs deliberately; launch should have space now.
        for j in self.store.all(KIND):self.store.delete(KIND,j["id"])
        original=self.store._insert
        created=0
        def fail(conn,kind,doc):
            nonlocal created
            if kind==KIND:
                created+=1
                if created==2:raise StoreError("Falha de gravação simulada")
            return original(conn,kind,doc)
        with patch.object(self.store,"_insert",side_effect=fail):
            with self.assertRaises(StoreError):self.launch(t)
        self.assertFalse(self.store.all(KIND) or self.store.all(WORKFLOW_KIND))

    def test_schedule_and_cancel_workflow(self):
        self.grant();t=self.template()
        future=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat()
        run=self.launch(t,not_before=future)
        self.queue.tick();self.assertFalse(self.calls)
        self.assertEqual(self.queue.status()["scheduled"],2)
        with self.assertRaises(EngineError):self.queue.cancel_workflow({"id":run["id"]})
        self.queue.cancel_workflow({"id":run["id"],"approve":True})
        self.queue.tick()
        self.assertEqual(self.get(run)["status"],"cancelled")
        self.assertFalse(self.calls)

    def test_policy_change_and_recovery_do_not_replay(self):
        self.grant();run=self.launch(self.template())
        self.queue._change(run["steps"][0]["id"],"dispatching","Simulate crash before dispatch")
        again=AutonomyService(self.engine,autostart=False,desktop_probe=lambda:False)
        again.tick()
        self.assertEqual([self.store.get(KIND,x["id"])["status"] for x in run["steps"]],["interrupted","blocked"])
        self.assertFalse(self.calls)
        again.shutdown()
        another=self.launch(self.template(),request_id="workflow-654321")
        self.queue.configure({"enabled":False,"approve":True})
        self.queue.tick()
        self.assertEqual([self.store.get(KIND,x["id"])["status"] for x in another["steps"]],["blocked","blocked"])
        self.assertFalse(self.calls)

    def test_running_workflow_pause_resume_and_cancel(self):
        self.grant();run=self.launch(self.template())
        first=run["steps"][0]["id"];second=run["steps"][1]["id"]
        self.release.clear();self.queue.tick()
        deadline=time.monotonic()+3
        while not self.calls and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(self.calls)
        self.queue.control({"id":first,"action":"pause"})
        self.assertEqual(self.get(run)["status"],"paused")
        self.queue.tick();self.assertIsNone(self.store.get(KIND,second)["mission_id"])
        self.queue.control({"id":first,"action":"resume"})
        self.assertEqual(self.get(run)["status"],"running")
        self.queue.cancel_workflow({"approve":True,"id":run["id"]})
        self.release.set();self.wait_engine();self.queue.tick()
        self.assertEqual(self.get(run)["status"],"cancelled")
        self.assertEqual(self.store.get(KIND,second)["status"],"cancelled")
        mid=self.store.get(KIND,first)["mission_id"];m=self.store.get("mission",mid)
        self.assertFalse((Path(m["workspace"])/"evidencia.txt").exists())

    def test_owner_http_routes_require_token_and_css_is_served(self):
        from patyhub.server import HubServer
        self.grant()
        server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        client=build_opener(ProxyHandler({}))
        def req(path,data=None,auth=True,origin=None):
            headers={"X-Paty-Token":server.token} if auth else {}
            if origin:headers["Origin"]=origin
            body=json.dumps(data).encode() if data is not None else None
            if body is not None:headers["Content-Type"]="application/json"
            with client.open(Request(server.origin+path,data=body,headers=headers),timeout=4) as r:
                return json.load(r)
        try:
            with self.assertRaises(HTTPError) as err:req("/api/autonomy/workflows",auth=False)
            self.assertEqual(err.exception.code,403)
            with self.assertRaises(HTTPError) as err:req("/api/autonomy/template/save",{},origin="https://untrusted.example")
            self.assertEqual(err.exception.code,403)
            t=req("/api/autonomy/template/save",{"name":"HTTP workflow","steps":[{"title":"Teste","objective":"Criar evidência","kind":"mission"}]})
            run=req("/api/autonomy/workflow/launch",{"approve":True,"id":t["id"],"revision":t["revision"],"request_id":"workflow-http-123"})
            self.assertEqual(run["total"],1)
            self.queue.tick();self.wait_engine();self.queue.tick()
            self.assertEqual(req("/api/autonomy/workflows")["runs"][0]["status"],"success")
            self.assertEqual(req("/api/autonomy")["counts"]["success"],1)
            with client.open(server.origin+"/workflows.css",timeout=4) as r:self.assertIn(b"workflow-metric",r.read())
            with client.open(server.origin+"/autonomy.js",timeout=4) as r:self.assertIn(b"workflow/launch",r.read())
            self.assertNotIn("consent_token",json.dumps(req("/api/autonomy/workflows")))
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)

    def test_history_pruning_never_removes_needed_predecessors(self):
        self.grant();t=self.template()
        a=self.launch(t,request_id="workflow-old")
        b=self.launch(t,request_id="workflow-pending")
        for x in a["steps"]:self.queue._change(x["id"],"success","Fixture done")
        self.queue._change(b["steps"][0]["id"],"success","Fixture first done")
        with patch("patyhub.autonomy.MAX_WORKFLOW_HISTORY",1),patch("patyhub.autonomy.MAX_HISTORY",1):
            self.launch(t,request_id="workflow-new")
            self.queue.enqueue({"objective":"Standalone","kind":"mission"})
        with self.assertRaises(StoreError):self.store.get(WORKFLOW_KIND,a["id"])
        self.assertEqual(self.store.get(KIND,b["steps"][0]["id"])["status"],"success")
        self.assertEqual(self.store.get(KIND,b["steps"][1]["id"])["status"],"queued")

if __name__=="__main__":unittest.main()
