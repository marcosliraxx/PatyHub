import os
import pathlib
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

from patyhub.actions import (
    ActionError, execute_action, preview_action, is_auto_allowed,
    export_changed, resolve_workspace_path, validate_workspace,
)

class ActionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = pathlib.Path(self.temp.name) / "Projeto com espaço"
        self.base.mkdir()
        self.workspace = str(self.base)

    def tearDown(self):
        self.temp.cleanup()

    def test_create_and_read_unicode(self):
        action = {"tipo": "criar", "caminho": "ação.txt", "conteudo": "Olá!"}
        proposal = preview_action(self.workspace, action)
        self.assertFalse((self.base / "ação.txt").exists())
        result = execute_action(self.workspace, action, expected_hash=proposal["hash"])
        self.assertEqual(result["bytes"], len("Olá!".encode()))
        self.assertEqual(execute_action(self.workspace, {"tipo": "ler", "caminho": "ação.txt"})["conteudo"], "Olá!")
        with self.assertRaises(ActionError):
            execute_action(self.workspace, action)
        self.assertEqual((self.base / "ação.txt").read_text(), "Olá!")

    def test_edit_approval_and_stale_hash(self):
        target = self.base / "main.py"
        target.write_text("print(1)")
        action = {"tipo": "editar", "caminho": "main.py", "conteudo": "print(2)"}
        preview = preview_action(self.workspace, action)
        self.assertEqual(preview["conteudo_anterior"], "print(1)")
        self.assertTrue(preview["requer_aprovacao"])
        with self.assertRaises(ActionError):
            execute_action(self.workspace, action)
        with self.assertRaises(ActionError):
            execute_action(self.workspace, {**action, "conteudo": "print(3)"}, expected_hash=preview["hash"])
        target.write_text("print(4)")
        with self.assertRaises(ActionError):
            execute_action(self.workspace, action, expected_hash=preview["hash"])
        self.assertEqual(target.read_text(), "print(4)")
        approved = preview_action(self.workspace, action)["hash"]
        execute_action(self.workspace, action, expected_hash=approved)
        self.assertEqual(target.read_text(), "print(2)")
        with self.assertRaises(ActionError):
            execute_action(self.workspace, action, expected_hash=approved)
    
    def test_workspace_boundaries(self):
        for path in ["../outside.txt", "a/../../x", "/etc/passwd", "C:\\Windows\\win.ini", "\\\\server\\share",
                     "x:stream", "con.txt", "nul", "name. ", ".env", ".env.dev", ".git/config", "secret.pem",
                     "credentials.json", "wp-config.php", "evil.exe"]:
            with self.subTest(path=path):
                with self.assertRaises(ActionError):
                    preview_action(self.workspace, {"tipo": "criar", "caminho": path, "conteudo": "x"})
        self.assertEqual(validate_workspace(self.workspace), self.base.resolve())
        self.assertEqual(resolve_workspace_path(self.workspace, "safe.txt"), self.base / "safe.txt")
        with self.assertRaises(ActionError):
            validate_workspace("relative/project")

    def test_symlink_and_hardlink(self):
        outside = pathlib.Path(self.temp.name) / "outside.txt"
        outside.write_text("private")
        denied_paths = []
        try:
            (self.base / "alias.txt").symlink_to(outside)
            denied_paths.append("alias.txt")
        except OSError:
            # Windows without Developer Mode may not grant link creation.
            pass
        try:
            os.link(outside, self.base / "hard.txt")
            denied_paths.append("hard.txt")
        except OSError:
            pass
        if not denied_paths:
            self.skipTest("O sistema de arquivos não permite criar links de teste.")
        for path in denied_paths:
            with self.assertRaises(ActionError):
                execute_action(self.workspace, {"tipo": "ler", "caminho": path})
        listing = execute_action(self.workspace, {"tipo": "listar"})
        self.assertEqual(listing["itens"], [])
    
    def test_list_blocks_sensitive_and_create_folder(self):
        (self.base / ".env").write_text("secret")
        execute_action(self.workspace, {"tipo": "pasta", "caminho": "src"})
        execute_action(self.workspace, {"tipo": "criar", "caminho": "src/main.py", "conteudo": "print('oi')"})
        result = execute_action(self.workspace, {"tipo": "listar"})
        self.assertEqual(result["itens"], [{"nome": "src", "tipo": "pasta"}])
        self.assertEqual(execute_action(self.workspace, {"tipo": "listar", "caminho": "src"})["itens"][0]["nome"], "main.py")
    
    def test_syntax_checks_are_nonexecuting(self):
        # An execution would create this file; parsing must not.
        code = "from pathlib import Path\nPath('UNEXPECTED.txt').write_text('oops')\n"
        (self.base / "valid.py").write_text(code)
        (self.base / "invalid.py").write_text("def (")
        (self.base / "malformed.json").write_text("{")
        self.assertTrue(execute_action(self.workspace, {"tipo": "validar", "caminho": "valid.py"})["valido"])
        for path in ("invalid.py", "malformed.json"):
            self.assertFalse(execute_action(self.workspace, {"tipo": "validar", "caminho": path})["valido"])
        self.assertFalse((self.base / "UNEXPECTED.txt").exists())
    
    def test_export_changed_only_no_overwrite(self):
        (self.base / "changed.txt").write_text("updated")
        (self.base / "untouched.txt").write_text("unchanged")
        zip_path = export_changed(self.workspace, ["changed.txt"], "update.zip")
        with zipfile.ZipFile(zip_path) as archive:
            self.assertEqual(archive.namelist(), ["changed.txt"])
            self.assertEqual(archive.read("changed.txt"), b"updated")
        with self.assertRaises(ActionError):
            export_changed(self.workspace, ["changed.txt"], "update.zip")
        with self.assertRaises(ActionError):
            export_changed(self.workspace, ["../outside.txt"], "other.zip")

    def test_permission_defaults_and_scope(self):
        self.assertFalse(is_auto_allowed({"tipo": "criar"}, {}))
        self.assertFalse(is_auto_allowed({"tipo": "ler"}, {"ler": "true"}))
        for tipo in ("editar", "abrir", "navegar", "interagir", "aplicativo", "shell"):
            self.assertFalse(is_auto_allowed({"tipo": tipo}, {tipo: True}))
        self.assertTrue(is_auto_allowed({"tipo": "pasta"}, {"criar": True}))
        self.assertTrue(is_auto_allowed({"tipo": "validar"}, {"ler": True}))

    def test_browser_urls_blocked_previews_no_network(self):
        for url in ["http://example.org", "file:///tmp/file", "javascript:alert(1)", "https://localhost",
                    "https://127.0.0.1", "https://10.0.0.5", "https://user:pass@example.org",
                    "https://example.org/?token=secret", "https://[::1]/"]:
            with self.subTest(url=url):
                with self.assertRaises(ActionError):
                    preview_action(self.workspace, {"tipo": "abrir", "url": url})
        with mock.patch("patyhub.actions.webbrowser.open", return_value=True) as open_browser, \
             mock.patch("patyhub.actions._validate_dns"):
            action = {"tipo": "abrir", "url": "https://example.org/"}
            p = preview_action(self.workspace, action)
            open_browser.assert_not_called()
            with self.assertRaises(ActionError):
                execute_action(self.workspace, action)
            with self.assertRaises(ActionError):
                execute_action(self.workspace, {**action, "url": "https://example.net"}, expected_hash=p["hash"])
            execute_action(self.workspace, action, expected_hash=p["hash"])
            open_browser.assert_called_once_with(action["url"], new=2, autoraise=True)

    def test_browser_actions_reject_arbitrary_or_unbounded_steps(self):
        for action in [
            {"tipo": "interagir", "url": "https://example.org", "passos": [{"tipo": "eval", "seletor": "body"}]},
            {"tipo": "interagir", "url": "https://example.org", "passos": [{"tipo": "clicar", "seletor": "xpath=//body"}]},
            {"tipo": "interagir", "url": "https://example.org", "passos": [{"tipo": "clicar", "seletor": "button"}] * 9},
        ]:
            with self.assertRaises(ActionError):
                preview_action(self.workspace, action)
        legitimate = {"tipo": "interagir", "url": "https://example.org", "passos": [{"tipo": "preencher", "seletor": "#query", "texto": "busca"}]}
        self.assertTrue(preview_action(self.workspace, legitimate)["requer_aprovacao"])
        
    def test_js_syntax_check_does_not_execute(self):
        if not shutil.which("node"):
            self.skipTest("Node não instalado.")
        unexpected = self.base / "UNEXPECTED.txt"
        (self.base / "main.js").write_text("require('fs').writeFileSync('UNEXPECTED.txt','bad');")
        result = execute_action(self.workspace, {"tipo": "validar", "caminho": "main.js"})
        self.assertTrue(result["valido"])
        self.assertFalse(unexpected.exists())

    def test_browser_isolated_route_policy_mock(self):
        try:
            import playwright.sync_api
        except ImportError:
            self.skipTest("Playwright não instalado.")
        with mock.patch("playwright.sync_api.sync_playwright") as playwright, \
             mock.patch("patyhub.actions._validate_dns"):
            engine = playwright.return_value.__enter__.return_value
            browser = engine.chromium.launch.return_value
            context = browser.new_context.return_value
            page = context.new_page.return_value
            page.url = "https://example.org/fixture"
            page.goto.return_value.status = 200
            locator = page.locator.return_value
            locator.count.return_value = 1
            locator.inner_text.return_value = "fixture text"
            page.title.return_value = "Mock fixture"
            action = {"tipo": "navegar", "url": page.url}
            expected = preview_action(self.workspace, action)["hash"]
            result = execute_action(self.workspace, action, expected_hash=expected)
            self.assertEqual(result["conteudo"], "fixture text")
            self.assertEqual(browser.new_context.call_args.kwargs["java_script_enabled"], False)
            context.close.assert_called_once()
            browser.close.assert_called_once()
            route_handler = context.route.call_args.args[1]
            allowed = mock.Mock()
            allowed.request.url = "https://example.org/style.css"
            allowed.request.method = "GET"
            allowed.fetch.return_value.status = 200
            allowed.fetch.return_value.headers = {}
            route_handler(allowed)
            allowed.fetch.assert_called_once_with(max_redirects=0, timeout=8000)
            allowed.fulfill.assert_called_once()
            for method, url in [("POST", page.url), ("GET", "https://unapproved.example/test"), ("GET", "file:///tmp/foo")]:
                blocked = mock.Mock()
                blocked.request.method = method
                blocked.request.url = url
                route_handler(blocked)
                blocked.abort.assert_called_once()
                blocked.fetch.assert_not_called()
            redirect = mock.Mock()
            redirect.request.url = page.url
            redirect.request.method = "GET"
            redirect.fetch.return_value.status = 302
            redirect.fetch.return_value.headers = {"location": "https://other.example"}
            route_handler(redirect)
            redirect.abort.assert_called_once()
            redirect.fulfill.assert_not_called()

    def test_browser_sensitive_fill_refused_mock(self):
        try:
            import playwright.sync_api
        except ImportError:
            self.skipTest("Playwright não instalado.")
        with mock.patch("playwright.sync_api.sync_playwright") as playwright, \
             mock.patch("patyhub.actions._validate_dns"):
            engine = playwright.return_value.__enter__.return_value
            browser = engine.chromium.launch.return_value
            context = browser.new_context.return_value
            page = context.new_page.return_value
            page.url = "https://example.org/fixture"
            page.goto.return_value.status = 200
            locator = page.locator.return_value
            locator.count.return_value = 1
            locator.get_attribute.side_effect = lambda name: "password" if name == "type" else None
            action = {"tipo": "interagir", "url": page.url,
                      "passos": [{"tipo": "preencher", "seletor": "#pw", "texto": "test"}]}
            expected = preview_action(self.workspace, action)["hash"]
            with self.assertRaisesRegex(ActionError, "Campos de segredo"):
                execute_action(self.workspace, action, expected_hash=expected)
            locator.fill.assert_not_called()
            context.close.assert_called_once()
            browser.close.assert_called_once()

    def test_desktop_allowlist(self):
        for app in ("powershell", "cmd", "taskmgr", "C:\\program.exe"):
            with self.assertRaises(ActionError):
                preview_action(self.workspace, {"tipo": "aplicativo", "app": app})
        (self.base / "nota.txt").write_text("nota")
        action = {"tipo": "aplicativo", "app": "bloco_de_notas", "caminho": "nota.txt"}
        preview = preview_action(self.workspace, action)
        self.assertTrue(preview["requer_aprovacao"])
        with self.assertRaises(ActionError):
            execute_action(self.workspace, action)
        if os.name != "nt":
            with self.assertRaises(ActionError):
                execute_action(self.workspace, action, expected_hash=preview["hash"])

if __name__ == "__main__":
    unittest.main()
