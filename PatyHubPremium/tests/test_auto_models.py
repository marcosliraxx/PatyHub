"""Automatic selection: simulated authenticated OpenRouter discovery, no paid calls."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from patyhub.engine import Engine, EngineError
from patyhub.store import Store
from patyhub.providers import ProviderError, model_cost, recommend_model

class AutoModelTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"data")
        self.engine=Engine(self.store)
        self.key="synthetic-openrouter-key"
        self.cfg={"name":"OpenRouter automatic","adapter":"openai","url":"https://openrouter.ai/api/v1","catalogue_id":"openrouter","model_mode":"auto","model_policy":"free_first","secret":self.key}
        self.calls=[]
        def read(req,timeout,cancel):
            self.calls.append((req.full_url,req.get_method(),req.get_header("Authorization")))
            if req.full_url.endswith("/key"):return {"data":{"is_management_key":False}}
            if req.full_url.endswith("/models"):
                return {"data":[{"id":f"vendor/paid-chat-{i}","name":f"Paid {i}","pricing":{"prompt":"0.00001","completion":"0.00002"},"supported_parameters":["tools"]} for i in range(43)]
                        + [{"id":"vendor/free-chat","name":"Free chat","pricing":{"prompt":"0","completion":"0"},"supported_parameters":["tools"]},
                           {"id":"vendor/free-alias:free","name":"Unknown tariff"}]}
            raise AssertionError("unexpected inference")
        self.mock=patch("patyhub.providers._read_response",side_effect=read);self.mock.start()
    def tearDown(self):self.mock.stop();self.tmp.cleanup()
    def test_45_models_auto_save_and_stored_key_refresh(self):
        discovered=self.engine.provider_discover(self.cfg)
        self.assertEqual(len(discovered["models"]),45)
        self.assertEqual(discovered["recommended"],"vendor/free-chat")
        self.assertEqual(discovered["recommended_cost"],"free")
        pid=self.engine.provider_save(self.cfg)
        saved=self.store.get("provider",pid)
        self.assertEqual(saved["model"],"vendor/free-chat")
        self.assertEqual(saved["model_mode"],"auto")
        refreshed=self.engine.provider_resolve(pid,refresh=True)
        self.assertEqual(refreshed["model"],saved["model"])
        self.assertTrue(all(method=="GET" and auth=="Bearer "+self.key for _,method,auth in self.calls))
    def test_old_blank_provider_resolves_before_exact_consent(self):
        pid=self.store.create("provider",{"name":"Legacy","url":self.cfg["url"],"adapter":"openai","model":"","secret_enc":"","timeout":60,"max_tokens":4096})["id"]
        self.store.set_secret(pid,self.key)
        for a in self.store.all("agent"):
            self.engine.agent_save({**a,"enabled":False})
        mid=self.engine.mission_create({"title":"Prepare","provider_id":pid})
        values=self.engine.mission_prepare(mid)["providers"]
        self.assertEqual(values[0]["model"],"vendor/free-chat")
        with self.assertRaises(EngineError):self.engine.start(mid,"work",True)
        self.assertTrue(all(method=="GET" for _,method,_ in self.calls))
    def test_manual_override_does_not_discover(self):
        pid=self.engine.provider_save({**self.cfg,"model_mode":"manual","model":"manual-model"})
        self.assertEqual(self.store.get("provider",pid)["model"],"manual-model")
        self.assertEqual(self.calls,[])
    def test_free_only_no_verified_cost(self):
        self.assertEqual(recommend_model([{"id":"fake:free"}],policy="free_only"),"")
        self.assertEqual(model_cost({"id":"fake:free"}),"unknown")
    def test_explicit_clear_no_discovery(self):
        pid=self.engine.provider_save(self.cfg)
        self.calls.clear()
        self.engine.provider_save({**self.cfg,"id":pid,"secret":"","clear_secret":True})
        self.assertFalse(self.store.public_provider(self.store.get("provider",pid))["has_secret"])
        self.assertEqual(self.calls,[])

if __name__=="__main__":unittest.main()
