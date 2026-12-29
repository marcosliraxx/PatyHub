import unittest
from unittest import mock
from patyhub import computer_mode as cm


class StableWindowTests(unittest.TestCase):
    def session(self, identities):
        s = object.__new__(cm.ComputerSession)
        s._gate = mock.Mock()
        s._desktop = mock.Mock()
        s._desktop.identity.side_effect = identities
        return s

    def test_transient_window_is_rejected(self):
        self.assertFalse(self.session([{"a": 1}, None])._stable(1, {"a": 1}))

    def test_stable_window_is_accepted(self):
        self.assertTrue(self.session(lambda h: {"a": 1})._stable(1, {"a": 1}, seconds=.3))
