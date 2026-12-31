"""Actual engine workflow with synthetic native Ollama HTTP responses."""
import io,json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub import ollama_setup as setup
from patyhub.providers import ProviderError

class NativeMissionTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.e=Engine(Store(self.t.name),caller=self.cloud)
        self.local=self.e.provider_save({"name":"Local fixture","url":"http://127.0.0.1:11434/v1","adapter":"openai","model":"qwen3.5:2b","model_mode":"manual","secret":""})
        self.e.store.modify("provider",self.local,lambda p:p.update(connection_tested_at="2026-12-30",connection_tested_model=p["model"],model_cost="free"))
        self.remote=self.e.provider_save({"name":"Cloud fixture","url":"https://mock.invalid/v1","adapter":"openai","model":"dummy","model_mode":"manual","secret":"synthetic"})
        self.cloud_calls=[];self.bodies=[];self.release=threading.Event();self.release.set();self.entered=threading.Event()
    def cloud(self,*args):
        self.cloud_calls.append(args);raise AssertionError("Unexpected online route")
    def tearDown(self):
        self.release.set();self.e.shutdown();self.t.cleanup()
    def response(self,path,*,data=None,timeout=1):
        self.assertEqual(path,"/api/chat")
        self.bodies.append(data);self.entered.set();self.release.wait(3)
        sys=data["messages"][0]["content"]
        if "diretor/coordenador" in sys:
            answer=json.dumps({"mensagem":"Plano","tarefas":[{"nome":"Redator","papel":"Produção de arquivo texto","objetivo":"Criar relatório"}]})
        elif "especialista" in sys:answer="Informe curto"
        else:answer=json.dumps({"mensagem":"Arquivo proposto","acoes":[{"tipo":"criar","caminho":"teste.txt","conteudo":"sintético"}]})
        return io.BytesIO((json.dumps({"model":data["model"],"message":{"content":answer},"done":True,"done_reason":"stop"})+"\n").encode())
    def begin(self,objective):
        q=self.e.mission_quick_prepare(objective);self.assertEqual(q["providers"][0]["id"],self.local)
        mid=q["id"];self.e.start(mid,objective,True,[{k:p[k] for k in ("id","url","model","adapter")} for p in q["providers"]])
        return mid
    def wait(self,mid):
        until=time.monotonic()+4
        while mid in self.e.active and time.monotonic()<until:time.sleep(.01)
        self.assertNotIn(mid,self.e.active)
        return self.e.store.get("mission",mid)
    def test_native_stage_budgets_and_verified_workspace_file(self):
        with patch.object(setup,"installed_models",return_value=[{"id":"qwen3.5:2b","size":1000000}]),patch.object(setup,"_open",side_effect=self.response):
            m=self.wait(self.begin("Crie um arquivo texto de teste"))
        self.assertEqual(m["status"],"concluida",m["events"])
        self.assertEqual((Path(m["workspace"])/"teste.txt").read_text(),"sintético")
        self.assertFalse(self.cloud_calls)
        self.assertEqual([b["options"]["num_predict"] for b in self.bodies],[384,900,2048])
        self.assertEqual([b.get("format") for b in self.bodies],["json",None,"json"])
        self.assertTrue(all(b["stream"] is True and b["think"] is False for b in self.bodies))
    def test_vba_explicitly_unsupported_does_not_create_placeholder(self):
        with patch.object(setup,"_open",side_effect=AssertionError("No inference expected")):
            m=self.wait(self.begin("Crie um sistema completo para controle financeiro em Excel VBA e coloque na minha área de trabalho"))
        self.assertEqual(m["status"],"falhou")
        self.assertFalse(list(Path(m["workspace"]).iterdir()))
        self.assertFalse(self.cloud_calls)
        self.assertIn("VBA",str(m["events"]))
    def test_local_timeout_does_not_send_to_online(self):
        with patch.object(setup,"installed_models",return_value=[{"id":"qwen3.5:2b","size":1000000}]),patch.object(setup,"_open",side_effect=TimeoutError):
            m=self.wait(self.begin("Crie um arquivo texto"))
        self.assertEqual(m["status"],"falhou")
        self.assertFalse(self.cloud_calls)
        self.assertFalse(m["runs"])
        self.assertIn("Tempo limite",str(m["events"]))
    def test_transient_local_inference_retries_same_model_once(self):
        seen=[]
        def flaky(path,*,data=None,timeout=1):
            seen.append(data["model"])
            if len(seen)==1:raise TimeoutError()
            return self.response(path,data=data,timeout=timeout)
        with patch.object(setup,"installed_models",return_value=[{"id":"qwen3.5:2b","size":1000000}]),patch.object(setup,"_open",side_effect=flaky):
            m=self.wait(self.begin("Crie um arquivo texto"))
        self.assertEqual(m["status"],"concluida",m["events"])
        self.assertEqual(seen,["qwen3.5:2b"]*4)
        self.assertFalse(self.cloud_calls)
        self.assertEqual(len(m["changed"]),1)
    def test_cancel_discards_native_result(self):
        self.release.clear()
        with patch.object(setup,"installed_models",return_value=[{"id":"qwen3.5:2b","size":1000000}]),patch.object(setup,"_open",side_effect=self.response):
            mid=self.begin("Crie um arquivo texto")
            self.assertTrue(self.entered.wait(2));self.e.cancel(mid);self.release.set();m=self.wait(mid)
        self.assertEqual(m["status"],"cancelada");self.assertFalse(m["actions"]);self.assertFalse(self.cloud_calls)
    def test_binary_text_impostor_rejected(self):
        from patyhub.engine import EngineError
        for name in ("arquivo.xlsx","teste.xlsm","relatorio.pdf","texto.docx"):
            with self.assertRaises(EngineError):self.e._new_action({"tipo":"criar","caminho":name,"conteudo":"Não é binário"})

if __name__=="__main__":unittest.main()
