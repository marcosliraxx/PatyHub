import os
import pathlib
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from patyhub.computer_mode import (
    ComputerSession, COMPUTER_ACTIONS, OperatorError, validate_computer_scope,
    _scan_folder, _folder, _native_meta, _image_kind, _SafeNativeView, _candidates,
)


class ComputerScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = pathlib.Path(self.temp.name)
        self.root = self.base / "projects"
        self.root.mkdir()
        self.other = self.base / "projects-backup"
        self.other.mkdir()
        self.data = {"mode":"computer","roots":[str(self.root)],"allow_apps":True,"allow_browser":True}

    def tearDown(self):
        self.temp.cleanup()

    def test_scope_idempotent_and_required_bools(self):
        result=validate_computer_scope(self.data)
        self.assertEqual(result,validate_computer_scope(result))
        with self.assertRaises(OperatorError):
            validate_computer_scope({**self.data,"allow_apps":"true"})
        with self.assertRaises(OperatorError):
            validate_computer_scope({**self.data,"roots":[],"allow_apps":False,"allow_browser":False})

    def test_folder_scope_and_traversal(self):
        child=self.root / "src"
        child.mkdir()
        self.assertEqual(_folder(self.data,str(child)), child.resolve())
        for raw in (str(self.other), str(self.root/".."/"projects-backup"),"relative"):
            with self.assertRaises(OperatorError):
                _folder(self.data,raw)

    def test_links_and_private_paths_rejected(self):
        private=self.root / ".ssh"
        private.mkdir()
        with self.assertRaises(OperatorError):
            _folder(self.data,str(private))
        try:
            link=self.root / "shortcut"
            link.symlink_to(self.other,target_is_directory=True)
        except (OSError,NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(OperatorError):
            _folder(self.data,str(link))
        with self.assertRaises(OperatorError):
            validate_computer_scope({**self.data,"roots":[str(link)]})

    def test_directory_listing_never_reads_content_and_hides_credentials(self):
        (self.root/"normal.txt").write_text("PRIVATE_CONTENT_NOT_RETURNED")
        (self.root/"docs").mkdir()
        (self.root/"credentials.txt").write_text("secret")
        (self.root/"private.key").write_text("secret")
        (self.root/".ssh").mkdir()
        view=_scan_folder(self.data,str(self.root))
        self.assertEqual({e["nome"] for e in view["entries"]},{"normal.txt","docs"})
        self.assertNotIn("PRIVATE_CONTENT_NOT_RETURNED",repr(view))


class NativeGuardTests(unittest.TestCase):
    def test_application_candidates_ignore_environment_overrides(self):
        trusted=pathlib.Path("/actual/Windows")
        programs=[pathlib.Path("/actual/Programs")]
        with patch("patyhub.computer_mode._trusted_dirs",return_value=(trusted,programs)), patch.dict(os.environ,{"SystemRoot":"/attacker","ProgramFiles":"/attacker"}):
            apps=_candidates()
            self.assertEqual(apps["notepad"][1][0],trusted/"System32"/"notepad.exe")
            self.assertEqual(apps["word"][1][0],programs[0]/"Microsoft Office"/"root"/"Office16"/"WINWORD.EXE")

    def test_trusted_exact_executable_not_same_name(self):
        apps={"word":{"path":r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"}}
        self.assertEqual(_image_kind(apps["word"]["path"],apps,r"C:\Windows",r"C:\Program Files"),"word")
        self.assertIsNone(_image_kind(r"C:\Users\Alice\WINWORD.EXE",apps,r"C:\Windows",r"C:\Program Files"))
        self.assertIsNone(_image_kind(r"C:\Windows\System32\cmd.exe",apps,r"C:\Windows",r"C:\Program Files"))

    @staticmethod
    def wrapper(name="Exibir",kind="TabItem",pid=12):
        w=Mock()
        w.element_info=SimpleNamespace(process_id=pid,name=name,automation_id="ctrl",runtime_id=[1,2],control_type=kind)
        w.is_visible.return_value=True
        w.is_enabled.return_value=True
        return w

    def test_native_controls_restrict_mutation_and_arbitrary_types(self):
        self.assertIsNotNone(_native_meta(self.wrapper(),12))
        for w in (self.wrapper("Salvar","Button"),self.wrapper("Senha","Edit"),
                  self.wrapper("Pesquisar","Edit"),self.wrapper("Exibir",pid=11),
                  self.wrapper("Sair da conta","Button")):
            self.assertIsNone(_native_meta(w,12))

    def test_native_stale_metadata_stops_before_click(self):
        gate=Mock()
        desk=Mock()
        scope={"pid":12,"handle":3}
        view=_SafeNativeView(gate,desk,scope)
        w=self.wrapper()
        view.window=Mock()
        view.window.descendants.return_value=[w]
        view.controls["old"]=(w,_native_meta(w,12))
        w.element_info.runtime_id=[5,6]
        with self.assertRaises(OperatorError):
            view.act({"action":"click","control_id":"old"})
        desk.point.assert_not_called()


class ComputerSessionTests(unittest.TestCase):
    def session(self,apps=True,browser=True):
        session=ComputerSession({"mode":"computer","roots":[],"allow_apps":apps,"allow_browser":browser})
        # Native adapter boundary: exercise session loop with a fake Windows
        # desktop inventory without claiming actual Windows calls on Linux.
        session._entered=True
        session._desktop=Mock() if apps else None
        if apps:
            session._desktop.handles.return_value=[20]
            session._desktop.api.GetForegroundWindow.return_value=0
            session._desktop.identity.return_value={"mode":"window","handle":20,"pid":7,"app":"calculator","process_created":"123"}
            session._apps={"calculator":{"name":"Calculadora","path":r"C:\Windows\System32\calc.exe","kind":"calculator"}}
        return session

    def test_inventory_opaque_ids_and_stale_window(self):
        s=self.session()
        first=s.observe()
        self.assertEqual(first["apps"][0]["kind"],"calculator")
        self.assertNotIn("handle",first["windows"][0])
        old=first["windows"][0]["id"]
        current=s.observe()
        self.assertNotEqual(old,current["windows"][0]["id"])
        s._focus=Mock()
        with self.assertRaises(OperatorError):
            s.act({"action":"focus_window","id":old})
        s._focus.assert_not_called()
        s.act({"action":"focus_window","id":current["windows"][0]["id"]})
        s._focus.assert_called_once()
        s.close()

    def test_foreground_change_blocks_next_action(self):
        s=self.session()
        s._active_scope={"mode":"window","handle":20,"pid":7,"app":"calculator","process_created":"123"}
        s._desktop.check.side_effect=OperatorError("lost focus")
        with self.assertRaises(OperatorError):
            s.act({"action":"list_windows"})
        s.close()

    def test_cancellation_and_invalid_actions(self):
        s=self.session()
        with self.assertRaises(OperatorError):
            s.act({"action":"shell","text":"whoami"})
        s.cancel.set()
        with self.assertRaises(OperatorError):
            s.observe()
        s.close()

    def test_browser_public_homepage_only_and_no_scope_bypass(self):
        s=self.session()
        with patch("patyhub.computer_mode._Browser") as browser:
            browser.return_value.observe.return_value={"mode":"browser","text":"observado"}
            outcome=s.act({"action":"browse","url":"https://example.org/"})
            self.assertTrue(outcome["ok"])
            self.assertEqual(browser.call_args.args[0].scope["allow_search"],False)
            s.act({"action":"browse","url":"https://example.com/"})
            browser.return_value.close.assert_called()
            for url in ("https://localhost/","https://example.com/?data=x",
                        "https://example.com/login","http://example.com/"):
                with self.assertRaises(OperatorError):
                    s.act({"action":"browse","url":url})
        s.close()
        s=self.session(browser=False)
        with self.assertRaises(OperatorError):
            s.act({"action":"browse","url":"https://example.com/"})
        s.close()

    def test_explorer_success_requires_exact_confirmed_target(self):
        s=self.session()
        with tempfile.TemporaryDirectory() as root:
            s.scope["roots"]=[root]
            scope={"mode":"window","handle":21,"pid":7,"app":"explorer","process_created":"123"}
            s._explorer_handle=Mock(return_value=scope)
            s._focus=Mock()
            approved={"explorer":{"name":"Explorador","path":r"C:\Windows\explorer.exe","kind":"explorer"}}
            with patch("patyhub.computer_mode._available_apps",return_value=approved), patch("patyhub.computer_mode.subprocess.Popen") as run:
                result=s.act({"action":"open_folder","path":root})
                run.assert_called_once_with([approved["explorer"]["path"],str(pathlib.Path(root).resolve())],shell=False)
                s._focus.assert_called_once_with(scope,expected_origin=(0,0))
                self.assertIn("confirmada",result["observation"]["folder"]["note"])
        s.close()

    def test_launch_changed_allowlist_path_stops(self):
        s=self.session()
        item=s.observe()["apps"][0]
        with patch("patyhub.computer_mode._available_apps",return_value={}), patch("patyhub.computer_mode.subprocess.Popen") as run:
            with self.assertRaises(OperatorError):
                s.act({"action":"open_app","id":item["id"]})
            run.assert_not_called()
        s.close()

    @unittest.skipIf(os.name=="nt","only tests explicit non-native rejection")
    def test_nonwindows_returns_explicit_error(self):
        s=ComputerSession({"mode":"computer","roots":[],"allow_apps":True,"allow_browser":True})
        with self.assertRaisesRegex(OperatorError,"Windows"):
            with s:
                self.fail("not a Windows environment")


if __name__=="__main__":
    unittest.main()
