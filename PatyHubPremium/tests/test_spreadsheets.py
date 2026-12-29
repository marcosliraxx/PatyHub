import tempfile,threading,unittest
from pathlib import Path
from patyhub.spreadsheets import parse_spreadsheet,run_spreadsheet
from patyhub.operator_tools import OperatorError

class SpreadsheetTest(unittest.TestCase):
    def test_no_overwrite_and_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"Desktop";root.mkdir()
            first=root/"Controle Financeiro.xlsx";first.write_bytes(b"original")
            t=parse_spreadsheet("Crie uma planilha Excel de controle financeiro na minha área de trabalho")
            run_spreadsheet(t,{"roots":[str(root)]},threading.Event(),lambda:None,lambda s:None)
            self.assertEqual(first.read_bytes(),b"original")
            self.assertTrue((root/"Controle Financeiro (2).xlsx").is_file())
            with self.assertRaises(OperatorError):run_spreadsheet(t,{"roots":[]},threading.Event(),lambda:None,lambda s:None)
    def test_no_unintended_actions(self):
        for s in ("Como criar uma planilha de controle financeiro?", "crie uma planilha de controle financeiro e envie por email", "cria uma planilha de controle financeiro com meus extratos", "Crie uma planilha de controle financeiro em C:/"):
            self.assertIsNone(parse_spreadsheet(s),s)
