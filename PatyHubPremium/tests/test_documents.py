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

class WordFileTests(unittest.TestCase):
    def test_selected_destination_and_no_unsafe_chains(self):
        task=docs.parse_document("Crie um relatório sobre planejamento em Word e salve em documentos")
        self.assertEqual(task["root"],"Documents")
        for request in ("Crie um documento Word sobre planejamento e envie por email",
                        "Crie um documento sobre orçamento em Word e depois publique"):
            self.assertIsNone(docs.parse_document(request))

    def test_valid_word_zip_styles_footer_and_safe_text(self):
        import io
        from xml.etree import ElementTree as ET
        b=io.BytesIO()
        docs.save_docx(b,"Relatório de execução",[("Resultados","Texto com <tag> & 😊\n## Próxima etapa\n1. Revisar plano")],academic=False)
        with zipfile.ZipFile(io.BytesIO(b.getvalue())) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("word/footer1.xml",z.namelist())
            for part in z.namelist(): ET.fromstring(z.read(part))
            document=z.read("word/document.xml").decode("utf-8")
            self.assertIn("&lt;tag&gt; &amp; 😊",document)
            self.assertIn('w:val="Heading1"',document)
            self.assertIn('w:val="Heading2"',document)
            self.assertIn('w:val="ListParagraph"',document)
            self.assertNotIn("Autor · Instituição",document)
            self.assertNotIn("vbaProject",str(z.namelist()))

    def test_real_word_selected_destination_and_preserve_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"Documents";root.mkdir()
            path=root/"Planejamento.docx";path.write_bytes(b"existing")
            task=docs.parse_document("Crie um documento Word sobre Planejamento em documentos")
            msg=docs.run_document(task,{"roots":[str(root)]},[],threading.Event(),lambda:None,
                                  lambda t:None,lambda sys,prompt:"Fase de trabalho")
            self.assertEqual(path.read_bytes(),b"existing")
            second=root/"Planejamento (2).docx";self.assertTrue(second.exists());self.assertIn(str(second),msg)
            with zipfile.ZipFile(second) as archive:
                self.assertIsNone(archive.testzip())
                self.assertIn("Fase de trabalho",archive.read("word/document.xml").decode())
