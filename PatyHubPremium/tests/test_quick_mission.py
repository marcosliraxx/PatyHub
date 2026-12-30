"""One-field workspace, ranked routing, explicit consent, Gemini async GET/POST."""
import tempfile, unittest, json, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from patyhub.store import Store
from patyhub.engine import Engine,EngineError
from patyhub.providers import list_models

class QuickMission(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"data")
        self.calls=[]
        def caller(p,key,system,prompt,cancel):
            self.calls.append((p["id"],key,prompt))
            if "diretor/coordenador" in system:
                return json.dumps({"mensagem":"plano","tarefas":[]})
            if "especialista" in system:return "relatório"
            return json.dumps({"mensagem":"pronto","acoes":[{"tipo":"criar","caminho":"teste.txt","conteudo":"ok"}]})
        self.engine=Engine(self.store,caller=caller)
        self.p=self.engine.provider_save({"name":"Tested free","url":"https://mock.invalid/v1","adapter":"openai","model":"mock-free","secret":"a","model_mode":"manual"})
        self.q=self.engine.provider_save({"name":"Configured paid","url":"https://other.invalid/v1","adapter":"openai","model":"mock-paid","secret":"b","model_mode":"manual"})
        self.store.modify("provider",self.p,lambda p:p.update(connection_tested_at="2026-12-28",connection_tested_model="mock-free",model_cost="free"))
        self.store.modify("provider",self.q,lambda p:p.update(model_cost="paid"))
    def tearDown(self):self.engine.shutdown();self.tmp.cleanup()
    def test_objective_auto_isolated_and_exact_roster(self):
        # A disabled placeholder assigned to an enabled legacy specialist is not injected into auto roster.
        placeholder=self.store.all("provider")[0]["id"]
        a=self.store.all("agent")[0]
        self.engine.agent_save({**a,"provider_id":placeholder,"enabled":True})
        one=self.engine.mission_quick_prepare("Faça um arquivo de teste")
        two=self.engine.mission_quick_prepare("Faça um arquivo de teste")
        m=one["mission"]
        self.assertNotEqual(m["workspace"],two["mission"]["workspace"])
        self.assertTrue(m["workspace_isolated"] and m["auto_routing"])
        self.assertTrue(m["permissions"]["auto_create"] and m["permissions"]["auto_read"])
        self.assertEqual(Path(m["workspace"]).parent,Path(self.store.directory)/"Workspaces")
        self.assertEqual([p["id"] for p in one["providers"]],[self.p,self.q])
        with self.assertRaises(EngineError):self.engine.start(m["id"],m["objective"],True,[])
        self.assertFalse(self.calls)
        consent=[{k:p[k] for k in ("id","url","model","adapter")} for p in one["providers"]]
        self.engine.start(m["id"],m["objective"],True,consent)
        deadline=time.monotonic()+5
        while m["id"] in self.engine.active and time.monotonic()<deadline:time.sleep(.02)
        self.assertEqual(self.store.get("mission",m["id"])["status"],"concluida")
        self.assertEqual((Path(m["workspace"])/"teste.txt").read_text(),"ok")
        self.assertTrue(all(call[0]==self.p and call[1]=="a" for call in self.calls))
    def test_key_change_requires_fresh_prepare(self):
        q=self.engine.mission_quick_prepare("Test")
        consent=[{k:p[k] for k in ("id","url","model","adapter")} for p in q["providers"]]
        old=self.store.get("provider",self.p)
        self.engine.provider_save({**old,"secret":"changed"})
        with self.assertRaises(EngineError):
            self.engine.start(q["id"],"Test",True,consent)
        self.assertFalse(self.calls)
    def test_quick_prepare_http_entry(self):
        from patyhub.server import HubServer
        from urllib.request import Request,urlopen
        server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",0,account_verifier=lambda:True)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            req=Request(server.origin+"/api/mission/quick_prepare",data=json.dumps({"objective":"Criar teste HTTP"}).encode(),headers={"X-Paty-Token":server.token,"Content-Type":"application/json"})
            with urlopen(req,timeout=5) as res:
                body=json.loads(res.read())
            self.assertTrue(body["ok"])
            self.assertTrue(body["mission"]["workspace_isolated"])
            self.assertEqual(body["providers"][0]["id"],self.p)
            self.assertFalse(self.calls)
        finally:
            server.shutdown();server.server_close()
    def test_legacy_mode_and_advanced_workspace_reset(self):
        old=self.store.mission_new("Old",str(self.store.directory),self.p)
        self.assertFalse(self.engine.mission_detail(old["id"])["auto_routing"])
        q=self.engine.mission_quick_prepare("Test")
        other=Path(self.tmp.name)/"outside";other.mkdir()
        self.engine.mission_settings({"id":q["id"],"workspace":str(other),"auto_routing":False})
        m=self.engine.mission_detail(q["id"])
        self.assertFalse(m["workspace_isolated"] or m["auto_routing"])
        self.assertFalse(m["permissions"]["auto_read"] or m["permissions"]["auto_create"])

class GeminiTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=Engine(Store(Path(self.tmp.name)/"data"))
        self.received=[];self.release=threading.Event();self.release.set()
        outer=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def send(self,obj):
                data=json.dumps(obj).encode();self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
            def do_GET(self):
                outer.received.append((self.path,self.headers.get("x-goog-api-key"),None))
                self.send({"models":[{"name":"models/gemini-test","supportedGenerationMethods":["generateContent"]}]})
            def do_POST(self):
                data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.received.append((self.path,self.headers.get("x-goog-api-key"),data))
                outer.release.wait(3)
                try:self.send({"candidates":[{"content":{"parts":[{"text":"OK"}]},"finishReason":"STOP"}]})
                except OSError:pass
        self.http=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=self.http.serve_forever,daemon=True).start()
        self.cfg={"name":"Gemini test","url":f"http://127.0.0.1:{self.http.server_port}/v1beta","adapter":"gemini","secret":"fake-key","model_mode":"auto","model_policy":"free_first","approve_test":True,"timeout":5}
    def tearDown(self):
        self.release.set();self.http.shutdown();self.http.server_close();self.tmp.cleanup()
    def wait(self,id):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            result=self.engine.provider_test_status(id)
            if result["status"]!="running":return result
            time.sleep(.03)
        self.fail("Async test stayed running")
    def test_native_gemini_discovery_and_inference(self):
        jid=self.engine.provider_test_start(self.cfg)
        result=self.wait(jid)
        self.assertEqual(result["status"],"success",result)
        self.assertEqual(result["result"]["model"],"gemini-test")
        self.assertEqual(self.received[0][0],"/v1beta/models")
        self.assertTrue(all(row[1]=="fake-key" for row in self.received))
        self.assertIn("contents",self.received[-1][2])
        self.assertIn("generationConfig",self.received[-1][2])
    def test_hanging_gemini_timeout_discards_receipt(self):
        self.release.clear()
        jid=self.engine.provider_test_start(self.cfg)
        deadline=time.monotonic()+2
        while len(self.received)<2 and time.monotonic()<deadline:time.sleep(.02)
        self.assertTrue(len(self.received)>=2)
        self.engine._test_jobs[jid]["deadline"]=time.monotonic()-1
        result=self.engine.provider_test_status(jid)
        self.assertEqual(result["status"],"timeout")
        self.release.set();time.sleep(.1)
        self.assertEqual(self.engine.provider_test_status(jid)["status"],"timeout")
        self.assertFalse(self.engine._test_tokens)
    def test_cancel_returns_immediately(self):
        self.release.clear()
        jid=self.engine.provider_test_start(self.cfg)
        result=self.engine.provider_test_status(jid,cancel=True)
        self.assertEqual(result["status"],"cancelled")
        self.release.set();time.sleep(.1)
        self.assertEqual(self.engine.provider_test_status(jid)["status"],"cancelled")
if __name__=="__main__":unittest.main()
