"""Provider routing regression tests; synthetic inference only."""
import tempfile, threading, time, unittest, json
from pathlib import Path
from patyhub.engine import Engine,EngineError
from patyhub.store import Store
from patyhub.providers import ProviderError

class FailoverTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"data")
        self.calls=[]
        self.error=ProviderError("rate",retryable=True,kind="rate_limit")
        def call(p,key,system,prompt,cancel):
            self.calls.append((p["name"],key,system,prompt))
            if p["name"]=="Primary":raise self.error
            if "diretor/coordenador" in system:return json.dumps({"mensagem":"plan","tarefas":[]})
            return json.dumps({"mensagem":"ok","acoes":[]})
        self.e=Engine(self.store,caller=call)
        self.a=self.e.provider_save({"name":"Primary","url":"http://127.0.0.1:1234/v1","model":"p","adapter":"openai","secret":"key-a"})
        self.b=self.e.provider_save({"name":"Backup","url":"http://127.0.0.1:1235/v1","model":"b","adapter":"openai","secret":"key-b"})
        for a in self.store.all("agent"):
            self.e.agent_save({**a,"enabled":False})
        self.m=self.e.mission_create({"title":"Fallback","provider_id":self.a,"fallback_provider_ids":[self.b]})
        self.approved=[{k:p.get(k) for k in ("id","url","model","adapter")} for p in self.store.all("provider") if p["id"] in {self.a,self.b}]
    def tearDown(self):self.e.shutdown();self.temp.cleanup()
    def wait(self):
        deadline=time.monotonic()+5
        while self.m in self.e.active and time.monotonic()<deadline:time.sleep(.02)
        return self.store.get("mission",self.m)
    def test_authorized_fallback_preserves_payload_and_key(self):
        self.e.start(self.m,"work",True,self.approved)
        result=self.wait();self.assertEqual(result["status"],"concluida",result["events"])
        self.assertEqual([x[0] for x in self.calls],["Primary","Backup","Backup"])
        self.assertEqual(self.calls[0][2:],self.calls[1][2:])
        self.assertEqual([x[1] for x in self.calls],["key-a","key-b","key-b"])
    def test_missing_approval_prevents_any_request(self):
        with self.assertRaises(EngineError):self.e.start(self.m,"work",True,[])
        self.assertEqual(self.calls,[])
    def test_config_change_requires_fresh_approval(self):
        p=self.store.get("provider",self.b)
        self.e.provider_save({**p,"model":"different"})
        with self.assertRaises(EngineError):self.e.start(self.m,"work",True,self.approved)
        self.assertEqual(self.calls,[])
    def test_permanent_error_does_not_fallback(self):
        self.error=ProviderError("bad request")
        self.e.start(self.m,"work",True,self.approved)
        self.assertEqual(self.wait()["status"],"falhou")
        self.assertEqual(len(self.calls),1)
    def test_legacy_mission_default_preserves_document(self):
        self.store.modify("mission",self.m,lambda m:m.pop("fallback_provider_ids"))
        self.assertEqual(self.e.mission_detail(self.m)["fallback_provider_ids"],[])
        self.assertEqual(self.store.get("mission",self.m)["title"],"Fallback")

if __name__=="__main__":unittest.main()
