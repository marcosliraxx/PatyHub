"""Real loopback native API fixture and regression cases; no live model benchmark."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,threading,time,tempfile,unittest
from unittest.mock import patch
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub import ollama_setup as setup
from patyhub.chat import ChatError,_local_messages,_behavior_preferences,_greeting_reply,_plain_greeting,LOCAL_TOTAL_BYTES
from patyhub.providers import ProviderError

MODELS=[{"name":setup.MODEL,"size":1300000000},{"name":setup.PREFERRED_MODEL,"size":1800000000}]

class LocalChatQualityTests(unittest.TestCase):
    def setUp(self):
        self.calls=[];self.models=list(MODELS);self.fail_model=None;self.response_model=None
        test=self
        class H(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def response(self,body,code=200):
                data=body if isinstance(body,bytes) else json.dumps(body).encode()
                self.send_response(code);self.send_header("Content-Type","application/x-ndjson")
                self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
            def do_GET(self):
                test.calls.append((self.path,self.headers.get("Authorization"),None))
                if self.path=="/api/version":self.response({"version":"0.6.0"})
                elif self.path=="/api/tags":self.response({"models":test.models})
                else:self.response({},404)
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.calls.append((self.path,self.headers.get("Authorization"),body))
                if self.path!="/api/chat":self.response({},404);return
                if body["model"]==test.fail_model:self.response({"error":"local fixture"},400);return
                if body["options"]["num_predict"]==24:
                    self.response({"model":body["model"],"message":{"role":"assistant","content":"OK"},"done":True})
                else:
                    model=test.response_model or body["model"]
                    self.response(b"\n".join(json.dumps(r).encode() for r in [
                        {"model":model,"message":{"role":"assistant","thinking":"Raciocínio oculto","content":""},"done":False},
                        {"model":model,"message":{"role":"assistant","content":"Olá! "},"done":False},
                        {"model":model,"message":{"role":"assistant","content":"Como posso ajudar?"},"done":True}])+b"\n")
        try:self.s=ThreadingHTTPServer(("127.0.0.1",11434),H)
        except OSError:self.skipTest("porta local já ocupada")
        threading.Thread(target=self.s.serve_forever,daemon=True).start()
        self.tmp=tempfile.TemporaryDirectory();self.e=Engine(Store(self.tmp.name));self.e.account_access_required=True
        self.e.account_access=lambda:True
        self.env=patch.dict("os.environ",{"PATY_EGRESS_SOCKET":""});self.env.start()
    def tearDown(self):
        self.e.shutdown();self.tmp.cleanup();self.s.shutdown();self.s.server_close();self.env.stop()
    def wait_job(self,jid):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            state=self.e.ollama.job_status(jid)
            if state["status"]!="running":return state
            time.sleep(.015)
        self.fail("job did not finish")
    def wait_chat(self,cid,jid):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            state=self.e.chat.status(cid,jid)
            if state["status"]!="running":return state
            time.sleep(.015)
        self.fail("chat did not finish")
    def legacy(self):
        p=next(p for p in self.e.store.all("provider") if p["name"]=="Ollama local")
        return self.e.store.modify("provider",p["id"],lambda row:row.update(
            model=setup.MODEL,model_mode="manual",catalogue_id="ollama",connection_tested_at="prior",
            connection_tested_model=setup.MODEL,consent_revision="old-revision"))
    def send(self,cid,text,brain="local"):
        p=self.e.chat.prepare(cid,text,brain)
        self.assertTrue(p["local_only"]);self.assertEqual(len(p["providers"]),1)
        route=[{k:r[k] for k in ("id","url","model","adapter")} for r in p["providers"]]
        jid=self.e.chat.send({"id":cid,"text":text,"consent_key":p["consent_key"],"approved_providers":route,"local_only":True})
        return self.wait_chat(cid,jid)
    def posts(self):
        return [body for path,auth,body in self.calls if path=="/api/chat"]
    def test_upgrade_preserves_legacy_and_uses_qwen_real_loopback(self):
        old=self.legacy()
        with patch.object(setup,"pull_model") as pull:
            bootstrap=self.e.ollama.auto_prepare();self.wait_job(bootstrap["job_id"]);pull.assert_not_called()
        self.assertEqual(self.e.store.get("provider",old["id"]),old)
        self.assertEqual(self.e.ollama.status()["selected_model"],setup.PREFERRED_MODEL)
        self.assertEqual([p["model"] for p in self.e._ready_auto_providers()],[setup.MODEL])
        self.assertEqual({p["model"] for p in self.e._ready_auto_providers(include_chat_only=True)},{setup.PREFERRED_MODEL,setup.MODEL})
        hello=self.e.chat.create();before=len(self.posts());instant=self.e.chat.instant(hello,"oi");self.assertTrue(instant["handled"]);self.assertEqual(len(self.posts()),before);self.assertIn("Tudo bem",instant["message"]["text"]);self.assertEqual(len(self.e.chat.detail(hello)["messages"]),2)
        cid=self.e.chat.create();result=self.send(cid,"oi","auto")
        self.assertEqual(result["status"],"success",result);self.assertEqual(result["message"]["model"],setup.PREFERRED_MODEL)
        self.assertEqual(result["message"]["text"],"Olá! Como posso ajudar?")
        self.assertNotIn("Raciocínio oculto",result["message"]["text"])
        post=self.posts()[-1];self.assertEqual(post["messages"][-1],{"role":"user","content":"oi"})
        self.assertEqual(post["options"]["num_ctx"],4096);self.assertEqual(post["options"]["num_predict"],768)
        self.assertFalse(post["think"]);self.assertTrue(all(auth is None for _,auth,_ in self.calls))
        # Actual user/assistant history roles, not JSON encoded into one message.
        self.send(cid,"Qual o seu nome?")
        messages=self.posts()[-1]["messages"]
        self.assertEqual([m["role"] for m in messages],["system","user","assistant","user"])
        self.assertEqual(messages[1]["content"],"oi")

    def test_explicit_selection_validates_and_keeps_manual_records(self):
        old=self.legacy()
        with patch.object(setup,"pull_model") as pull:
            ready=self.wait_job(self.e.ollama.start(True,model=setup.PREFERRED_MODEL))
            self.assertEqual(ready["status"],"success",ready)
            self.assertEqual(self.e.ollama.status()["preferred_model"],setup.PREFERRED_MODEL)
            now=self.wait_job(self.e.ollama.start(True,model=setup.MODEL))
            self.assertEqual(now["status"],"success",now)
            pull.assert_not_called()
        self.assertEqual(self.e.store.get("provider",old["id"]),old)
        p=self.e.chat.prepare(self.e.chat.create(),"oi","local")
        self.assertEqual(p["providers"][0]["model"],setup.MODEL)
        self.assertEqual(self.e.ollama.status()["selected_model"],setup.MODEL)

    def test_greeting_does_not_recite_profile_or_intercept_tasks(self):
        prefs='Trate o usuário preferencialmente por Papasito.\nExemplos de tratamento:\n- "Um texto enorme de exemplo que nunca deve virar uma resposta pronta."\n\n4. Outras orientações\nResponda com clareza.'
        p={"unified_instructions":prefs,"instructions":prefs}
        self.assertEqual(_greeting_reply("Oi",p),"Oi, Papasito! Tudo bem por aí?")
        self.assertEqual(_greeting_reply("Olá, Paty!",{}),"Oi! Tudo bem por aí?")
        self.assertIsNone(_plain_greeting("Oi, qual a capital do Pará?"))
        self.assertIsNone(_plain_greeting("Tudo bem. Continue o que estava fazendo"))
        self.assertNotIn("texto enorme",_behavior_preferences(prefs))
        self.assertIn("Responda com clareza",_behavior_preferences(prefs))
        self.assertIn("Use tu",_behavior_preferences('Exemplos:\n- "Frase de exemplo"\n\n- Use tu.'))
        self.assertNotIn("Papasito",_greeting_reply("Oi",{"unified_instructions":'Exemplos:\n"Trate o usuário por Papasito"'}))
        self.assertIn("Tudo certo",_greeting_reply("Oi, tudo bem?",{}))
        from patyhub.instant_answers import answer
        with patch("patyhub.assistant_telemetry.snapshot",return_value={"cpu_percent":10,"ram_available_bytes":2*1073741824,"ram_bytes":8*1073741824}):
            self.assertEqual(answer("status do sistema",self.tmp.name),"CPU: 10,0%; RAM livre: 2,0 de 8,0 GB.")
        prompt=_local_messages(p,[],"Como faço um projeto?")[0]["content"]
        self.assertNotIn("texto enorme",prompt)
        self.assertIn("nunca copie na resposta",prompt)
        self.assertIn("Responda com clareza",prompt)
    def test_conversation_style_and_relevant_authorized_preferences(self):
        profile={"instructions":"Fale em português de forma leve. "+("x"*9000)+"\n[trecho relacionado] Preferência astronômica: planetas.\n[trecho final] Use tu.",
                 "memorias_autorizadas":["x"*1000,"Gosta de astronomia e planetas."]}
        prompt=_local_messages(profile,[],"Converse sobre astronomia")
        system=prompt[0]["content"]
        self.assertIn("sem tom de atendimento",system)
        self.assertIn("Preferência astronômica",system)
        self.assertIn("Use tu",system)
        self.assertIn("Gosta de astronomia",system)
        self.assertLessEqual(sum(len(m["content"].encode()) for m in prompt),LOCAL_TOTAL_BYTES)
    def test_quality_model_requires_explicit_download_and_reports_compatible_ready(self):
        self.legacy()
        from unittest.mock import patch
        with patch.object(setup,"pull_model") as pull:
            disabled=self.wait_job(self.e.ollama.start(True,model=setup.QUALITY_MODEL))
            self.assertEqual(disabled["status"],"failed")
            pull.assert_not_called()
            self.models.append({"name":setup.QUALITY_MODEL,"size":3500000000})
            enabled=self.wait_job(self.e.ollama.start(True,model=setup.QUALITY_MODEL))
            self.assertEqual(enabled["status"],"success",enabled)
            pull.assert_not_called()
        self.assertEqual(self.e.ollama.status()["selected_model"],setup.QUALITY_MODEL)
        reply=self.send(self.e.chat.create(),"Explique como funciona o computador.")
        self.assertEqual(reply["status"],"success",reply)
        self.assertTrue(self.posts()[-1]["model"]==setup.QUALITY_MODEL and self.posts()[-1]["think"] is False)
        # Exact tag alone is not enough: materialized size must still be valid.
        self.models[-1]["size"]=setup.AUTO_MAX_SIZE+1
        self.assertFalse(self.e.ollama.status()["native_ready"])

    def test_no_parallel_local_inference_while_model_is_busy(self):
        self.legacy()
        cid=self.e.chat.create()
        p=self.e.chat.prepare(cid,"Olá, explique", "local")
        route=[{k:r[k] for k in ("id","url","model","adapter")} for r in p["providers"]]
        self.e.chat.local_workers=1
        with self.assertRaisesRegex(ChatError,"Outra resposta local"):
            self.e.chat.send({"id":cid,"text":"Olá, explique","consent_key":p["consent_key"],"approved_providers":route,"local_only":True})
        self.assertEqual(self.posts(),[])
        self.e.chat.local_workers=0
        self.assertEqual(self.send(cid,"Olá, explique")["status"],"success")

    def test_uninstalled_or_remote_model_never_sends_prompt(self):
        old=self.legacy()
        self.models=[{"name":setup.MODEL,"size":1300000000,"remote_host":"https://example.invalid"}]
        result=self.send(self.e.chat.create(),"oi")
        self.assertEqual(result["status"],"failed",result);self.assertEqual(self.posts(),[])
        self.assertIn("não está mais instalado",result["error"])
        with patch.object(setup,"pull_model") as pull:
            select=self.wait_job(self.e.ollama.start(True,True,model=setup.PREFERRED_MODEL))
            self.assertEqual(select["status"],"failed");pull.assert_not_called()
        with self.assertRaises(ValueError):self.e.ollama.start(True,model="model:cloud")
        self.assertEqual(self.e.store.get("provider",old["id"]),old)

    def test_model_error_and_wrong_identity_never_fallback(self):
        self.legacy()
        bootstrap=self.e.ollama.auto_prepare();self.wait_job(bootstrap["job_id"])
        self.fail_model=setup.PREFERRED_MODEL
        result=self.send(self.e.chat.create(),"oi")
        self.assertEqual(result["status"],"failed",result)
        self.assertEqual([p["model"] for p in self.posts()],[setup.PREFERRED_MODEL]*2)
        self.fail_model=None;self.response_model="unexpected:cloud"
        result=self.send(self.e.chat.create(),"oi")
        self.assertEqual(result["status"],"failed",result)
        self.assertEqual(self.posts()[-1]["model"],setup.PREFERRED_MODEL)

    def test_custom_egress_not_used_for_local_inference(self):
        self.legacy()
        with patch.dict("os.environ",{"PATY_EGRESS_SOCKET":"some-custom-socket"}):
            result=self.send(self.e.chat.create(),"oi")
        self.assertEqual(result["status"],"failed")
        self.assertEqual(self.calls,[])

    def test_invalid_entitlement_and_model_change_before_send(self):
        self.legacy();cid=self.e.chat.create();p=self.e.chat.prepare(cid,"oi","local")
        setup.set_local_choice(self.e.store,setup.PREFERRED_MODEL)
        route=[{k:r[k] for k in ("id","url","model","adapter")} for r in p["providers"]]
        with self.assertRaises(ChatError):self.e.chat.send({"id":cid,"text":"oi","consent_key":p["consent_key"],"approved_providers":route,"local_only":True})
        self.e.account_access=lambda:False
        with self.assertRaises(ValueError):self.e.ollama.start(True,model=setup.PREFERRED_MODEL)
        self.assertEqual(self.calls,[])

class LocalContextTests(unittest.TestCase):
    def test_context_bounded_and_no_disabled_memory(self):
        profile={"instructions":"gosto de respostas diretas. "+"á"*2000,"memory_enabled":False,
                 "memory":["segredo desativado"],"memorias_autorizadas":["fato autorizado"]}
        messages=_local_messages(profile,[{"role":"user","text":"um texto "*9000}],"Olá!")
        self.assertEqual(messages[-1],{"role":"user","content":"Olá!"})
        self.assertIn("fato autorizado",messages[0]["content"])
        self.assertNotIn("segredo desativado",str(messages))
        self.assertLessEqual(sum(len(m["content"].encode("utf-8")) for m in messages),LOCAL_TOTAL_BYTES)
        self.assertEqual(_local_messages(profile,[],"á"*2000)[-1]["content"],"á"*2000)
        with self.assertRaises(ChatError):_local_messages(profile,[],"á"*13000)

if __name__=="__main__":unittest.main()
