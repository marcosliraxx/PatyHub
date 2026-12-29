import threading
import unittest
from unittest import mock

from patyhub import operator_tools as ot


SCOPE={"mode":"window","handle":123,"pid":42,"process_created":"134000000000000001","app":"calculator"}

def wrapper(aid,kind="Button",pid=42,name="stranger"):
    e=mock.Mock(process_id=pid,automation_id=aid,control_type=kind,runtime_id=[1,2]); e.name=name
    out=mock.Mock(element_info=e)
    out.is_visible.return_value=True
    out.is_enabled.return_value=True
    return out


class SelectedWindowTests(unittest.TestCase):
    def test_scope_preserves_exact_identity_and_rejects_arbitrary(self):
        self.assertEqual(ot.validate_scope({**SCOPE,"title":"private doc"}),SCOPE)
        for key,value in [("handle",True),("pid",0),("process_created",134000000000000001),
                          ("process_created","abc"),("app","powershell"),("handle",2**64)]:
            with self.subTest(key=key),self.assertRaises(ot.OperatorError):
                ot.validate_scope({**SCOPE,key:value})

    def test_trusted_paths_only(self):
        f=ot._classify_windows_image
        windows,programs=r"C:\Windows",r"C:\Program Files"
        for path,app in [(r"C:\Windows\system32\notepad.exe","notepad"),
                         (r"C:\Windows\System32\calc.exe","calculator"),
                         (r"C:\Program Files\WindowsApps\Microsoft.WindowsCalculator_11.0.2.0_x64__8wekyb3d8bbwe\CalculatorApp.exe","calculator")]:
            self.assertEqual(f(path,windows,programs),app)
        for path in [r"C:\Users\me\calculatorapp.exe",r"C:\Windows\system32\cmd.exe",
                     r"C:\Program Files\WindowsApps\OtherCalculator_8wekyb3d8bbwe\CalculatorApp.exe",
                     r"C:\Windows\System32\..\..\notepad.exe"]:
            self.assertIsNone(f(path,windows,programs))

    def test_generic_discovery_no_private_title_or_contents(self):
        desktop=mock.Mock()
        desktop.handles.return_value=[1,2]
        desktop.identity.side_effect=[{**SCOPE,"handle":1},None]
        with mock.patch.object(ot.os,"name","nt"),mock.patch.object(ot,"_WindowsDesktop",return_value=desktop):
            rows=ot.list_desktop_windows()
        self.assertEqual(rows,[{"handle":1,"pid":42,"process_created":SCOPE["process_created"],"app":"calculator","title":"Calculadora"}])

    def test_calculator_observation_and_actions_are_allowlisted(self):
        desktop=mock.Mock()
        session=ot.OperatorSession(SCOPE)
        backend=ot._SelectedCalculator(session,desktop)
        calc=wrapper("num1Button")
        fake_button=wrapper("submitButton",name="Send credentials")
        foreign=wrapper("num2Button",pid=23)
        result=wrapper("CalculatorResults","Text",name="Display is 12")
        private=wrapper("Display","Text",name="account my private token")
        backend.window=mock.Mock()
        backend.window.descendants.return_value=[calc,fake_button,foreign,result,private]
        observed=backend.observe()
        self.assertEqual(observed["controls"],[{"id":"c1-1","kind":"button","label":"1"}])
        self.assertIn("12",observed["text"])
        self.assertNotIn("private",str(observed))
        backend.act({"action":"click","control_id":"c1-1"})
        desktop.point.assert_called_once_with(SCOPE,calc.rectangle.return_value)
        calc.invoke.assert_called_once()
        fake_button.invoke.assert_not_called()
        with self.assertRaises(ot.OperatorError):
            backend.act({"action":"click","control_id":"c1-1"})
        with self.assertRaises(ot.OperatorError):
            backend.act({"action":"type","control_id":"c1-1","text":"anything"})

    def test_calculator_rejects_changed_runtime_id_focus_or_cancel(self):
        desktop=mock.Mock()
        cancel=threading.Event()
        backend=ot._SelectedCalculator(ot.OperatorSession(SCOPE,cancel),desktop)
        calc=wrapper("num1Button")
        backend.window=mock.Mock()
        backend.window.descendants.return_value=[calc]
        cid=backend.observe()["controls"][0]["id"]
        calc.element_info.runtime_id=[9,9]
        with self.assertRaises(ot.OperatorError):
            backend.act({"action":"click","control_id":cid})
        calc.invoke.assert_not_called()
        cid=backend.observe()["controls"][0]["id"]
        desktop.check.side_effect=ot.OperatorError("focus changed")
        with self.assertRaises(ot.OperatorError):
            backend.act({"action":"click","control_id":cid})
        calc.invoke.assert_not_called()
        desktop.check.side_effect=None
        cancel.set()
        with self.assertRaises(ot.OperatorError):
            backend.act({"action":"click","control_id":cid})
        calc.invoke.assert_not_called()

    def test_notepad_selected_abort_before_observing_unexpected_note(self):
        import ctypes
        scope={**SCOPE,"app":"notepad"}
        session=ot.OperatorSession(scope)
        desktop=mock.Mock()
        note=ot._SelectedNotepad(session,desktop)
        note._check=mock.Mock()
        note.editor=456
        note.ct=ctypes
        note.expected="our text"
        note._send=mock.Mock(return_value=50)
        with self.assertRaisesRegex(ot.OperatorError,"Nenhum conteúdo"):
            note.observe()
        note._send.assert_called_once_with(456,0x000E)
        note._check.assert_called_once_with(require_foreground=True)

        # Even a same-length tab swap is detected by local comparison;
        # observation never returns the substituted content.
        def read_private(hwnd,msg,wparam=0,lparam=0):
            if msg==0x000E:
                return 8
            if msg==0x000D:
                ctypes.memmove(lparam,ctypes.create_unicode_buffer("secret!!"),9*ctypes.sizeof(ctypes.c_wchar))
                return 8
        note._send=mock.Mock(side_effect=read_private)
        with self.assertRaisesRegex(ot.OperatorError,"Nenhum conteúdo"):
            note.observe()

    def test_notepad_selected_observation_only_returns_session_authored_text(self):
        import ctypes
        scope={**SCOPE,"app":"notepad"}
        session=ot.OperatorSession(scope)
        note=ot._SelectedNotepad(session,mock.Mock())
        note._check=mock.Mock()
        note.editor=456
        note.ct=ctypes
        note.expected="our\ntext"
        def read_owned(hwnd,msg,wparam=0,lparam=0):
            value="our\r\ntext"
            if msg==0x000E:
                return len(value)
            if msg==0x000D:
                ctypes.memmove(lparam,ctypes.create_unicode_buffer(value),(len(value)+1)*ctypes.sizeof(ctypes.c_wchar))
                return len(value)
        note._send=mock.Mock(side_effect=read_owned)
        self.assertEqual(note.observe()["text"],"our\ntext")
        self.assertTrue(all(call.kwargs.get("require_foreground") for call in note._check.call_args_list))

    def test_selected_window_unavailable_outside_windows(self):
        with mock.patch.object(ot.os,"name","posix"):
            self.assertEqual(ot.list_desktop_windows(),[])
            with self.assertRaisesRegex(ot.OperatorError,"Windows"):
                with ot.OperatorSession(SCOPE):
                    self.fail("Do not simulate native desktop on Linux")


if __name__=="__main__":
    unittest.main()
