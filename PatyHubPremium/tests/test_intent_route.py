import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from patyhub.intent import command_route
from patyhub.documents import parse_document,run_document

class IntentRouteTests(unittest.TestCase):
    def test_exact_user_command_routes_to_docx(self):
        text="CRIE UM DOCUMENTO WORD COM UMA LISTA DE IDEIA DOS MEUS PROJETOS"
        self.assertEqual(command_route(text)["route"],"computer")
        self.assertIn("LISTA DE IDEIA",parse_document(text)["topic"])
        with tempfile.TemporaryDirectory() as tmp:
            desk=Path(tmp)/"Desktop";desk.mkdir()
            calls=[]
            def generate(system,prompt):
                calls.append(prompt)
                return "1. Revisar projetos\n2. Planejar melhorias\n3. Organizar prazos"
            run_document(parse_document(text),{"roots":[str(desk)]},[],threading.Event(),lambda:None,lambda s:None,generate)
            files=list(desk.glob("*.docx"));self.assertEqual(len(files),1)
            with zipfile.ZipFile(files[0]) as z:
                self.assertIn("Revisar projetos",z.read("word/document.xml").decode())
            self.assertEqual(len(calls),1)
    def test_chat_and_negation_never_route_to_operator(self):
        for text in ("Me diga três ideias sem executar nada","Como criar um documento Word?","Não abra a calculadora","Crie um plano para organizar meus arquivos sem mexer neles"):
            self.assertEqual(command_route(text)["route"],"chat",text)
    def test_natural_action_and_alias(self):
        for text in ("Paty, abra calculadora e calcule 12+8","Por favor, abra a pasta Downloads","abra o navegador e pesquise no Google","crie uma planilha Excel para despesas"):
            self.assertEqual(command_route(text)["route"],"computer",text)
