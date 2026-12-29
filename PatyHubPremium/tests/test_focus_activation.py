import unittest
from unittest.mock import Mock, patch
from patyhub.operator_tools import _WindowsDesktop, OperatorError

class FocusActivationTests(unittest.TestCase):
    def setUp(self):
        self.scope={"handle":100,"pid":31,"app":"calculator","mode":"window","process_created":"1"}
        self.desktop=_WindowsDesktop.__new__(_WindowsDesktop)
        self.desktop.api=Mock()
        self.desktop.identity=Mock(return_value=self.scope)
        self.desktop.pid=Mock(side_effect=lambda h: 31 if h in (100,101) else 77)
        self.desktop.api.GetAncestor.side_effect=lambda h,_:100 if h==101 else h
        self.desktop.api.IsWindow.return_value=True
        self.desktop.api.IsWindowVisible.return_value=True
        self.desktop.api.IsIconic.return_value=False
        self.gate=Mock()

    def test_initial_activation_waits_for_delayed_focus(self):
        self.desktop.api.GetForegroundWindow.side_effect=[90,90,90,0,100]
        with patch("patyhub.operator_tools.time.sleep"):
            self.desktop.activate(self.scope,self.gate)
        self.desktop.api.SetForegroundWindow.assert_called_once_with(100)

    def test_same_process_child_root_accepted(self):
        self.desktop.api.GetForegroundWindow.return_value=101
        self.desktop.check(self.scope,foreground=True)
        self.desktop.activate(self.scope,self.gate)
        self.desktop.api.SetForegroundWindow.assert_not_called()

    def test_foreign_process_child_and_unrelated_root_rejected(self):
        self.desktop.api.GetAncestor.return_value=100
        self.desktop.api.GetForegroundWindow.return_value=99
        with self.assertRaisesRegex(OperatorError,"pid_frente=77"):
            self.desktop.check(self.scope,foreground=True)
        self.desktop.api.SetForegroundWindow.assert_not_called()

    def test_user_changes_foreground_during_activation(self):
        self.desktop.api.GetForegroundWindow.side_effect=[90,90,91]
        with patch("patyhub.operator_tools.time.sleep"):
            with self.assertRaisesRegex(OperatorError,"foco durante a ativação"):
                self.desktop.activate(self.scope,self.gate)
        self.desktop.api.SetForegroundWindow.assert_called_once_with(100)

    def test_established_focus_loss_never_reactivates(self):
        self.desktop.api.GetForegroundWindow.return_value=90
        with self.assertRaisesRegex(OperatorError,"perdeu o foco"):
            self.desktop.check(self.scope,foreground=True)
        self.desktop.api.SetForegroundWindow.assert_not_called()

    def test_initial_timeout_clear_diagnostic(self):
        self.desktop.api.GetForegroundWindow.return_value=90
        with self.assertRaisesRegex(OperatorError,"foco:ativacao"):
            self.desktop.activate(self.scope,self.gate,timeout=0)
        self.desktop.api.SetForegroundWindow.assert_not_called()

    def test_changed_target_never_activated(self):
        self.desktop.identity.return_value=dict(self.scope,pid=88)
        with self.assertRaisesRegex(OperatorError,"identidade"):
            self.desktop.activate(self.scope,self.gate)
        self.desktop.api.SetForegroundWindow.assert_not_called()

    def test_calculator_only_targeted_baseline_on_timeout(self):
        self.desktop.api.GetForegroundWindow.return_value=90
        self.assertEqual(self.desktop.activate(self.scope,self.gate,timeout=0,allow_targeted=True),(90,77))
        self.assertFalse(self.desktop.check_targeted(self.scope,(90,77)))
        self.desktop.api.GetForegroundWindow.return_value=100
        self.assertTrue(self.desktop.check_targeted(self.scope,(90,77)))
        self.desktop.api.GetForegroundWindow.return_value=91
        with self.assertRaisesRegex(OperatorError,"primeiro plano mudou"):
            self.desktop.check_targeted(self.scope,(90,77))

    def test_notepad_cannot_use_targeted_baseline(self):
        scope=dict(self.scope,app="notepad")
        self.desktop.identity.return_value=scope
        self.desktop.api.GetForegroundWindow.return_value=90
        with self.assertRaises(OperatorError):
            self.desktop.activate(scope,self.gate,timeout=0,allow_targeted=True)

    def test_targeted_calculator_never_moves_pointer_and_stops_on_switch(self):
        from patyhub.operator_tools import _SelectedCalculator
        from types import SimpleNamespace
        from test_selected_windows import wrapper
        sess=SimpleNamespace(scope=self.scope,_gate=Mock(),targeted_baseline=(90,77))
        desktop=Mock()
        desktop.check_targeted.return_value=False
        backend=_SelectedCalculator(sess,desktop)
        calc=wrapper("num1Button",pid=31)
        backend.window=Mock()
        backend.window.descendants.return_value=[calc]
        obs=backend.observe()
        self.assertEqual(obs["focus_mode"],"uia_targeted")
        backend.act({"action":"click","control_id":obs["controls"][0]["id"]})
        desktop.point.assert_not_called()
        desktop.targeted_control.assert_called_once_with(self.scope,calc)
        calc.invoke.assert_called_once()
        cid=backend.observe()["controls"][0]["id"]
        desktop.check_targeted.side_effect=OperatorError("focus switched")
        with self.assertRaises(OperatorError):
            backend.act({"action":"click","control_id":cid})
        calc.invoke.assert_called_once()

    def test_targeted_calculator_never_downgrades_after_focus_acquired(self):
        from patyhub.operator_tools import _SelectedCalculator
        from types import SimpleNamespace
        sess=SimpleNamespace(scope=self.scope,_gate=Mock(),targeted_baseline=(90,77))
        desktop=Mock()
        desktop.check_targeted.return_value=True
        backend=_SelectedCalculator(sess,desktop)
        backend._gate(True)
        self.assertIsNone(backend.background)
        desktop.check.side_effect=OperatorError("focus lost")
        with self.assertRaises(OperatorError):
            backend._gate(True)
        desktop.check_targeted.assert_called_once()

    def test_switch_during_application_launch_never_steals_focus(self):
        self.desktop.api.GetForegroundWindow.return_value=91
        with self.assertRaisesRegex(OperatorError,"enquanto o aplicativo abria"):
            self.desktop.activate(self.scope,self.gate,allow_targeted=True,expected_origin=(90,77))
        self.desktop.api.SetForegroundWindow.assert_not_called()
