import unittest
from unittest import mock
from patyhub import engine


class OpenFolderTests(unittest.TestCase):
    def test_missing_folder_is_never_opened(self):
        e = object.__new__(engine.Engine)
        e.store = mock.Mock()
        e.store.get.return_value = {"workspace": ""}
        with self.assertRaises(engine.EngineError):
            e.mission_open_folder("x")
