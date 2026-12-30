"""Chat HTTP routes and real local mock inference; never call paid services."""
import json,tempfile,threading,time,unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from patyhub.store import Store
from patyhub.engine import Engine
from patyhub.server import HubServer

class Gateway(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self):
        super().__init__(("127.0.0.1",0),GatewayHandler)
        self.calls=[];self.release=threading.Event();self.release.set()
        self.code=200
    @property
    def url(self):return f"http://127.0.0.1:{self.server_port}/v1"
class GatewayHandler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((payload,self.headers.get("Authorization")))
        self.server.release.wait(4)
        if self.server.code!=200:
            data=b'{"error":{"code":"rate_limit_exceeded"}}'
        else:
            reply=json.dumps({"message":"Posso organizar isso.","plan":{"title":"Organizar projeto","objective":"Crie um resumo local."},"actions":[{"tipo":"criar","caminho":"outside.txt","conteudo":"no"}]})
            data=json.dumps({"choices":[{"message":{"content":reply},"finish_reason":"stop"}]}).encode()
        try:
            self.send_response(self.server.code);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
        except OSError:pass

class ChatHTTPTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="paty-chat-")
        self.base=Path(self.temp.name)
        self.store=Store(self.base/"data");self.engine=Engine(self.store)
        self.a=Gateway();self.b=Gateway()
        for g in (self.a,self.b):threading.Thread(target=g.serve_forever,daemon=True).start()
        self.pa=self.engine.provider_save({"name":"Gateway A","url":self.a.url,"model":"A","adapter":"openai","secret":"fake-key-a"})
        self.pb=self.engine.provider_save({"name":"Gateway B","url":self.b.url,"model":"B","adapter":"openai","secret":"fake-key-b"})
        self.store.modify("provider",self.pa,lambda p:p.update(connection_tested_at="2026-12-28",connection_tested_model="A",model_cost="free"))
        self.server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",0,account_verifier=lambda:True)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
    def tearDown(self):
        for g in (self.a,self.b):g.release.set()
        self.engine.shutdown()
        self.server.shutdown();self.server.server_close()
        for g in (self.a,self.b):g.shutdown();g.server_close()
        self.temp.cleanup()
    def req(self,path,data=None,code=200,token=True):
        headers={"X-Paty-Token":self.server.token} if token else {}
        body=None
        if data is not None:headers["Content-Type"]="application/json";body=json.dumps(data).encode()
        try:
            with urlopen(Request(self.server.origin+path,data=body,headers=headers),timeout=5) as response:
                self.assertEqual(response.status,code);return json.loads(response.read())
        except HTTPError as e:
            self.assertEqual(e.code,code,e.read().decode())
            return {}
    def create(self):return self.req("/api/chat/create",{})["id"]
    def prepare(self,id):
        p=self.req("/api/chat/prepare",{"id":id})
        return {"id":id,"consent_key":p["consent_key"],"approve_egress":True,
                "approved_providers":[{k:r[k] for k in ("id","url","model","adapter")} for r in p["providers"]]}
    def wait(self,id,jid):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            state=self.req("/api/chat/status",{"id":id,"job_id":jid})
            if state["status"]!="running":return state
            time.sleep(.03)
        self.fail("Chat stayed running")
    def test_chat_consent_persistence_and_inert_mission(self):
        self.req("/api/chat/profile",{"name":"Paty","tone":"Informal","instructions":"Somente dados fornecidos","preferences":"Preferência clara","memory_enabled":False,"memory":["SEGREDO-MEMORIA-DESLIGADA"]})
        other=self.create();self.store.modify("chat",other,lambda d:d["messages"].append({"id":"old","role":"user","time":"now","text":"OUTRA-CONVERSA-SENSIVEL"}))
        cid=self.create()
        approval=self.prepare(cid)
        self.assertFalse(self.a.calls or self.b.calls)
        self.req("/api/chat/send",{**approval,"text":"Organize meu projeto","approve_egress":False},code=400)
        self.assertFalse(self.a.calls)
        jid=self.req("/api/chat/send",{**approval,"text":"Organize meu projeto"})["job_id"]
        result=self.wait(cid,jid)
        self.assertEqual(result["status"],"success",result)
        self.assertEqual(len(self.a.calls),1)
        sent=json.dumps(self.a.calls[0],ensure_ascii=False)
        self.assertIn("Organize meu projeto",sent);self.assertIn("Preferência clara",sent)
        self.assertNotIn("SEGREDO-MEMORIA-DESLIGADA",sent);self.assertNotIn("OUTRA-CONVERSA-SENSIVEL",sent)
        self.assertIn("Bearer fake-key-a",sent);self.assertNotIn("fake-key-b",sent)
        self.assertEqual(self.store.all("mission"),[])
        detail=self.req("/api/chat/"+cid)
        self.assertEqual([m["role"] for m in detail["messages"]],["user","assistant"])
        self.assertNotIn("actions",detail["messages"][-1])
        plan=detail["messages"][-1]
        mission=self.req("/api/chat/mission/prepare",{"id":cid,"message_id":plan["id"]})
        self.assertEqual(mission["mission"]["status"],"rascunho")
        self.assertEqual(len(self.store.all("mission")),1)
        self.assertEqual(len(self.a.calls),1)
        self.assertEqual(self.req("/api/chat/"+cid)["messages"][-1]["mission"]["status"],"rascunho")
        fresh=Engine(Store(self.store.directory))
        self.assertEqual(fresh.chat.detail(cid)["messages"][0]["text"],"Organize meu projeto")
        self.assertEqual(fresh.chat.profile()["preferences"],"Preferência clara")
        fresh.shutdown()
    def test_stale_approval_and_profile_change(self):
        cid=self.create();approval=self.prepare(cid)
        self.req("/api/chat/profile",{"name":"Paty","memory_enabled":True,"memory":["nova"]})
        self.req("/api/chat/send",{**approval,"text":"hello"},code=400)
        self.assertFalse(self.a.calls)
        approval=self.prepare(cid)
        self.store.set_secret(self.pa,"new-key")
        self.req("/api/chat/send",{**approval,"text":"hello"},code=400)
        self.assertFalse(self.a.calls)
    def test_fallback_uses_only_approved_keys(self):
        self.a.code=429
        cid=self.create();approval=self.prepare(cid)
        jid=self.req("/api/chat/send",{**approval,"text":"hello"})["job_id"]
        done=self.wait(cid,jid)
        self.assertEqual(done["status"],"success")
        self.assertEqual([len(self.a.calls),len(self.b.calls)],[1,1])
        self.assertEqual(self.a.calls[0][1],"Bearer fake-key-a")
        self.assertEqual(self.b.calls[0][1],"Bearer fake-key-b")
        self.assertEqual(self.a.calls[0][0]["messages"],self.b.calls[0][0]["messages"])
    def test_cancel_discards_late_answer(self):
        cid=self.create();approval=self.prepare(cid)
        self.a.release.clear()
        jid=self.req("/api/chat/send",{**approval,"text":"cancel me"})["job_id"]
        deadline=time.monotonic()+2
        while not self.a.calls and time.monotonic()<deadline:time.sleep(.02)
        self.assertTrue(self.a.calls)
        self.assertEqual(self.req("/api/chat/cancel",{"id":cid,"job_id":jid})["status"],"cancelled")
        self.a.release.set();time.sleep(.15)
        self.assertEqual(len(self.req("/api/chat/"+cid)["messages"]),1)
        self.assertEqual(self.req("/api/chat/status",{"id":cid,"job_id":jid})["status"],"cancelled")
    def test_custom_workspace_only_on_explicit_plan(self):
        cid=self.create();approval=self.prepare(cid)
        jid=self.req("/api/chat/send",{**approval,"text":"new"})["job_id"]
        result=self.wait(cid,jid)
        folder=self.base/"new project"
        r=self.req("/api/chat/mission/prepare",{"id":cid,"message_id":result["message"]["id"],"workspace":str(folder)})
        self.assertTrue(folder.is_dir())
        self.assertFalse(r["mission"]["permissions"]["auto_read"])
        self.assertFalse(r["mission"]["permissions"]["auto_create"])
        self.assertFalse(r["mission"]["workspace_isolated"])
    def test_prepared_draft_not_substituted(self):
        cid=self.create()
        prepared=self.req("/api/chat/prepare",{"id":cid,"text":"original"})
        data={"id":cid,"text":"different","consent_key":prepared["consent_key"],"approve_egress":True,
              "approved_providers":[{k:p[k] for k in ("id","url","model","adapter")} for p in prepared["providers"]]}
        self.req("/api/chat/send",data,code=400)
        self.assertFalse(self.a.calls or self.b.calls)
    def test_chat_timeout_discards_late_answer(self):
        cid=self.create();approval=self.prepare(cid)
        self.a.release.clear()
        jid=self.req("/api/chat/send",{**approval,"text":"slow"})["job_id"]
        deadline=time.monotonic()+2
        while not self.a.calls and time.monotonic()<deadline:time.sleep(.02)
        self.assertTrue(self.a.calls)
        self.engine.chat.jobs[jid]["deadline"]=time.monotonic()-1
        self.assertEqual(self.req("/api/chat/status",{"id":cid,"job_id":jid})["status"],"timeout")
        self.a.release.set();time.sleep(.15)
        self.assertEqual(len(self.req("/api/chat/"+cid)["messages"]),1)
    def test_opted_in_memory_only(self):
        self.req("/api/chat/profile",{"name":"Paty","memory_enabled":True,"memory":["USER-MEMORY-ONLY"]})
        cid=self.create();approval=self.prepare(cid)
        jid=self.req("/api/chat/send",{**approval,"text":"hello"})["job_id"]
        self.assertEqual(self.wait(cid,jid)["status"],"success")
        self.assertIn("USER-MEMORY-ONLY",json.dumps(self.a.calls[0][0]))
    def test_api_token_required(self):
        self.req("/api/chat/create",{},code=403,token=False)
        self.assertFalse(self.store.all("chat"))
if __name__=="__main__":unittest.main()
