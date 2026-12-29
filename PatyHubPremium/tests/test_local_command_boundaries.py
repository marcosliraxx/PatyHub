"""Regression checks for direct local commands in unattended sessions."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from patyhub import local_commands as lc
from patyhub.operator_tools import OperatorError


class CommandBoundaries(unittest.TestCase):
    def test_no_overwrite_and_no_link_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            desk = base / "Desktop"
            desk.mkdir()
            outside = base / "outside"
            outside.mkdir()
            (desk / "PatyHub-Teste").symlink_to(outside, target_is_directory=True)
            scope = {"roots": [str(desk)]}
            cmd = lc.parse_command("crie 3 arquivos de teste")
            with self.assertRaises(OperatorError):
                lc.run_command(cmd, scope, threading.Event(), lambda: None)
            self.assertFalse(list(outside.iterdir()))
            (desk / "a.txt").write_text("original")
            cmd = lc.parse_command("crie arquivo a.txt com texto novo")
            with self.assertRaises(OperatorError):
                lc.run_command(cmd, scope, threading.Event(), lambda: None)
            self.assertEqual((desk / "a.txt").read_text(), "original")

    def test_organize_multiple_times_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            root = p / "Downloads"
            root.mkdir()
            cancel = threading.Event()
            with patch.object(lc, "_data", return_value=p):
                for name in ("one.pdf", "two.txt"):
                    (root / name).write_text(name)
                    lc._organize(root, cancel, lambda: None)
                self.assertEqual(len(lc._load("organizacao.json")["moves"]), 2)
                lc._undo({"roots": [str(root)]})
                self.assertTrue((root / "one.pdf").exists())
                self.assertTrue((root / "two.txt").exists())

    def test_undo_rejects_target_outside_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            root = p / "Downloads"
            root.mkdir()
            other = p / "private.txt"
            other.write_text("private")
            with patch.object(lc, "_data", return_value=p):
                lc._save("organizacao.json", {"moves": [[str(root / other.name), str(other)]]})
                lc._undo({"roots": [str(root)]})
            self.assertTrue(other.exists())
            self.assertFalse((root / other.name).exists())
