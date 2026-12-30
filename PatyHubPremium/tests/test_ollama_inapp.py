import tempfile
import time
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from pathlib import Path
from patyhub import ollama_inapp as app
from patyhub import ollama_setup as setup
from patyhub.store import Store
from patyhub.engine import Engine

MODELS=[{"id":setup.MODEL,"size":1400000000}]

class SetupInAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=Engine(Store(self.tmp.name))
        self.service=app.OllamaInApp(self.engine)
    def tearDown(self):
        self.service.shutdown()
        self.tmp.cleanup()
    def wait(self,jid):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            result=self.service.job_status(jid)
            if result["status"]!="running":return result
            time.sleep(.01)
        self.fail("job did not finish")
    def test_quality_model_download_explicit_and_never_implicit(self):
        quality={"id":setup.QUALITY_MODEL,"size":3500000000}
        with patch.object(setup,"installed_models",return_value=MODELS),patch.object(setup,"pull_model") as pull:
            self.assertEqual(self.wait(self.service.start(True,model=setup.QUALITY_MODEL))["status"],"failed")
            pull.assert_not_called()
        with patch.object(setup,"installed_models",side_effect=[MODELS,MODELS+[quality]]),patch.object(setup,"pull_model") as pull,patch.object(setup,"select_installed",return_value=("provider",setup.QUALITY_MODEL)) as select:
            result=self.wait(self.service.start(True,model=setup.QUALITY_MODEL,approve_quality=True))
            self.assertEqual(result["status"],"success",result)
            self.assertTrue(pull.call_args.kwargs["quality"])
            self.assertEqual(select.call_args.args[3],setup.QUALITY_MODEL)
    def test_status_and_approval_are_read_only(self):
        with patch.object(app,"find_installed",return_value=None),patch.object(setup,"installed_models",return_value=[]),patch.object(setup,"pull_model") as pull:
            self.assertEqual(self.service.status()["state"],"needs_model")
            with self.assertRaises(ValueError):self.service.start(False)
            pull.assert_not_called()
    def test_existing_model_without_pull_and_actual_registration(self):
        with patch.object(setup,"installed_models",return_value=MODELS),patch.object(setup,"pull_model") as pull,patch("patyhub.providers.test_connection",return_value={"ok":True,"reply":"OK"}) as test:
            result=self.wait(self.service.start(True))
            self.assertEqual(result["status"],"success")
            self.assertEqual(result["model"],setup.MODEL)
            self.assertEqual(test.call_count,1)
            self.assertTrue(self.service.status()["configured"])
            self.assertEqual(self.wait(self.service.start(True))["status"],"success")
            self.assertEqual(test.call_count,1)
            pull.assert_not_called()
    def test_pending_existing_record_requires_test_and_activates(self):
        p=next(x for x in self.engine.store.all("provider") if x["name"]=="Ollama local")
        self.engine.store.modify("provider",p["id"],lambda r:r.update(model=setup.MODEL,generation_pending=True,model_mode="auto",consent_revision="before"))
        with patch.object(setup,"installed_models",return_value=MODELS),patch("patyhub.providers.test_connection",return_value={"ok":True,"reply":"OK"}) as test:
            self.assertEqual(self.wait(self.service.start(True))["status"],"success")
            saved=self.engine.store.get("provider",p["id"])
            self.assertFalse(saved["generation_pending"])
            self.assertEqual(saved["model_mode"],"auto")
            self.assertNotEqual(saved["consent_revision"],"before")
            self.assertEqual(test.call_count,1)
    def test_approved_download_and_progress(self):
        def pull(progress,cancel,**kwargs):
            progress("Ollama: camada do modelo 50%")
            self.assertEqual(self.service.job["progress"],50)
            self.assertFalse(cancel.is_set())
        with patch.object(setup,"installed_models",side_effect=[[],MODELS]),patch.object(setup,"pull_model",side_effect=pull) as mocked,patch.object(setup,"configure",return_value=setup.MODEL):
            self.assertEqual(self.wait(self.service.start(True))["status"],"success")
            mocked.assert_called_once()
    def test_cancel_during_download_prevents_registration(self):
        started=threading.Event()
        def pull(progress,cancel,**kwargs):
            started.set()
            cancel.wait(1)
            raise setup.SetupError("Preparação cancelada.")
        with patch.object(setup,"installed_models",return_value=[]),patch.object(setup,"pull_model",side_effect=pull),patch.object(setup,"configure") as configure:
            jid=self.service.start(True)
            self.assertTrue(started.wait(1))
            with self.assertRaises(ValueError):self.service.start(True)
            self.assertEqual(self.service.status()["active_job_id"],jid)
            self.service.job_status(jid,cancel=True)
            self.assertEqual(self.wait(jid)["status"],"cancelled")
            configure.assert_not_called()
    def test_offline_installed_app_and_signature_gate(self):
        with patch.object(setup,"installed_models",side_effect=[OSError(),MODELS]),patch.object(app,"find_installed",return_value=Path("ollama app.exe")),patch.object(app,"_start_installed") as start,patch.object(setup,"configure",return_value=setup.MODEL):
            self.assertEqual(self.wait(self.service.start(True))["status"],"success")
            start.assert_called_once()
        with patch.object(app,"_signature_ok",return_value=False),patch.object(app.subprocess,"Popen") as popen:
            with self.assertRaises(setup.SetupError):app._start_installed(Path("ollama app.exe"))
            popen.assert_not_called()

    def test_missing_app_requires_separate_download_install_approval(self):
        with patch.object(setup,"installed_models",side_effect=OSError()),patch.object(app,"find_installed",return_value=None),patch.object(app,"_install_missing") as install:
            result=self.wait(self.service.start(True,False))
            self.assertEqual(result["status"],"failed")
            install.assert_not_called()

    def test_missing_app_approved_install_reuses_new_service(self):
        with patch.object(setup,"installed_models",side_effect=[OSError(),MODELS,MODELS]),patch.object(app,"find_installed",side_effect=[None,Path("ollama app.exe")]),patch.object(app,"_install_missing") as install,patch.object(app,"_start_installed") as start,patch.object(setup,"pull_model") as pull,patch.object(setup,"configure",return_value=setup.MODEL):
            job=self.wait(self.service.start(True,True))
            self.assertEqual(job["status"],"success",job)
            install.assert_called_once()
            start.assert_not_called()
            pull.assert_not_called()

    def test_native_default_activates_installed_compatible_without_replacing_other_provider(self):
        models=[{"id":setup.PREFERRED_MODEL,"size":2700000000},*MODELS]
        with patch.object(setup,"installed_models",return_value=models),patch.object(setup,"pull_model") as pull,patch.object(setup,"configure") as generic,patch.object(setup,"select_installed",return_value=("local-new",setup.PREFERRED_MODEL)) as select:
            job=self.wait(self.service.start(True,native_default=True))
            self.assertEqual(job["status"],"success",job)
            self.assertEqual(job["model"],setup.PREFERRED_MODEL)
            args,kwargs=select.call_args
            self.assertEqual(args[3],setup.PREFERRED_MODEL)
            self.assertEqual(kwargs,{"explicit":True})
            pull.assert_not_called();generic.assert_not_called()

    def test_native_default_fresh_pull_uses_preferred_model(self):
        models=[{"id":setup.PREFERRED_MODEL,"size":2700000000}]
        with patch.object(setup,"installed_models",side_effect=[[],models]),patch.object(setup,"pull_model") as pull,patch.object(setup,"configure") as generic,patch.object(setup,"select_installed",return_value=("local-new",setup.PREFERRED_MODEL)) as select:
            job=self.wait(self.service.start(True,native_default=True))
            self.assertEqual(job["status"],"success",job)
            self.assertTrue(pull.call_args.kwargs["compatible_only"])
            self.assertEqual(select.call_args.args[3],setup.PREFERRED_MODEL)
            generic.assert_not_called()

    def test_unsigned_installer_never_executes_and_temp_file_is_removed(self):
        fake_os=SimpleNamespace(name="nt",environ={"LOCALAPPDATA":self.tmp.name})
        def download(path,*args):path.write_bytes(b"not a real signed executable")
        with patch.object(app,"os",fake_os),patch.object(app.shutil,"disk_usage",return_value=SimpleNamespace(free=10**12)),patch.object(app,"_download_setup",side_effect=download),patch.object(app,"_signature_ok",return_value=False),patch.object(app.subprocess,"Popen") as popen:
            with self.assertRaises(setup.SetupError):app._install_missing(lambda *a:None,threading.Event())
            popen.assert_not_called()
        self.assertFalse(list(Path(self.tmp.name).glob("PatyHub-Ollama-*")))

    def test_install_redirect_must_be_https_official_storage(self):
        self.assertTrue(app._official_download_url("https://ollama.com/download/OllamaSetup.exe"))
        self.assertTrue(app._official_download_url("https://github.com/ollama/ollama/releases/download/v1/OllamaSetup.exe"))
        self.assertTrue(app._official_download_url("https://release-assets.githubusercontent.com/a?token=example"))
        for url in ("http://ollama.com/download/OllamaSetup.exe","https://github.com/other/project/releases/download/v1/OllamaSetup.exe","https://evil.invalid/OllamaSetup.exe","https://ollama.com@evil.invalid/download/OllamaSetup.exe","https://ollama.com.evil.invalid/download/OllamaSetup.exe"):
            self.assertFalse(app._official_download_url(url),url)
            with self.assertRaises(setup.SetupError):app._SafeInstallerRedirect().redirect_request(None,None,302,"",{},url)

if __name__=="__main__":unittest.main()
