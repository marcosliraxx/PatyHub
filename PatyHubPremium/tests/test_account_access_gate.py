"""Real loopback authorization boundary; no real credentials or provider calls."""
from pathlib import Path
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from patyhub.access_gate import account_allowed,monitor
from patyhub.autonomy import AutonomyService
from patyhub.engine import Engine,EngineError
from patyhub.server import HubServer
from patyhub.store import Store

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"web"
URL="https://patyhub.digital.log.br/?view=native_authorize&request="+"a"*32


class HostedFixture:
    """Simulates only a successful, device-authenticated portal lease."""
    def __init__(self):
        self.verified=False
        self.pending=False
        self.configured=False
        self.lock=threading.RLock()
        self.calls=[]
    def access_verified(self):return self.verified
    def settings(self):
        return {"account_verified":self.verified,"configured":self.configured,
                "pending_authorization":self.pending,
                "verification_url":URL if self.pending else "",
                "account":{"name":"Private fixture name","email":"private@example.test"},
                "message":"Conta de teste aguardando confirmação.","device_token":"private fixture secret"}
    def start_browser_enrollment(self,email,name,confirmed=False):
        self.calls.append(("start",email,name,confirmed));self.pending=True
        return {"ok":True,"pending":True,"verification_url":URL,"interval":5,
                "device_token":"private fixture secret","account":{"email":"private@example.test"}}
    def poll_browser_enrollment(self):
        self.calls.append(("poll",))
        return {"ok":True,"pending":self.pending,"account_verified":self.verified,
                "verification_url":URL if self.pending else ""}
    def verify_entitlement(self):
        self.calls.append(("verify",));return self.settings()
    def configure(self,d):
        self.calls.append(("configure",d));self.pending=False;self.verified=False;self.configured=False
        return self.settings()


class AccountAccessGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=Engine(Store(Path(self.tmp.name)/"db"))
        self.hosted=HostedFixture()
        self.engine.hosted_mobile=self.hosted
        self.server=HubServer(self.engine,WEB) # production default, no injected bypass
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3)
        self.engine.shutdown();self.tmp.cleanup()
    def request(self,path,body=None,*,main=False,access=False,headers=None,origin=True):
        h={}
        if main:h["X-Paty-Token"]=self.server.token
        if access:h["X-Paty-Access"]=self.server.access_token
        if body is not None:
            h["Content-Type"]="application/json"
            if origin:h["Origin"]=self.server.origin
        if headers:h.update(headers)
        conn=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            conn.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),h)
            r=conn.getresponse();raw=r.read()
            return r.status,json.loads(raw) if "application/json" in r.getheader("Content-Type","") else raw.decode()
        finally:conn.close()

    def test_locked_shell_and_all_private_entrypoints(self):
        for path in ("/","/index.html","/memory.html","/login","/security","/access"):
            status,html=self.request(path)
            self.assertEqual(status,200,path)
            self.assertIn('name="paty-access-page"',html,path)
            self.assertIn(self.server.access_token,html)
            self.assertNotIn(self.server.token,html)
            self.assertNotIn('name="paty-token"',html)
            self.assertNotIn('type="password"',html)
            self.assertNotIn('src="/app.js"',html)
        for path in ("/api/session/status","/api/state","/api/v3","/api/chat/profile","/api/chat/1","/api/missions/1",
                     "/api/consent/providers","/api/operator/windows","/api/autonomy",
                     "/api/hosted-mobile/settings","/api/remote/settings","/api/github-update/state","/api/github-update/remote-state",
                     "/api/security/settings","/app.js","/remote-settings.js","/hub.js","/manifest.json"):
            status,data=self.request(path,main=True)
            self.assertEqual(status,403,path);self.assertTrue(data["account_required"],path)
        for path in ("/api/security/login","/api/chat/create","/api/mission/create","/api/operator/start",
                     "/api/action/execute","/api/autonomy/enqueue","/api/provider/save","/api/hosted-mobile/settings",
                     "/api/github-update/install","/api/security/configure","/api/system/uninstall"):
            status,data=self.request(path,{},main=True)
            self.assertEqual(status,403,path);self.assertTrue(data["account_required"],path)

    def test_recovery_token_origin_and_minimal_receipt(self):
        self.assertEqual(self.request("/api/access/status",main=True)[0],403)
        self.assertEqual(self.request("/api/state",access=True)[0],403)
        status,data=self.request("/api/access/status",access=True)
        self.assertEqual(status,200);self.assertFalse(data["verified"])
        self.assertNotIn("private@",json.dumps(data));self.assertNotIn("private fixture secret",json.dumps(data))
        payload={"email":"someone@example.test","device_name":"Mesa","confirmed":True}
        for headers,origin in (({"Origin":"https://wrong.test"},True),({},False),({"Host":"evil.test"},True)):
            self.assertEqual(self.request("/api/access/connect",payload,access=True,headers=headers,origin=origin)[0],403)
        self.assertEqual(self.request("/api/access/connect",{**payload,"password":"not accepted"},access=True)[0],400)
        self.assertEqual(self.hosted.calls,[])
        status,data=self.request("/api/access/connect",payload,access=True)
        self.assertEqual(status,200);self.assertEqual(data["verification_url"],URL)
        self.assertNotIn("device_token",data);self.assertNotIn("account",data)
        status,data=self.request("/api/access/status",access=True)
        self.assertEqual(data["verification_url"],URL);self.assertTrue(data["pending"])
        self.assertEqual(self.request("/api/access/poll",{},access=True)[0],200)
        self.assertEqual(self.request("/api/access/disconnect",{},access=True)[0],400)
        self.assertEqual(self.request("/api/access/disconnect",{"confirmed":True},access=True)[0],200)
        self.assertFalse(self.hosted.pending)

    def test_lock_is_live_not_just_the_initial_screen(self):
        self.hosted.verified=True
        self.assertIn(self.server.token,self.request("/")[1])
        self.assertEqual(self.request("/api/state",main=True)[0],200)
        self.assertEqual(self.request("/api/chat/create",{"title":"History remains"},main=True)[0],200)
        self.hosted.configured=True
        self.hosted.verified=False
        self.assertEqual(self.request("/api/state",main=True)[0],403)
        self.assertNotIn("History remains",self.request("/")[1])
        # A cached account or configured credential never reopens the app.
        self.assertFalse(account_allowed(self.engine))
        self.hosted.verified=True
        status,data=self.request("/api/state",main=True)
        self.assertEqual(status,200)
        self.assertEqual(data["chats"][0]["title"],"History remains")

    def test_optional_local_password_does_not_replace_online_account(self):
        self.hosted.verified=True
        status,data=self.request("/api/security/configure",{"action":"setup","username":"fixture",
                         "new_password":"private test password","confirm_password":"private test password"},main=True)
        self.assertEqual(status,200)
        self.assertEqual(self.request("/api/state",main=True)[0],401)
        self.hosted.verified=False
        self.assertEqual(self.request("/api/state",main=True)[0],403)
        self.assertEqual(self.request("/api/security/login",{"username":"fixture","password":"private test password"},main=True)[0],403)

    def test_locked_automatic_work_and_recovery_updater(self):
        self.engine.autonomy=AutonomyService(self.engine,autostart=False)
        with patch.object(self.engine.autonomy,"_policy") as policy:
            self.engine.autonomy.tick();policy.assert_not_called()
            with self.assertRaises(EngineError):
                self.engine.autonomy.enqueue({"objective":"private task"})
        with patch.object(self.server.github_update,"check",return_value={"available":False}) as updater:
            self.assertEqual(self.request("/api/access/update/check",{},access=True)[0],200)
            updater.assert_called_once()
            self.assertEqual(self.request("/api/access/update/check",{"token":"not allowed"},access=True)[0],400)
        self.assertEqual(self.request("/api/access/update/configure",{},access=True)[0],404)

    def test_monitor_calls_cancellation_on_lease_loss(self):
        self.hosted.verified=True
        stop=threading.Event()
        with patch("patyhub.access_gate.stop_unlicensed_work") as cancel:
            observed=threading.Event()
            original=self.hosted.access_verified
            def verifier():
                result=original();observed.set();return result
            self.hosted.access_verified=verifier
            t=threading.Thread(target=monitor,args=(self.engine,stop),daemon=True)
            t.start()
            try:
                self.assertTrue(observed.wait(2))
                self.hosted.verified=False
                deadline=time.monotonic()+2
                while not cancel.called and time.monotonic()<deadline:time.sleep(.03)
                cancel.assert_called_once_with(self.engine)
            finally:
                stop.set();t.join(2)


class NormalEntrypointTest(unittest.TestCase):
    def test_real_app_startup_serves_locked_surface(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);profile=base/"profile"
            env={**os.environ,"LOCALAPPDATA":str(base)}
            process=subprocess.Popen([sys.executable,str(ROOT/"app.py"),"--no-browser","--port","0","--data-dir",str(profile)],
                                       cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            try:
                record=profile/"running.json"
                deadline=time.monotonic()+15
                while not record.exists() and process.poll() is None and time.monotonic()<deadline:time.sleep(.1)
                self.assertTrue(record.exists(),"normal startup did not produce a running record")
                port=int(json.loads(record.read_text())["url"].rsplit(":",1)[1])
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                try:
                    conn.request("GET","/");reply=conn.getresponse();html=reply.read().decode()
                    self.assertEqual(reply.status,200);self.assertIn("paty-access-page",html)
                    self.assertNotIn('name="paty-token"',html)
                finally:conn.close()
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                try:
                    conn.request("GET","/api/state");reply=conn.getresponse();data=json.loads(reply.read())
                    self.assertEqual(reply.status,403);self.assertTrue(data["account_required"])
                finally:conn.close()
                stop=subprocess.run([sys.executable,str(ROOT/"app.py"),"--stop","--data-dir",str(profile)],cwd=ROOT,env=env,capture_output=True,text=True,timeout=20)
                self.assertEqual(stop.returncode,0,stop.stdout+stop.stderr)
                self.assertEqual(process.wait(10),0)
            finally:
                if process.poll() is None:
                    process.terminate()
                try:process.communicate(timeout=5)
                except subprocess.TimeoutExpired:process.kill();process.communicate()
