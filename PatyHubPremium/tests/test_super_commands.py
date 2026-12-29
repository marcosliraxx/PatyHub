import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from patyhub import local_commands as lc


class SuperCommandTests(unittest.TestCase):
    def test_chain_and_unknown_parts(self):
        self.assertEqual(len(lc.parse_command("abra o gmail; depois abra o youtube")["steps"]), 2)
        self.assertIsNone(lc.parse_command("abra o gmail; depois apague tudo"))
        self.assertIsNone(lc.parse_command("procure no google por gatos"))

    def test_organize_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Downloads"
            root.mkdir()
            (root / "a.pdf").write_text("x")
            scope, cancel = {"roots": [str(root)]}, threading.Event()
            with mock.patch.object(lc, "_data", return_value=Path(tmp)):
                lc._organize(root, cancel, lambda: None)
                self.assertTrue((root / "Documentos" / "a.pdf").is_file())
                lc._undo(scope)
            self.assertTrue((root / "a.pdf").is_file())
