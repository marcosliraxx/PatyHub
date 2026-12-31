"""Actual local Engine/Autonomy with authenticated synthetic portal poll."""
import hashlib,json,time,unittest,datetime as dt
import test_hosted_task_receipts as fixtures
from patyhub.hosted_work_sync import WorkMirror,build
from patyhub.hosted_mobile import RemoteError

class WorkTests(unittest.TestCase):
    setUp=fixtures.HostedTaskTests.setUp
    tearDown=fixtures.HostedTaskTests.tearDown
    send=fixtures.HostedTaskTests.send
    def entry(self,source,target,operation,rid,**extra):
        return self.send(rid,"work_control",json.dumps({"source":source,"target":target,"operation":operation,"revision":self.mobile._record().get("work_revision",""),**extra}))
    def grant(self,control=True):
        return self.mobile.configure({"action":"remote_work","enabled":True,"allow_control":control,"confirmed":True})
    def test_real_local_counts_and_heartbeat_revision(self):
        m=self.e.mission_quick_prepare("PRIVATE OBJECTIVE",title_override="Local real")["mission"]
        other=self.e.mission_quick_prepare("ANOTHER PRIVATE",title_override=r"Local C:\Users\Private\secret.txt")["mission"]
        self.e.store.create("goal",{"title":"SECRET GOAL","text":"SECRET DATA"})
        self.e.autonomy.enqueue({"kind":"mission","objective":"UNSHARED QUEUE OBJECTIVE"})
        self.mobile.tick()
        snap=next(d["snapshot"] for _,d in reversed(self.calls) if d["action"]=="poll")
        self.assertFalse(snap["policy"]["work"]);self.assertNotIn("work_sync",snap)
        self.grant(False)
        rec=self.mobile._record();snap=self.mobile._snapshot(rec)
        row=snap["work_sync"];payload=json.loads(row["payload"])
        self.assertEqual(payload["counts"]["missions"],2)
        self.assertEqual(payload["counts"]["agents"],len(self.store.all("agent")))
        self.assertEqual(payload["counts"]["queued"],1)
        self.assertEqual(payload["summary"]["goals"],1)
        self.assertNotIn("PRIVATE OBJECTIVE",row["payload"])
        self.assertNotIn("SECRET GOAL",row["payload"]);self.assertNotIn("secret.txt",row["payload"])
        self.assertNotIn("UNSHARED QUEUE OBJECTIVE",row["payload"])
        self.assertTrue(all(not r["controls"] for r in payload["missions"]))
        self.mobile.work_mirror.ack(rec["generation"],row,{"work_ack":row["digest"]})
        self.assertNotIn("payload",self.mobile._snapshot(rec)["work_sync"])
        self.e.store.modify("mission",m["id"],lambda r:r.update(title="Alterado"))
        self.assertIn("payload",self.mobile._snapshot(rec)["work_sync"])
    def test_explicit_controls_schedule_draft_start_template(self):
        self.grant(True)
        when=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=1)).isoformat(timespec="seconds")
        receipt=self.entry("queue","","enqueue","a"*32,kind="mission",objective="Crie uma planilha de controle financeiro",not_before=when)
        self.assertTrue(receipt["accepted"],receipt)
        self.assertEqual(self.entry("queue","","enqueue","a"*32,kind="mission",objective="Crie uma planilha de controle financeiro",not_before=when),receipt)
        data=json.loads(build(self.e,True))
        self.assertGreater(data["queue"][0]["not_before"],1_700_000_000)
        self.assertEqual(len(data["queue"]),1)
        self.assertTrue(self.entry("mission","","new","b"*32,title="Rascunho",objective="Crie uma planilha de controle financeiro")["accepted"])
        m=self.store.all("mission")[-1]
        self.assertEqual(m["status"],"rascunho");self.assertFalse(list(__import__('pathlib').Path(m["workspace"]).iterdir()))
        self.assertTrue(self.entry("mission",m["id"],"start","c"*32)["accepted"])
        end=time.monotonic()+4
        while self.e.active and time.monotonic()<end:time.sleep(.01)
        self.assertFalse(self.e.active)
        self.assertEqual(self.store.get("mission",m["id"])["status"],"concluida")
        template=self.e.autonomy.save_template({"name":"Fluxo","steps":[{"title":"Parte","kind":"mission","objective":"Crie uma planilha de controle financeiro"}]})
        self.assertTrue(self.entry("template",template["id"],"launch","d"*32,template_revision=template["revision"])["accepted"])
        self.assertFalse(self.entry("template",template["id"],"launch","e"*32,template_revision="f"*32)["accepted"])
    def test_revocation_and_offline_downgrade(self):
        state=self.grant(True);self.assertTrue(state["remote_work_control_saved"])
        old=self.mobile._record()["work_revision"]
        self.mobile.connected=False
        state=self.grant(False)
        self.assertTrue(state["remote_work_saved"]);self.assertFalse(state["remote_work_control_saved"])
        self.assertFalse(state["remote_work_control"]);self.assertNotEqual(old,self.mobile._record()["work_revision"])
        with self.assertRaises(RemoteError):self.grant(True)
        self.mobile.configure({"action":"remote_work","enabled":False,"allow_control":False,"confirmed":True})
        self.assertFalse(self.mobile.settings()["remote_work_saved"])

if __name__=="__main__":unittest.main()
