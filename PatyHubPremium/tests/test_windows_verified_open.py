"""Windows adapter boundaries: a launch receipt requires an observed trusted window.

No physical Windows calls, real application launches, account credentials or API
providers are used by these deterministic native metadata fixtures.
"""
import threading
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from types import SimpleNamespace

from patyhub import local_commands
from patyhub.computer_mode import ComputerSession, OperatorError
from patyhub.operator_run import basic_local_task, local_computer_task
from patyhub.engine import Engine
from patyhub.store import Store

def window(hwnd=101, kind="calculator", pid=7, created="123"):
    return {"mode":"window","handle":hwnd,"pid":pid,"app":kind,"process_created":created}

class NativeDesktop:
    def __init__(self):
        self.windows={}
        self.fg=0
        self.api=SimpleNamespace(GetForegroundWindow=lambda:self.fg)
    def handles(self):
        return list(self.windows)
    def identity(self, hwnd):
        return self.windows.get(hwnd)
    def set(self,item,fg=False):
        self.windows[item["handle"]]=item
        if fg:self.fg=item["handle"]

def session(desktop,roots=None,allow=True):
    s=ComputerSession({"mode":"computer","roots":roots or [],"allow_apps":allow,"allow_browser":False})
    s._entered=True;s._desktop=desktop
    return s

APPS={kind:{"name":title,"kind":kind,"path":path} for kind,title,path in (
    ("calculator","Calculadora",r"C:\Windows\System32\calc.exe"),
    ("word","Microsoft Word",r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"),
    ("explorer","Explorador",r"C:\Windows\explorer.exe"))}

class VerifiedOpenTests(unittest.TestCase):
    def test_already_foreground_never_launches_or_inspects_document(self):
        desk=NativeDesktop();desk.set(window(),True);s=session(desk)
        with patch("patyhub.computer_mode._available_apps",return_value=APPS),patch("patyhub.computer_mode.subprocess.Popen") as launch,patch.object(s,"_focus",side_effect=AssertionError("No focus coercion")):
            result=s.open_confirmed_app("calculator")
            self.assertIn("já aberto e confirmado",result);launch.assert_not_called()
        s.close()

    def test_single_exact_launch_and_stable_visible_new_identity(self):
        desk=NativeDesktop();desk.set(window(9,"notepad"),True);s=session(desk)
        def launch(*args,**kwargs):desk.set(window(22,"word",8,"456"),True)
        with patch("patyhub.computer_mode._available_apps",return_value=APPS),patch("patyhub.computer_mode.subprocess.Popen",side_effect=launch) as run,patch.object(s,"_focus",side_effect=AssertionError("No document focus")):
            result=s.open_confirmed_app("word")
            run.assert_called_once_with([APPS["word"]["path"]],shell=False)
            self.assertIn("aberto e confirmado: Microsoft Word",result)
        s.close()

    def test_existing_broker_window_reused_only_if_foreground(self):
        desk=NativeDesktop();desk.set(window());desk.set(window(9,"notepad"),True);s=session(desk)
        def launch(*args,**kwargs):desk.fg=101
        with patch("patyhub.computer_mode._available_apps",return_value=APPS),patch("patyhub.computer_mode.subprocess.Popen",side_effect=launch) as run:
            self.assertIn("Janela existente confirmada",s.open_confirmed_app("calculator"));run.assert_called_once()
        s.close()

    def test_old_background_window_is_not_false_success_no_retry(self):
        desk=NativeDesktop();desk.set(window());desk.set(window(9,"notepad"),True);s=session(desk)
        clock=iter(range(1000));s.deadline=1000
        with patch("patyhub.computer_mode._available_apps",return_value=APPS),patch("patyhub.computer_mode.subprocess.Popen") as launch,patch("patyhub.computer_mode.time.monotonic",side_effect=lambda:next(clock)),patch("patyhub.computer_mode.time.sleep"):
            with self.assertRaisesRegex(OperatorError,"nenhuma janela compatível"):
                s.open_confirmed_app("calculator")
            launch.assert_called_once()
        s.close()

    def test_changed_executable_and_unauthorized_app_do_not_launch(self):
        desk=NativeDesktop();s=session(desk)
        with patch("patyhub.computer_mode._available_apps",side_effect=[APPS,{}]),patch("patyhub.computer_mode.subprocess.Popen") as launch:
            with self.assertRaisesRegex(OperatorError,"mudou"):
                s.open_confirmed_app("word")
            launch.assert_not_called()
        with patch("patyhub.computer_mode.subprocess.Popen") as launch:
            with self.assertRaises(OperatorError):s.open_confirmed_app("C:\\Temp\\app.exe")
            launch.assert_not_called()
        s.close()

    def test_revocation_after_dispatch_does_not_confirm_or_repeat(self):
        desk=NativeDesktop();s=session(desk);revoked=threading.Event()
        def gate():
            if revoked.is_set():raise OperatorError("Autorização revogada.")
        def launch(*args,**kwargs):
            desk.set(window(),True);revoked.set()
        with patch("patyhub.computer_mode._available_apps",return_value=APPS),patch("patyhub.computer_mode.subprocess.Popen",side_effect=launch) as run:
            with self.assertRaisesRegex(OperatorError,"revogada"):
                s.open_confirmed_app("calculator",gate)
            run.assert_called_once()
        s.close()

    def test_folder_receipt_uses_exact_scope_and_two_matching_observations(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/"Desktop";folder.mkdir();other=Path(temp)/"other";other.mkdir()
            desk=NativeDesktop();s=session(desk,[str(folder)]);scope=window(33,"explorer")
            s._explorer_handle=Mock(return_value=scope)
            with patch("patyhub.computer_mode._available_apps",return_value=APPS),patch("patyhub.computer_mode.subprocess.Popen") as launch,patch("patyhub.computer_mode._scan_folder",side_effect=AssertionError("No folder content needed")):
                self.assertIn("confirmada",s.open_confirmed_folder(str(folder)))
                launch.assert_called_once_with([APPS["explorer"]["path"],str(folder.resolve())],shell=False)
                with self.assertRaises(OperatorError):s.open_confirmed_folder(str(other))
                launch.assert_called_once()
            s.close()

    def test_locked_desktop_stops_before_launch(self):
        desk=NativeDesktop();s=session(desk);s.desktop_probe=lambda:False
        with patch("patyhub.computer_mode.subprocess.Popen") as launch:
            with self.assertRaisesRegex(OperatorError,"bloqueada"):
                s.open_confirmed_app("calculator")
            launch.assert_not_called()
        s.close()

    def test_generic_control_path_recovers_visible_broker_and_never_background(self):
        desk=NativeDesktop();desk.set(window());desk.set(window(9,"notepad"),True);s=session(desk)
        desk.pid=lambda h:desk.windows[h]["pid"]
        s._focus=Mock()
        def launch(*args,**kwargs):desk.fg=101
        with patch("patyhub.computer_mode._available_apps",return_value=APPS),patch("patyhub.computer_mode.subprocess.Popen",side_effect=launch) as run:
            s._launch(APPS["calculator"])
            run.assert_called_once_with([APPS["calculator"]["path"]],shell=False)
            s._focus.assert_called_once_with(window(),expected_origin=(9,7))
        s.close()

    def test_exact_app_aliases_basic_scope_not_broadened(self):
        for obj,value in (("Abra o Microsoft Word","word"),("Abra Excel","excel"),("Abra o PowerPoint","powerpoint"),("abra o notepad","bloco de notas")):
            self.assertEqual(local_commands.parse_command(obj),{"kind":"app","value":value})
            self.assertTrue(local_computer_task(obj))
        self.assertFalse(basic_local_task("Abra o Word"))
        self.assertFalse(basic_local_task("Abra Excel"))
        self.assertTrue(basic_local_task("Abra o notepad"))
        self.assertIsNone(local_commands.parse_command(r"Abra C:\Temp\Word.exe"))

    def test_operator_basic_uses_same_confirmed_session_no_ai(self):
        with tempfile.TemporaryDirectory() as temp:
            engine=Engine(Store(temp));engine.account_access_required=True;engine.account_access=lambda:True
            cid=engine.chat.create("Teste")
            seen=[]
            class Fixture:
                def __init__(self,scope,cancel):self.scope=scope;self.cancel=cancel;self.authorization_gate=None
                def __enter__(self):return self
                def __exit__(self,*args):pass
                def observe(self):return {}
                def open_confirmed_app(self,kind,gate):
                    gate();self.authorization_gate();seen.append((kind,self.scope))
                    return "Aplicativo aberto e confirmado: Paint."
            engine.operator.computer_factory=Fixture
            try:
                prep=engine.operator.prepare({"chat_id":cid,"scope":{"kind":"basic"},"objective":"Abra o Paint"})
                self.assertTrue(prep["local_only"])
                with patch.object(engine.model_pool,"call",side_effect=AssertionError("No AI egress")):
                    engine.operator.start({"id":prep["id"],"consent_key":prep["consent_key"],"standing":True,"approved_providers":[]})
                    end=time.monotonic()+3
                    while time.monotonic()<end and engine.operator.detail(prep["id"])["status"]=="running":time.sleep(.01)
                    result=engine.operator.detail(prep["id"])
                self.assertEqual(result["status"],"success")
                self.assertEqual(result["result_source"],"local_command")
                self.assertEqual(seen,[("paint",{"mode":"computer","roots":[],"allow_apps":True,"allow_browser":False})])
            finally:engine.shutdown()

    def test_operator_browser_dispatch_is_partial_not_confirmed_page_load(self):
        with tempfile.TemporaryDirectory() as temp:
            engine=Engine(Store(temp));engine.account_access_required=True;engine.account_access=lambda:True
            cid=engine.chat.create("Teste")
            class Fixture:
                def __init__(self,scope,cancel):self.scope=scope;self.cancel=cancel
                def __enter__(self):return self
                def __exit__(self,*args):pass
                def observe(self):return {}
            engine.operator.computer_factory=Fixture
            try:
                current=engine.computer_consent.current()
                engine.computer_consent.save({"enabled":True,"scope":{"mode":"computer","roots":[],"allow_apps":False,"allow_browser":True},
                    "rules_revision":current["rules"]["revision"],"approved_providers":[]})
                prep=engine.operator.prepare({"chat_id":cid,"scope":{"kind":"computer"},"objective":"Abra o exemplo.com"})
                with patch("patyhub.local_commands.webbrowser.open",return_value=True) as browser,patch.object(engine.model_pool,"call",side_effect=AssertionError("No AI egress")):
                    engine.operator.start({"id":prep["id"],"consent_key":prep["consent_key"],"standing":True,"approved_providers":[]})
                    end=time.monotonic()+3
                    while time.monotonic()<end and engine.operator.detail(prep["id"])["status"]=="running":time.sleep(.01)
                    result=engine.operator.detail(prep["id"])
                browser.assert_called_once_with("https://exemplo.com",new=2)
                self.assertEqual(result["status"],"partial")
                self.assertIn("Pedi ao seu navegador",result["result"])
            finally:engine.shutdown()
