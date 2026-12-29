import tempfile
import threading
import unittest
import xml.dom.minidom
import zipfile
from pathlib import Path
from unittest import mock
from patyhub import documents as docs


class DocumentTests(unittest.TestCase):
    def test_user_request(self):
        task = docs.parse_document("crie um trabalho de tcc sobre A EVOLUÇÃO DAS IA em word e coloque na minha area de trabalho completo")
        self.assertEqual(task["topic"], "A EVOLUÇÃO DAS IA")

    def test_fallback_and_valid_docx(self):
        with tempfile.TemporaryDirectory() as tmp:
            desk = Path(tmp) / "Desktop"
            desk.mkdir()
            pairs = [({"name": "a", "url": "https://a"}, "k"), ({"name": "b", "url": "https://b"}, "k")]

            def fake(provider, *args):
                if provider["name"] == "a":
                    raise RuntimeError("HTTP 429")
                return "Texto com <sinal> & acento é."

            with mock.patch.object(docs, "call_provider", fake):
                docs.run_document({"kind": "tcc", "topic": "IA"}, {"roots": [str(desk)]}, pairs,
                                  threading.Event(), lambda: None, lambda t: None)
            with zipfile.ZipFile(desk / "IA.docx") as z:
                for name in z.namelist():
                    xml.dom.minidom.parseString(z.read(name))
