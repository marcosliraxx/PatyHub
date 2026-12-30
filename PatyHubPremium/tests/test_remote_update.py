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
if __name__=="__main__":unittest.main()
