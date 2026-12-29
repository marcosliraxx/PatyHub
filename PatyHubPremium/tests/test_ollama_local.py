import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from patyhub.providers import list_models,call_provider,ProviderError
from patyhub.engine import Engine,EngineError
from patyhub.store import Store

class OllamaLocalTest(unittest.TestCase):
    cfg={"name":"Ollama","url":"http://localhost:11434/v1","adapter":"openai","catalogue_id":"ollama","model":"llama3.2:1b","model_mode":"auto","model_policy":"free_first"}
    def test_local_listing_and_inference_never_send_key(self):
        calls=[]
        def response(req,timeout,cancel):
            calls.append(req)
            if req.get_method()=="GET":
                return {"data":[{"id":"llama3.2:1b"},{"id":"gemma:cloud"},{"id":"remote-alias","remote_host":"ollama.com"}]}
            return {"choices":[{"message":{"content":"OK"},"finish_reason":"stop"}]}
        with patch("patyhub.providers._read_response",side_effect=response):
            rows=list_models(self.cfg,"accidentally-supplied-key")
            self.assertEqual([m["id"] for m in rows],["llama3.2:1b"])
            self.assertEqual(call_provider(self.cfg,"accidentally-supplied-key","say","ok"),"OK")
        self.assertEqual(calls[0].full_url,"http://localhost:11434/v1/models")
        self.assertEqual(calls[1].full_url,"http://localhost:11434/v1/chat/completions")
        self.assertTrue(all(not req.get_header("Authorization") for req in calls))
    def test_no_server_actionable(self):
        with patch("patyhub.providers._read_response",side_effect=ProviderError("offline",retryable=True,kind="transport")):
            with self.assertRaisesRegex(ProviderError,"Instale pelo site oficial"):
                list_models(self.cfg,"")
    def test_empty_models_actionable(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine=Engine(Store(Path(tmp)/"data"))
            with patch("patyhub.providers.list_models",return_value=[]):
                with self.assertRaisesRegex(EngineError,"ollama pull llama3.2:1b"):
                    engine.provider_discover(self.cfg)
    def test_cloud_alias_explicit_rejected(self):
        with patch("patyhub.providers._read_response") as request:
            with self.assertRaises(ProviderError):call_provider({**self.cfg,"model":"gemma:cloud"},"","sys","prompt")
            request.assert_not_called()
if __name__=="__main__":unittest.main()
