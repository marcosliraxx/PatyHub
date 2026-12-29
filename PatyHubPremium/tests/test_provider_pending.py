import tempfile,unittest
from unittest.mock import patch
from patyhub.engine import Engine,EngineError
from patyhub.store import Store
class PendingProviderTests(unittest.TestCase):
 def test_pending_draft_is_inactive_until_verified_generation(self):
  with tempfile.TemporaryDirectory() as tmp:
   s=Store(tmp);e=Engine(s)
   config={"name":"draft","url":"http://127.0.0.1:1234/v1","adapter":"openai","model":"fixture","secret":"synthetic","model_mode":"manual","model_policy":"free_first","save_pending":True}
   with patch("patyhub.engine.call_provider",side_effect=AssertionError("No inference during save")):
    pid=e.provider_save(config)
   self.assertTrue(s.get("provider",pid)["generation_pending"])
   self.assertEqual(s.secret(s.get("provider",pid)),"synthetic")
   self.assertFalse(any(p["id"]==pid for p in e._ready_auto_providers()))
   with self.assertRaises(EngineError):e._provider_snapshot(pid)
   # A normal save without a successful receipt cannot activate a pending provider.
   changed={**config,"id":pid};changed.pop("save_pending")
   e.provider_save(changed)
   self.assertTrue(s.get("provider",pid)["generation_pending"])
   # Only the actual generation-test success path creates the activation receipt.
   test={**changed,"approve_test":True}
   with patch("patyhub.providers.test_connection",return_value={"ok":True,"model":"fixture","reply":"OK"}):
    result=e.provider_test(test)
   e.provider_save({**changed,"test_token":result["test_token"]})
   self.assertFalse(s.get("provider",pid)["generation_pending"])
   self.assertTrue(any(p["id"]==pid for p in e._ready_auto_providers()))
   e.shutdown()
 def test_disabled_auto_draft_with_blank_model_no_discovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   s=Store(tmp);e=Engine(s)
   with patch.object(e,"_auto_selection",side_effect=AssertionError("No discovery")):
    pid=e.provider_save({"name":"draft","url":"https://openrouter.ai/api/v1","adapter":"openai","model":"","secret":"synthetic","model_mode":"auto","save_pending":True})
   self.assertEqual(s.public_provider(s.get("provider",pid))["connection_status"],"pending")
   self.assertFalse(any(p["id"]==pid for p in e._ready_auto_providers()))
   e.shutdown()
if __name__=="__main__":unittest.main()
