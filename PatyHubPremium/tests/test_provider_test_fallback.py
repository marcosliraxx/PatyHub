import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from patyhub.engine import Engine,EngineError
from patyhub.store import Store
from patyhub.providers import ProviderError

class TestFallback(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"data")
        self.engine=Engine(self.store)
        self.config={"url":"https://openrouter.ai/api/v1","adapter":"openai","catalogue_id":"openrouter","secret":"fake-key","model_mode":"auto","model_policy":"free_first","approve_test":True}
        self.models=[
          {"id":"a-chat","pricing":{"prompt":"0","completion":"0"},"tools":True},
          {"id":"b-chat","pricing":{"prompt":"0","completion":"0"},"tools":True},
          {"id":"c-chat","pricing":{"prompt":"0","completion":"0"},"tools":True},
          {"id":"paid-chat","pricing":{"prompt":"0.01","completion":"0.02"},"tools":True}]
    def tearDown(self):self.tmp.cleanup()
    def test_rate_limit_switch_and_pin_successful_model(self):
        called=[]
        def test(p,key):
            called.append((p["model"],key))
            if p["model"]=="a-chat":raise ProviderError("rate",retryable=True,kind="rate_limit")
            return {"ok":True,"reply":"OK","model":p["model"]}
        with patch("patyhub.providers.list_models",return_value=self.models) as discover, patch("patyhub.providers.test_connection",side_effect=test):
            result=self.engine.provider_test(self.config)
            self.assertEqual(result["model"],"b-chat")
            pid=self.engine.provider_save({**self.config,"test_token":result["test_token"]})
            self.assertEqual(self.store.get("provider",pid)["model"],"b-chat")
            self.assertEqual(discover.call_count,1)
        self.assertEqual(called,[("a-chat","fake-key"),("b-chat","fake-key")])
        self.assertTrue(self.store.get("provider",pid)["name"].startswith("OpenRouter"))
    def test_free_only_all_rate_limited_never_paid(self):
        called=[]
        def fail(p,key):
            called.append(p["model"])
            raise ProviderError("rate",retryable=True,kind="rate_limit")
        with patch("patyhub.providers.list_models",return_value=self.models),patch("patyhub.providers.test_connection",side_effect=fail),self.assertRaises(EngineError):
            self.engine.provider_test({**self.config,"model_policy":"free_only"})
        self.assertEqual(called,["a-chat","b-chat","c-chat"])
    def test_confirmed_quota_does_not_retry(self):
        with patch("patyhub.providers.list_models",return_value=self.models),patch("patyhub.providers.test_connection",side_effect=ProviderError("quota",retryable=True,kind="quota")) as call,self.assertRaises(ProviderError):
            self.engine.provider_test(self.config)
        self.assertEqual(call.call_count,1)
    def test_receipt_rejects_changed_key_or_policy(self):
        with patch("patyhub.providers.list_models",return_value=self.models),patch("patyhub.providers.test_connection",return_value={"ok":True,"reply":"OK"}):
            result=self.engine.provider_test(self.config)
        for changed in [{"secret":"different"},{"model_policy":"value"},{"url":"https://different.example/v1"}]:
            with self.assertRaises(EngineError):
                self.engine.provider_save({**self.config,**changed,"test_token":result["test_token"]})
    def test_manual_model_one_attempt(self):
        with patch("patyhub.providers.test_connection",side_effect=ProviderError("rate",retryable=True,kind="rate_limit")) as call,self.assertRaises(EngineError):
            self.engine.provider_test({**self.config,"model_mode":"manual","model":"chosen"})
        self.assertEqual(call.call_count,1)

if __name__=="__main__":unittest.main()
