import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from patyhub import local_commands as lc


class LocalCommandTests(unittest.TestCase):
    def test_parsing(self):
        self.assertEqual(lc.parse_command("abra o site arcoll.digital")["kind"], "site")
        self.assertEqual(lc.parse_command("Abra a pasta downloads")["kind"], "folder")
        self.assertIsNone(lc.parse_command("abra a calculadora e calcule 2+2"))
        self.assertIsNone(lc.parse_command("crie uma pasta chamada ..\\x na área de trabalho"))

    def test_folder_is_created_only_once_inside_authorized_desktop(self):
        with tempfile.TemporaryDirectory() as tmp:
            desk = Path(tmp) / "Desktop"
            desk.mkdir()
            cmd = lc.parse_command("crie uma pasta chamada Projetos na área de trabalho")
            scope = {"roots": [str(desk)]}
            with mock.patch.object(lc, "os", mock.Mock(wraps=lc.os,name="nt")) as fake_os:
                fake_os.name="nt"
                lc.run_command(cmd, scope, threading.Event(), lambda: None)
                with self.assertRaises(lc.OperatorError):
                    lc.run_command(cmd, scope, threading.Event(), lambda: None)
            self.assertTrue((desk / "Projetos").is_dir())
