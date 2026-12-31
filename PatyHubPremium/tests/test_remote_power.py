"""Strict remote power protocol tests. The Windows adapter is never executed."""
import json, tempfile, time, threading, types, unittest
from unittest.mock import Mock, patch
from patyhub.hosted_mobile import HostedMobile, RemoteError
from patyhub.remote_power import RemotePower, WindowsPower
from patyhub.store import Store
from patyhub.storage.audit_trail import timeline

class PowerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=types.SimpleNamespace(store=Store(self.tmp.name), lock=threading.RLock(), closing=False,
                                         active={}, autonomy=Mock())
        self.engine.autonomy.status.return_value={"policy":{},"jobs":[]}
        self.relay=HostedMobile(self.engine,request=lambda *a:{"ok":True},seal=lambda t:t,unseal=lambda t:t,start=False)
        self.gen="b"*32
        self.relay._write({"id":"hosted-mobile","mode":"account","enabled":True,"sealed":"a"*43,
                           "generation":self.gen,"jobs":{}})
        self.relay.connected=self.relay.licensed=self.relay.identity_confirmed=True;self.relay.last=time.monotonic()
        self.adapter=Mock()
        self.adapter.supported.return_value=True
        self.adapter.run.return_value=True
        self.relay.remote_power=RemotePower(self.relay,self.adapter,lambda:1000)
        self.rid="c"*32
    def tearDown(self):
        self.relay.close();self.tmp.cleanup()
    def opt(self,on=True):
        self.relay.configure({"action":"remote_power","enabled":on,"confirmed":True})
        rec=self.relay._record()
        self.relay._record_portal_ack(rec,{"policy_ack":{"chat":False,"history":False,"update":False,"settings":False,"power":on}}, {})
        return rec
    def cmd(self,rec,op="lock",expiry=1008,rid=None,**payload):
        return {"id":rid or self.rid,"kind":"power","generation":self.gen,
                "objective":json.dumps({"operation":op,"revision":rec.get("power_revision"),"expires":expiry,**payload})}
    def run_cmd(self,**kwargs):
        rec=self.relay._record()
        return self.relay._process(rec,self.cmd(rec,**kwargs))
    def test_default_and_explicit_grant(self):
        rec=self.relay._record()
        self.assertFalse(self.relay.remote_power.saved(rec))
        self.assertFalse(self.run_cmd()["accepted"])
        self.assertNotIn("power_sync",self.relay._snapshot(rec))
        with self.assertRaises(RemoteError):self.relay.configure({"action":"remote_power","enabled":True})
        self.opt()
        self.assertTrue(self.relay.settings()["remote_power_saved"])
        self.assertTrue(self.relay.settings()["portal_permissions"]["power"])
        self.assertFalse(self.relay.settings()["remote_work_saved"])
        self.assertEqual(self.relay._snapshot(self.relay._record())["power_sync"]["busy"],False)
        self.adapter.run.assert_not_called()
    def test_exact_actions_and_idempotency(self):
        self.opt()
        for n,op in enumerate(("lock","shutdown","restart")):
            rid=str(n)*32
            a=self.run_cmd(op=op,rid=rid)
            b=self.run_cmd(op=op,rid=rid)
            self.assertEqual(a,b);self.assertTrue(a["accepted"]);self.assertEqual(a["kind"],"power")
            self.assertRegex(a["message"],"não foi verificad[oa]")
        self.assertEqual([c.args for c in self.adapter.run.call_args_list],[("lock",),("shutdown",),("restart",)])
        self.assertEqual(sum(r["decision"]=="REQUESTED" for r in timeline(self.engine.store)),3)
    def test_expired_bad_payload_stale_grant_generation(self):
        rec=self.opt();old=self.cmd(rec)
        for kw in ({"op":"cmd"},{"expiry":1000},{"expiry":1013},{"payload":"evil"},{"op":"unlock"}):
            self.assertFalse(self.run_cmd(**kw)["accepted"])
        self.assertIsNone(self.relay._process(rec,{**old,"generation":"d"*32}))
        self.opt(False);self.assertFalse(self.relay._process(self.relay._record(),old)["accepted"])
        self.opt();self.assertFalse(self.relay._process(self.relay._record(),old)["accepted"])
        self.adapter.run.assert_not_called()
    def test_busy_and_failed_os_receipt(self):
        self.opt()
        self.engine.active={"mission":object()}
        self.assertFalse(self.run_cmd(op="shutdown")["accepted"])
        self.engine.active={}
        self.engine.autonomy.status.return_value={"jobs":[{"status":"queued"}]}
        self.assertFalse(self.run_cmd(op="restart")["accepted"])
        self.engine.autonomy.status.return_value={"jobs":[]}
        self.engine.github_update=types.SimpleNamespace(active=True,busy_extra=lambda:False,lock=threading.RLock())
        self.assertFalse(self.run_cmd(op="restart")["accepted"])
        self.engine.github_update.active=False
        self.adapter.run.assert_not_called()
        self.adapter.run.return_value=False
        a=self.run_cmd(op="restart");self.assertFalse(a["accepted"])
        self.assertEqual(a,self.run_cmd(op="restart"));self.adapter.run.assert_called_once_with("restart")
    def test_crash_marker_never_replays(self):
        self.opt()
        self.adapter.run.side_effect=SystemExit("simulated only")
        with self.assertRaises(SystemExit):self.run_cmd(op="shutdown")
        self.adapter.run.side_effect=None
        a=self.run_cmd(op="shutdown")
        self.assertFalse(a["accepted"]);self.adapter.run.assert_called_once()
    def test_requires_server_ack(self):
        self.opt();self.relay._portal_ack=None
        self.assertFalse(self.run_cmd()["accepted"]);self.adapter.run.assert_not_called()

class WindowsAdapterTests(unittest.TestCase):
    def test_fixed_native_arguments_never_force_or_schedule(self):
        kernel=Mock()
        def sysdir(buf,size):
            buf.value=r"C:\Windows\System32";return len(buf.value)
        kernel.GetSystemDirectoryW.side_effect=sysdir
        with patch("patyhub.remote_power.os",types.SimpleNamespace(name="nt")), \
             patch("patyhub.remote_power.ctypes.WinDLL",return_value=kernel,create=True), \
             patch("patyhub.remote_power.subprocess.run",return_value=types.SimpleNamespace(returncode=0)) as run:
            self.assertTrue(WindowsPower.run("shutdown"))
            self.assertEqual(run.call_args.args[0][1:],["/s","/t","0"])
            self.assertFalse(run.call_args.kwargs["shell"])
            self.assertTrue(WindowsPower.run("restart"))
            self.assertEqual(run.call_args.args[0][1:],["/r","/t","0"])
            self.assertFalse(WindowsPower.run("arbitrary"))
            self.assertEqual(run.call_count,2)

if __name__=="__main__":unittest.main()
