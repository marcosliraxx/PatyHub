import json,tempfile,threading,time,unittest
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.server import HubServer
from patyhub.chat import _reply

class Session:
    def __init__(self,scope,cancel):
        self.scope=scope;self.cancel=cancel;self.actions=[];self.closed=False
    def __enter__(self):return self
    def __exit__(self,*args):self.closed=True
    def observe(self):return {"mode":"notepad","text":"blank","controls":[{"id":"c1","kind":"editor","label":"Editor"}]}
    def act(self,action):
        if self.cancel.is_set():raise RuntimeError("cancel")
        self.actions.append(action)
        return {"ok":True,"observation":{"mode":"notepad","text":action.get("text",""),"controls":[]}}

class OperatorTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name);self.sessions=[];self.calls=[]
        p=self.store.create("provider",{"name":"mock","url":"http://127.0.0.1:1234/v1","adapter":"openai","model":"mock","model_cost":"free","timeout":15,"max_tokens":200})
        self.store.set_secret(p["id"],"test-synthetic-key");self.pid=p["id"]
        self.release=threading.Event();self.release.set()
        def caller(p,key,system,prompt,cancel):
            self.calls.append((p,key,system,json.loads(prompt)));self.release.wait(2)
            if len(self.calls)==1:return json.dumps({"action":"type","control_id":"c1","text":"hello"})
            return json.dumps({"action":"done","result":"Texto observado."})
        self.engine=Engine(self.store,caller=caller)
        def factory(scope,cancel):
            s=Session(scope,cancel);self.sessions.append(s);return s
        self.engine.operator.factory=factory
        self.server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:True)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.cid=self.req("/api/chat/create",{})["id"]
    def tearDown(self):
        self.release.set();self.engine.shutdown();self.server.shutdown();self.server.server_close()
        deadline=time.monotonic()+2
        while self.engine.operator.active and time.monotonic()<deadline:time.sleep(.01)
        self.tmp.cleanup()
    def req(self,path,data=None,code=200):
        h={"X-Paty-Token":self.server.token}
        if data is not None:h["Content-Type"]="application/json"
        try:
            with urlopen(Request(self.server.origin+path,headers=h,data=json.dumps(data,ensure_ascii=False).encode() if data is not None else None),timeout=5) as r:
                self.assertEqual(r.status,code);return json.load(r)
        except HTTPError as e:self.assertEqual(e.code,code,e.read());return {}
    def prep(self):
        p=self.req("/api/operator/prepare",{"chat_id":self.cid,"objective":"Escreva hello no editor","scope":{"kind":"desktop","app":"bloco_de_notas"}})
        return {"id":p["id"],"consent_key":p["consent_key"],"approve_egress":True,"approved_providers":[{k:r[k] for k in ("id","url","model","adapter")} for r in p["providers"]]}
    def wait(self,id):
        for _ in range(100):
            d=self.req("/api/operator/"+id)
            if d["status"]!="running":return d
            time.sleep(.03)
        self.fail("operator stayed active")
    def test_real_http_prepare_consent_and_action_loop(self):
        p=self.prep();self.assertFalse(self.sessions or self.calls)
        self.req("/api/operator/start",{**p,"approve_egress":False},code=400)
        self.assertFalse(self.sessions or self.calls)
        self.req("/api/operator/start",p);d=self.wait(p["id"])
        self.assertEqual(d["status"],"success",d)
        self.assertEqual(self.sessions[0].actions,[{"action":"type","control_id":"c1","text":"hello"}])
        self.assertEqual(len(self.calls),2);self.assertEqual(self.calls[-1][3]["observation"]["text"],"hello")
        self.assertIn("1 ação",d["result"]);self.assertIn("provedor",d["result"])
        self.assertEqual(self.req("/api/chat/"+self.cid)["operators"][0]["id"],p["id"])
        self.req("/api/operator/start",p,code=400)
    def test_model_done_without_any_action_is_partial(self):
        self.engine.caller=lambda *a:json.dumps({"action":"done","result":"Já fiz tudo."})
        p=self.prep();self.req("/api/operator/start",p);d=self.wait(p["id"])
        self.assertEqual(d["status"],"partial",d)
        self.assertIn("Nenhuma ação",d["result"])
        self.assertFalse(self.sessions[0].actions)
    def test_revoked_credential_during_operator_inference_stops_effect(self):
        p=self.prep();self.release.clear();self.req("/api/operator/start",p)
        deadline=time.monotonic()+2
        while not self.calls and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(self.calls)
        self.store.set_secret(self.pid,"new-credential");self.release.set()
        d=self.wait(p["id"])
        self.assertEqual(d["status"],"cancelled",d)
        self.assertFalse(self.sessions[0].actions)
    def test_privacy_change_during_inference_discards_action(self):
        from patyhub.sandbox_runtime.browser_stream import gate
        p=self.prep();self.release.clear();self.req("/api/operator/start",p)
        deadline=time.monotonic()+2
        while not self.calls and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(self.calls)
        try:
            gate.set(True);gate.set(False);self.release.set()
            d=self.wait(p["id"])
            self.assertEqual(d["status"],"failed",d)
            self.assertFalse(self.sessions[0].actions)
        finally:gate.set(False)
    def test_changed_credential_rejected(self):
        p=self.prep();self.store.set_secret(self.pid,"changed")
        self.req("/api/operator/start",p,code=400);self.assertFalse(self.sessions or self.calls)
    def test_cancel_late_model_action_discarded(self):
        p=self.prep();self.release.clear();self.req("/api/operator/start",p)
        deadline=time.monotonic()+2
        while not self.calls and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(self.calls)
        d=self.req("/api/operator/cancel",{"id":p["id"]});self.assertEqual(d["status"],"cancelled")
        self.release.set();time.sleep(.15)
        self.assertFalse(self.sessions[0].actions)
        self.assertEqual(self.req("/api/operator/"+p["id"])["status"],"cancelled")
    def test_large_profile_persistence_and_bounded_prompt(self):
        content="😀á"*500000
        self.req("/api/chat/profile",{"instructions":content})
        self.assertEqual(self.req("/api/chat/profile")["unified_instructions"],content)
        self.assertEqual(self.req("/api/state")["assistant_profile"]["instructions"],"")
        self.assertLessEqual(len(self.engine.chat._profile_for_inference()["instructions"]),12100)
        self.assertEqual(Store(self.tmp.name).get("assistant_profile","local-profile")["instructions"],content)
    def test_malformed_envelope_no_action(self):
        for raw in ['{"message":"Olá", "plan":', 'Aqui está:\n{"message":"Olá","plan":null}']:
            r=_reply(raw);self.assertEqual(r["text"],"Olá");self.assertNotIn("plan",r)
        self.assertNotIn("{",_reply('{"message":')['text'])
if __name__=="__main__":unittest.main()
