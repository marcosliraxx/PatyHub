"""Exercise the real loopback server; never download or infer in these tests."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.server import HubServer
from patyhub.access_gate import stop_unlicensed_work

class ResourceHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.valid=False
        self.engine=Engine(Store(Path(self.tmp.name)/"profile"))
        self.server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:self.valid)
        self.t=threading.Thread(target=self.server.serve_forever,daemon=True);self.t.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close()
        self.t.join(2);self.engine.shutdown();self.tmp.cleanup()
    def req(self,path,d=None,token=True,origin=True):
        headers={}
        if token:headers["X-Paty-Token"]=self.server.token
        if d is not None:
            headers["Content-Type"]="application/json"
            if origin:headers["Origin"]=self.server.origin
        con=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=8)
        try:
            con.request("GET" if d is None else "POST",path,None if d is None else json.dumps(d),headers)
            resp=con.getresponse();b=resp.read();return resp.status,json.loads(b) if "json" in resp.getheader("Content-Type","") else b.decode()
        finally:con.close()
    def test_new_features_require_verified_account_and_csrf(self):
        for path in ("/api/assistant/telemetry","/api/resources/status","/api/resources/progress","/api/vision/routes","/api/local-voice/status","/resource-center.js","/local-voice.js","/vision.js"):
            status,body=self.req(path);self.assertEqual(status,403,path);self.assertTrue(body["account_required"])
        for p in ("/api/resources/start","/api/resources/cancel","/api/local-voice/transcribe","/api/local-voice/synthesize","/api/local-voice/cancel","/api/vision/prepare","/api/vision/analyze","/api/vision/cancel"):
            self.assertEqual(self.req(p,{})[0],403,p)
        self.valid=True
        for p in ("/api/assistant/telemetry","/api/resources/status","/api/resources/progress","/api/vision/routes","/api/local-voice/status"):
            self.assertEqual(self.req(p,token=False)[0],403,p)
        for p in ("/api/resources/start","/api/resources/cancel","/api/local-voice/transcribe","/api/local-voice/synthesize","/api/local-voice/cancel","/api/vision/prepare","/api/vision/analyze","/api/vision/cancel"):
            self.assertEqual(self.req(p,{},origin=False)[0],403,p)
    def test_authenticated_ui_and_status_no_implicit_install(self):
        self.valid=True
        with patch.object(self.engine.ollama,"status",return_value={"state":"not_installed","can_install":True,"installed":False}):
            status,d=self.req("/api/resources/status")
            self.assertEqual(status,200);self.assertEqual({x["id"] for x in d["resources"]},{"ollama","faster-whisper","vision","kokoro"})
            self.assertIn("cpu",d["hardware"]);self.assertIsNone(d["job"])
            self.assertEqual(self.req("/api/resources/start",{"id":"vision","approve":False})[0],400)
        with patch.object(self.engine.ollama,"status") as expensive:
            status,d=self.req("/api/resources/progress");self.assertEqual(status,200);self.assertFalse(d["busy"]);self.assertIsNone(d["job"])
            expensive.assert_not_called()
        status,metrics=self.req("/api/assistant/telemetry");self.assertEqual(status,200);self.assertIn("ram_bytes",metrics);self.assertIn("cpu_percent",metrics)
        status,voice=self.req("/api/local-voice/status");self.assertEqual(status,200);self.assertFalse(voice["speech_ready"])
        self.assertEqual(self.req("/api/local-voice/synthesize",{"job_id":"a"*32,"text":"Oi","rate":1})[0],400)
        self.assertEqual(self.req("/api/resources/start",{"id":"kokoro","approve":False})[0],400)
        self.assertEqual(self.req("/api/vision/routes")[0],200)
        status,s=self.req("/")
        self.assertEqual(status,200);self.assertIn('/resource-center.js',s);self.assertIn('/vision.js',s);self.assertIn('/local-voice.js',s)
        for path in ("/resource-center.js","/resource-center.css","/local-voice.js","/vision.js","/vision.css"):
            self.assertEqual(self.req(path)[0],200,path)
    def test_revocation_cancels_all_new_services(self):
        with patch.object(self.engine.resources,"cancel_all") as r,patch.object(self.engine.vision,"cancel_all") as v,patch.object(self.engine.local_voice,"cancel_all") as a:
            stop_unlicensed_work(self.engine)
            r.assert_called_once();v.assert_called_once();a.assert_called_once()
