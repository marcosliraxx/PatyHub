import unittest
from unittest import mock
from patyhub import operator_tools as ot


class HostedCalculatorTests(unittest.TestCase):
    def test_child_process_is_accepted_only_for_calculator(self):
        d = object.__new__(ot._WindowsDesktop)
        d.hosted_calculator_pids = mock.Mock(return_value={22})
        self.assertEqual(d.allowed_pids({"pid": 11, "handle": 1, "app": "calculator"}), {11, 22})
        self.assertEqual(d.allowed_pids({"pid": 11, "handle": 1, "app": "notepad"}), {11})


class ForegroundChildTests(unittest.TestCase):
    def desktop(self, hosted):
        d = object.__new__(ot._WindowsDesktop)
        d.api = mock.Mock()
        d.api.GetAncestor.return_value = 100
        d.pid = mock.Mock(return_value=22)
        d.hosted_calculator_pids = mock.Mock(return_value=hosted)
        return d

    def test_calculator_child_in_front_is_accepted(self):
        scope = {"handle": 100, "pid": 11, "app": "calculator"}
        self.assertTrue(self.desktop({22})._foreground_matches(scope, 200))
        self.assertFalse(self.desktop(set())._foreground_matches(scope, 200))
