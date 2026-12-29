import unittest
from unittest import mock
from patyhub import computer_mode as cm
from patyhub.operator_tools import OperatorError


class FocusWaitTests(unittest.TestCase):
    def session(self, results):
        s = object.__new__(cm.ComputerSession)
        s.deadline = float("inf")
        s._active_scope = {"app": "calculator"}
        s._desktop = mock.Mock()
        s._check_active_once = mock.Mock(side_effect=results)
        s.on_wait = mock.Mock()
        return s

    def test_waits_and_continues(self):
        s = self.session([OperatorError("foco"), OperatorError("foco"), None])
        with mock.patch.object(cm.time, "sleep"):
            s._check_active()
        s.on_wait.assert_called_once()

    def test_timeout_fails(self):
        s = self.session(OperatorError("foco"))
        with mock.patch.object(cm, "FOCUS_WAIT_SECONDS", 0), self.assertRaises(OperatorError):
            s._check_active()

    def test_closed_window_fails_at_once(self):
        s = self.session(OperatorError("foco"))
        s._desktop.check.side_effect = OperatorError("identidade")
        with self.assertRaisesRegex(OperatorError, "identidade"):
            s._check_active()
