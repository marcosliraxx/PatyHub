"""Run actual local queue and mission against synthetic account poll/ack."""
import json,tempfile,time,unittest
from pathlib import Path
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.autonomy import AutonomyService
from patyhub.hosted_mobile import HostedMobile,RemoteError
from patyhub.remote_dashboard import _task_receipt

class HostedTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(Path(self.temp.name)/"private")
        self.e=Engine(self.store,caller=lambda *args: (_ for _ in ()).throw(AssertionError("No provider call expected")))
        self.pid=self.e.provider_save({"name":"fixture","url":"https://example.invalid/v1","model":"mock","adapter":"openai","model_mode":"manual","secret":"fixture"})
        self.e.autonomy=AutonomyService(self.e,autostart=False,desktop_probe=lambda:False)
        q=self.e.autonomy;c=q.configuration()
        self.e.consent.save({"enabled":True,"approved_providers":c["route_confirmation"]})
        c=q.configuration();q.configure({"approve":True,"enabled":True,"approved_providers":c["route_confirmation"]})
        self.calls=[];self.command=None
        def request(url,data):
            self.calls.append((url,data))
            return {"ok":True,"licensed":True,"account":{"id":123,"name":"Fixture","email":"fixture@example.org"},
                    **({"command":self.command,"policy_ack":dict(chat=False,history=False,settings=False,update=False,control=data.get("snapshot",{}).get("policy",{}).get("control",False))} if data["action"]=="poll" else {})}
        self.mobile=HostedMobile(self.e,request=request,seal=lambda s:"sealed:"+s,unseal=lambda s:s[7:],start=False)
        self.mobile.configure({"action":"enable","mode":"account","setup_key":"A"*43,"confirmed":True,"device_name":"Fixture"})
    def tearDown(self):
        self.mobile.close();self.e.autonomy.shutdown();self.e.shutdown();self.temp.cleanup()
    def send(self,rid,kind,objective,generation=None):
        self.command={"id":rid,"kind":kind,"objective":objective,"generation":generation or self.mobile._record()["generation"]}
        self.mobile.tick()
        self.command=None
        return self.calls[-1][1].get("ack")
    def control(self,rid,target,op):
        return self.send(rid,"control",json.dumps({"target":target,"operation":op,"revision":self.mobile._record().get("task_control_revision","")}))
    def test_explicit_grant_and_exact_generation_controls(self):
        self.assertFalse(self.mobile.settings()["remote_task_control_saved"])
        with self.assertRaises(RemoteError):self.mobile.configure({"action":"remote_task_control","enabled":True,"confirmed":False})
        remote="a"*32
        self.assertTrue(self.send(remote,"mission","Crie uma planilha de controle financeiro")["accepted"])
        self.assertFalse(self.control("b"*32,remote,"pause")["accepted"])
        state=self.mobile.configure({"action":"remote_task_control","enabled":True,"confirmed":True})
        self.assertTrue(state["remote_task_control_saved"] and state["remote_task_control"])
        # An otherwise-authorized private local task is outside the relay map.
        own=self.e.autonomy.enqueue({"kind":"mission","objective":"Tarefa privada"})
        self.assertFalse(self.control("c"*32,own["id"],"cancel")["accepted"])
        ack=self.control("d"*32,remote,"pause");self.assertTrue(ack["accepted"])
        self.assertEqual(self.control("d"*32,remote,"pause"),ack)
        job=self.mobile._record()["jobs"][remote]
        self.assertTrue(self.e.autonomy.store.get("autonomy_job",job)["hold"])
        self.assertTrue(self.control("e"*32,remote,"resume")["accepted"])
        self.assertFalse(self.e.autonomy.store.get("autonomy_job",job)["hold"])
        old_revision=self.mobile._record()["task_control_revision"]
        self.mobile.configure({"action":"remote_task_control","enabled":False,"confirmed":True})
        self.assertFalse(self.control("f"*32,remote,"cancel")["accepted"])
        self.mobile.configure({"action":"remote_task_control","enabled":True,"confirmed":True})
        # A stale request from an earlier grant cannot cancel after regrant.
        self.assertFalse(self.send("0"*32,"control",json.dumps({"target":remote,"operation":"cancel","revision":old_revision}))["accepted"])
        self.assertTrue(self.control("1"*32,remote,"cancel")["accepted"])
        self.assertEqual(self.e.autonomy.store.get("autonomy_job",job)["status"],"cancelled")
        self.mobile.configure({"action":"revoke"})
        self.assertFalse(self.mobile.settings()["remote_task_control_saved"])
    def test_real_file_receipt_no_other_missions_or_content(self):
        rid="a"*32
        self.assertTrue(self.send(rid,"mission","Crie uma planilha de controle financeiro")["accepted"])
        q=self.e.autonomy;q.tick()
        deadline=time.monotonic()+5
        while self.e.active and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(self.e.active);q.tick()
        self.mobile.tick()
        poll=next(d for _,d in reversed(self.calls) if d["action"]=="poll")
        row=next(x for x in poll["snapshot"]["jobs"] if x["request_id"]==rid)
        self.assertEqual(row["status"],"success")
        receipt=row["task_receipt"]
        self.assertEqual(receipt["counts"]["concluida"],1)
        self.assertEqual(receipt["artifacts"][0]["name"],"Controle Financeiro.xlsx")
        self.assertEqual(receipt["artifacts"][0]["format"],"XLSX")
        self.assertGreater(receipt["artifacts"][0]["bytes"],0)
        self.assertNotIn(str(self.store.directory),json.dumps(receipt))
        self.assertNotIn("conteudo",json.dumps(receipt))
        self.assertEqual(len(receipt["artifacts"][0]["sha256"]),64)
    def test_sanitizes_only_structurally_verified_current_round(self):
        common={"tipo":"criar","status":"concluida"}
        ev={"path":"private/final.xlsx","validated":True,"bytes":10,"format":"XLSX","sha256":"a"*64}
        value={"round_action_ids":["1","2","3","4","5"],"runs":[],"changed":["private/final.xlsx","C:/secret.xlsx","prior.xlsx"],"actions":[
            {"id":"1",**common,"caminho":"private/final.xlsx","evidence":ev|{"content":"PRIVATE"}},
            {"id":"2",**common,"caminho":"C:/secret.xlsx","evidence":ev|{"path":"C:/secret.xlsx"}},
            {"id":"3",**common,"caminho":"private/final.xlsx","evidence":ev|{"validated":False}},
            {"id":"4",**common,"caminho":"different.xlsx","evidence":ev},
            {"id":"5",**common,"caminho":"not-changed.xlsx","evidence":ev|{"path":"not-changed.xlsx"}},
            {"id":"old",**common,"caminho":"prior.xlsx","evidence":ev|{"path":"prior.xlsx"}}]}
        r=_task_receipt(self.store,value,"mission")
        self.assertEqual([a["name"] for a in r["artifacts"]],["final.xlsx"])
        self.assertNotIn("PRIVATE",repr(r));self.assertNotIn("secret.xlsx",repr(r));self.assertNotIn("prior.xlsx",repr(r))

if __name__=="__main__":unittest.main()
