import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from patyhub import ollama_setup as setup
from patyhub.engine import Engine
from patyhub.store import Store

class Response(io.BytesIO):
    status = 200

class OllamaSetupTests(unittest.TestCase):
    def test_installed_models_filters_remote_and_nontext(self):
        rows = [
            {"name":setup.MODEL,"size":1400000000},
            {"name":"embedding-test:latest","size":20},
            {"name":"test:cloud","size":20},
            {"name":"remote","size":100,"remote_host":"https://example.test"},
            {"name":"empty","size":0},
            {"name":"normal","size":123},
        ]
        with patch.object(setup, "_json", side_effect=[{"version":"0.40.0"},{"models":rows}]):
            self.assertEqual([x["id"] for x in setup.installed_models()],[setup.MODEL,"normal"])

    def test_probe_never_pulls_or_tests(self):
        with patch.object(setup, "installed_models", return_value=[]), patch.object(setup,"pull_model") as pull, patch.object(setup,"configure") as conf:
            self.assertEqual(setup.main(["--probe"]),setup.NO_MODEL)
            pull.assert_not_called()
            conf.assert_not_called()

    def test_pull_reuses_any_installed_text_model(self):
        with patch.object(setup,"installed_models",return_value=[{"id":"existing","size":10}]),patch.object(setup,"_open") as net:
            setup.pull_model()
            net.assert_not_called()

    def test_pull_fixed_local_model_and_verified_final_list(self):
        stream=Response(b'{"status":"pulling","completed":50,"total":100}\n{"status":"success"}\n')
        with patch.object(setup,"installed_models",side_effect=[[],[{"id":setup.DOWNLOAD_MODEL,"size":10}]]),patch.object(setup,"check_disk"),patch.object(setup,"_open",return_value=stream) as net:
            setup.pull_model(lambda _:None)
            net.assert_called_once_with("/api/pull",data={"model":setup.DOWNLOAD_MODEL,"stream":True},timeout=30)

    def test_pull_rejects_missing_final_model(self):
        with patch.object(setup,"installed_models",side_effect=[[],[]]),patch.object(setup,"check_disk"),patch.object(setup,"_open",return_value=Response(b'{"status":"success"}\n')):
            with self.assertRaises(setup.SetupError):
                setup.pull_model(lambda _:None)

    def test_register_exact_local_test_receipt_reuses_seed(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d)
            old=next(p for p in store.all("provider") if p["name"]=="Ollama local")
            engine=Engine(store)
            with patch("patyhub.providers.test_connection",return_value={"ok":True,"reply":"OK"}) as test:
                self.assertEqual(setup.configure(store,engine,[{"id":setup.MODEL,"size":100}]),setup.MODEL)
                # Already-tested provider is reused on an upgrade, no duplicate model test.
                self.assertEqual(setup.configure(store,engine,[{"id":setup.MODEL,"size":100}]),setup.MODEL)
                self.assertEqual(test.call_count,1)
                args=test.call_args.args
                self.assertEqual(args[0]["url"],setup.BASE+"/v1")
                self.assertEqual(args[0]["model"],setup.MODEL)
                self.assertEqual(args[1],"")
            saved=store.get("provider",old["id"])
            self.assertEqual(saved["model"],setup.MODEL)
            self.assertEqual(saved["connection_tested_model"],setup.MODEL)
            self.assertEqual(len(store.all("provider")),5)

    def test_failed_inference_does_not_register(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);engine=Engine(store)
            seeded=next(p for p in store.all("provider") if p["name"]=="Ollama local")
            with patch("patyhub.providers.test_connection",return_value={"ok":False}):
                with self.assertRaises(Exception):
                    setup.configure(store,engine,[{"id":setup.MODEL,"size":100}])
            self.assertEqual(store.get("provider",seeded["id"])["model"],"")

    def test_existing_manual_model_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);engine=Engine(store)
            seeded=next(p for p in store.all("provider") if p["name"]=="Ollama local")
            store.modify("provider",seeded["id"],lambda rec:rec.update(model="existing:latest", model_mode="auto"))
            with patch("patyhub.providers.test_connection",return_value={"ok":True,"reply":"OK"}) as test:
                self.assertEqual(setup.configure(store,engine,[{"id":setup.MODEL,"size":1},{"id":"existing:latest","size":10}]),"existing:latest")
                self.assertEqual(test.call_args.args[0]["model"],"existing:latest")
            saved=store.get("provider",seeded["id"])
            self.assertEqual(saved["model"],"existing:latest")
            self.assertEqual(saved["model_mode"],"auto")
            self.assertEqual(saved["connection_tested_model"],"existing:latest")
