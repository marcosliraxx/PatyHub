import tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.hosted_mobile import HostedMobile,RemoteError

class RemoteUpdateTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.e=Engine(Store(Path(self.tmp.name)))
  self.e.autonomy=Mock();self.e.autonomy.status.return_value={"policy":{},"jobs":[]}
  self.u=Mock();self.u.lock=threading.RLock();self.u.root=Path(self.tmp.name);self.u.directory=self.u.root;self.u.active=False;self.u.busy_extra.return_value=False
  self.u.check.return_value={"available":True,"version":"4.0.17","target":"4.0.18","challenge":"secret-pinned","commit":"a"*40}
  self.u.state.return_value={"version":"4.0.17","active":True,"status":{"phase":"download","version":"4.0.18","commit":"a"*40,"progress":40,"message":"Baixando"}}
  self.e.github_update=self.u;self.e.remote_update_ready=True
  self.h=HostedMobile(self.e,request=lambda *a:{"ok":True},seal=lambda t:t,unseal=lambda t:t,start=False)
  self.g="f"*32;self.rid="b"*32
  self.rec={"id":"hosted-mobile","enabled":True,"mode":"account","generation":self.g,"jobs":{}}
  self.h._write(self.rec);self.h.licensed=self.h.identity_confirmed=self.h.connected=True;self.h.last=time.monotonic()
  self.p=patch("patyhub.remote_update.installed_root_ok",return_value=True);self.p.start()
 def tearDown(self):
  if self.h.remote_updates.worker:self.h.remote_updates.worker.join(1)
  self.h.close();self.e.shutdown();self.p.stop();self.tmp.cleanup()
 def command(self,**kw):
  return {"id":self.rid,"kind":"update","objective":"update","generation":self.g,**kw}
 def authorize(self):
  self.h.configure({"action":"remote_update","enabled":True,"confirmed":True});return self.h._record()
 def test_unapproved_invalid_and_legacy_never_update(self):
  self.assertFalse(self.h._process(self.rec,self.command())["accepted"])
  self.u.check.assert_not_called()
  with self.assertRaises(RemoteError):self.h.configure({"action":"remote_update","enabled":True})
  rec=self.authorize()
  self.assertFalse(self.h._process(rec,self.command(objective="https://evil.invalid/payload"))["accepted"])
  self.assertIsNone(self.h._process(rec,self.command(extra="shell")))
  self.assertIsNone(self.h._process(rec,self.command(generation="c"*32)))
  rec["mode"]="legacy";self.assertFalse(self.h._process(rec,self.command())["accepted"])
  self.u.check.assert_not_called()
 def test_request_idempotent_and_only_official_pinned_release(self):
  rec=self.authorize();self.assertTrue(self.h._process(rec,self.command())["accepted"])
  self.assertTrue(self.h._process(rec,self.command())["accepted"])
  self.u.check.assert_not_called() # acceptance does not run code before the acknowledgement boundary
  self.h.remote_updates.advance(rec)
  worker=self.h.remote_updates.worker
  if worker:worker.join(2)
  self.u.check.assert_called_once()
  args=self.u.install.call_args
  self.assertEqual(args.args[0],{"challenge":"secret-pinned","commit":"a"*40,"version":"4.0.18"})
  args.kwargs["authorize"]()
  rec=self.h._record();self.assertEqual(self.h._snapshot(rec)["jobs"][0]["status"],"installing")
  self.assertIn("40%",self.h._snapshot(rec)["jobs"][0]["progress"])
  self.u.state.return_value={"version":"4.0.18","active":False,"status":{"phase":"success","version":"4.0.18","commit":"a"*40}}
  self.assertEqual(self.h._snapshot(rec)["jobs"][0]["status"],"completed")
  self.assertTrue(self.h._process(rec,self.command())["accepted"]);self.h.remote_updates.advance(rec);self.u.check.assert_called_once()
 def test_revocation_blocks_gate_and_queued_work(self):
  rec=self.authorize();self.h._process(rec,self.command())
  self.h.configure({"action":"remote_update","enabled":False})
  rec=self.h._record();self.h.remote_updates.advance(rec);self.u.check.assert_not_called()
  self.assertFalse(self.h._snapshot(rec)["policy"]["update"])
  self.assertEqual(self.h._snapshot(rec)["jobs"][0]["status"],"cancelled")
 def test_closing_for_update_does_not_revoke_history(self):
  self.h.configure({"action":"remote_chat","enabled":True,"sync_history":True,"confirmed":True})
  self.e.closing=True;rec=self.h._record();snapshot=self.h._snapshot(rec);self.assertFalse(snapshot["policy"]["chat"]);self.assertTrue(snapshot["policy"]["history"]);self.e.closing=False
 def test_busy_does_not_interrupt_local_jobs(self):
  rec=self.authorize();self.h._process(rec,self.command());self.u.busy_extra.return_value=True
  self.h.remote_updates.advance(rec);self.u.check.assert_not_called()
  self.assertEqual(self.h._record()["remote_updates"][self.rid]["status"],"queued")
 def test_local_receipt_is_scoped_and_tracks_active_and_terminal_state(self):
  self.assertEqual(self.h.remote_updates.local_state(),{})
  rec=self.authorize();self.assertTrue(self.h._process(rec,self.command())["accepted"])
  state=self.h.remote_updates.local_state()
  self.assertEqual(state["status"],"queued")
  self.assertEqual(state["request_id"],self.rid)
  self.assertNotIn("challenge",state)
  self.h.remote_updates.advance(rec)
  worker=self.h.remote_updates.worker
  if worker:worker.join(2)
  self.h._snapshot(self.h._record())
  state=self.h.remote_updates.local_state()
  self.assertEqual(state["status"],"installing")
  self.assertIn("40%",state["progress"])
  self.u.state.return_value={"version":"4.0.18","active":False,"status":{"phase":"success","version":"4.0.18","commit":"a"*40}}
  self.h._snapshot(self.h._record())
  self.assertEqual(self.h.remote_updates.local_state()["status"],"completed")
  rec=self.h._record();rec["remote_updates"][self.rid]["updated"]=time.time()-121;self.h._write(rec)
  self.assertEqual(self.h.remote_updates.local_state(),{})
  rec["remote_updates"][self.rid]["updated"]=time.time();rec["generation"]="c"*32;self.h._write(rec)
  self.assertEqual(self.h.remote_updates.local_state(),{})
 def test_remote_no_op_and_missing_manifest_differ(self):
  for rid,answer,status in [(self.rid,{"available":False,"version":"4.0.21","message":"Nenhuma versão publicada mais recente."},"up_to_date"),("c"*32,{"available":False,"release_available":False,"version":"4.0.21","message":"Ainda não há uma versão publicada no canal de atualizações."},"failed")]:
   rec=self.authorize();self.u.check.return_value=answer
   self.assertTrue(self.h._process(rec,self.command(id=rid))["accepted"])
   self.h.remote_updates.advance(rec)
   worker=self.h.remote_updates.worker
   if worker:worker.join(2)
   self.assertEqual(self.h.remote_updates.local_state()["status"],status)
   self.u.install.assert_not_called()
 def test_update_error_surfaces_in_native_receipt(self):
  from patyhub.github_update import UpdateError
  rec=self.authorize()
  self.u.check.side_effect=UpdateError("Falha de conexão com GitHub.")
  self.h._process(rec,self.command());self.h.remote_updates.advance(rec)
  worker=self.h.remote_updates.worker
  if worker:worker.join(2)
  state=self.h.remote_updates.local_state()
  self.assertEqual(state["status"],"failed");self.assertEqual(state["error"],"Falha de conexão com GitHub.")
  self.u.install.assert_not_called()
 def test_native_receipt_not_exposed_without_fresh_account(self):
  rec=self.authorize();self.h._process(rec,self.command())
  self.h.connected=False
  self.assertEqual(self.h.remote_updates.local_state(),{})
  self.h.connected=True
  self.h.configure({"action":"remote_update","enabled":False})
  self.assertEqual(self.h.remote_updates.local_state()["status"],"cancelled")
 def test_authenticated_poll_ack_and_no_op_receipt_end_to_end(self):
  calls=[];rec=self.h._record();rec["sealed"]="A"*43;self.h._write(rec)
  self.e.account_access_required=True
  identity={"id":17,"name":"Cliente","email":"cliente@example.test"}
  def fake_portal(url,data):
   calls.append(data)
   if data["action"]=="poll":
    return {"ok":True,"licensed":True,"account":identity,
            "policy_ack":{"chat":False,"history":False,"update":data["snapshot"]["policy"]["update"],"settings":False},
            "command":self.command() if len([c for c in calls if c["action"]=="poll"])==1 else None}
   if data["action"]=="ack":
    self.u.check.assert_not_called() # no install or check before accepted acknowledgement
    return {"ok":True}
   raise AssertionError(data["action"])
  self.h.request=fake_portal
  self.authorize()
  self.u.check.return_value={"available":False,"version":"4.0.21","message":"Nenhuma versão publicada mais recente."}
  self.h.tick()
  worker=self.h.remote_updates.worker
  if worker:worker.join(2)
  self.assertEqual([c["action"] for c in calls],["poll","ack"])
  self.assertTrue(calls[0]["snapshot"]["policy"]["update"])
  self.assertTrue(calls[1]["ack"]["accepted"])
  self.assertEqual(self.h.remote_updates.local_state()["status"],"up_to_date")
  self.h.tick()
  self.assertEqual(calls[-1]["snapshot"]["jobs"][0]["status"],"up_to_date")
  self.assertTrue(self.h.settings()["portal_permissions"]["update"])
  self.u.install.assert_not_called()
if __name__=="__main__":unittest.main()
