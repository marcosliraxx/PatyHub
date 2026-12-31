"""Uninstall launch uses existing registered script and local authenticated API."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import test_local_auth as fixtures
from patyhub import windows_uninstall as uninstall
from patyhub.engine import EngineError

class LaunchTests(unittest.TestCase):
    def test_local_explicit_confirmation_and_no_arguments(self):
        for payload in ({},{"confirmed":1},{"confirmed":True,"path":"evil"},None):
            with patch.object(uninstall,"available") as available:
                with self.assertRaises(EngineError):uninstall.launch("app","data",payload)
                available.assert_not_called()
    def test_registered_script_hash_must_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"app"; data=Path(tmp)/"profile"
            root.mkdir();data.mkdir()
            (root/"Instalador.ps1").write_text("legitimate")
            (data/"desinstalador.ps1").write_text("legitimate")
            (data/"app-owned-files.json").write_text("{}")
            with patch.object(uninstall,"installed_root_ok",return_value=True):
                self.assertTrue(uninstall.available(root,data))
                (data/"desinstalador.ps1").write_text("changed")
                self.assertFalse(uninstall.available(root,data))
    def test_reset_optional_exact_paths_and_default_no(self):
        source=(Path(__file__).resolve().parents[1]/"Instalador.ps1").read_text("utf-8-sig")
        self.assertIn("MessageBoxDefaultButton]::Button2",source)
        self.assertIn("if($resetProfile){",source)
        self.assertIn("@('patyhub.sqlite3','patyhub.sqlite3-wal','patyhub.sqlite3-shm','github-update.dpapi.json','github-update-status.json')",source)
        self.assertIn("Wait-PatyDesktopClosed",source)
    def test_ui_native_page_controls(self):
        root=Path(__file__).resolve().parents[1]/"web"
        app=(root/"app.js").read_text()
        remote=(root/"remote-settings.js").read_text()
        index=(root/"index.html").read_text()
        self.assertIn('id="accountChip"',index)
        self.assertIn('case "security-open":await window.PatyRemoteSettings.localSecurity()',app)
        self.assertIn('case "uninstall-open":window.PatyRemoteSettings.uninstall()',app)
        self.assertIn('pageLayout(root,"Login local opcional"',remote)
        self.assertIn('config.mount(host.querySelector("#centralConfigMount"),page)',app)
        self.assertNotIn('modalOpen(',remote)
        self.assertIn('state?.account_verified',remote)
        self.assertIn('identity.email',remote)

class ApiTests(unittest.TestCase):
    setUp=fixtures.LocalLoginTests.setUp
    tearDown=fixtures.LocalLoginTests.tearDown
    _start=fixtures.LocalLoginTests._start
    _stop=fixtures.LocalLoginTests._stop
    req=fixtures.LocalLoginTests.req
    setup_login=fixtures.LocalLoginTests.setup_login
    def test_only_authenticated_local_post_can_open_native_ui(self):
        endpoint="/api/system/uninstall"
        with patch.object(uninstall,"launch",return_value={"launched":True}) as launch:
            status,_,_=self.req(endpoint,{"confirmed":True},token=False)
            self.assertNotEqual(status,200)
            launch.assert_not_called()
            status,_,_=self.req(endpoint,{"confirmed":True},token=True,headers={"Origin":"https://evil.example"})
            self.assertNotEqual(status,200)
            launch.assert_not_called()
            cookie=self.setup_login()
            status,_,_=self.req(endpoint,{"confirmed":True},token=True)
            self.assertEqual(status,401)
            launch.assert_not_called()
            status,_,_=self.req(endpoint,{"confirmed":True},token=True,cookie=cookie)
            self.assertEqual(status,200)
            launch.assert_called_once()
