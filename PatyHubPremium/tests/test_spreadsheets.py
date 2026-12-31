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

class AdvancedSpreadsheetTest(unittest.TestCase):
    def test_extended_financial_intent_and_strict_scope(self):
        task=parse_spreadsheet("Crie uma planilha Excel de controle financeiro completa para 2027 com dashboard, fórmulas e gráficos em documentos")
        self.assertEqual(task,{"kind":"finance","root":"Documents","year":2027})
        for text in ("Crie uma planilha XLSM de controle financeiro",
                     "Crie uma planilha Excel de controle financeiro com macro",
                     "Crie uma planilha Excel de controle financeiro com VBA",
                     "Crie uma planilha Excel de controle financeiro e depois envie por email",
                     "Crie uma planilha Excel de controle financeiro com meus extratos"):
            self.assertIsNone(parse_spreadsheet(text),text)

    def test_real_xlsx_roundtrip_formulas_validations_charts_and_blank_rows(self):
        import io,zipfile
        from openpyxl import load_workbook
        from patyhub.spreadsheets import financial_workbook, ROWS
        data=financial_workbook({"year":2027})
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            names=archive.namelist()
            self.assertFalse(any("vbaproject" in f.lower() or "externallinks" in f.lower() for f in names))
            self.assertTrue("xl/charts/chart1.xml" in names and "xl/charts/chart2.xml" in names)
            self.assertTrue("xl/tables/table1.xml" in names)
        book=load_workbook(io.BytesIO(data))
        self.assertEqual(book.sheetnames,["Resumo","Lançamentos","Mensal","Orçamento","Categorias","Guia"])
        summary=book["Resumo"];entries=book["Lançamentos"];monthly=book["Mensal"];budget=book["Orçamento"]
        self.assertEqual(summary["B6"].value,2027)
        self.assertTrue(book.calculation.fullCalcOnLoad and book.calculation.forceFullCalc)
        self.assertEqual(summary["B2"].value,"=SUM(Movimentos[Receita (R$)])")
        self.assertEqual(summary["B4"].value,"=B2-B3")
        self.assertEqual(summary["B9"].value,"=B7-B8")
        self.assertEqual(len(summary._charts),2)
        self.assertEqual(entries.tables["Movimentos"].ref,f"A1:F{ROWS+1}")
        self.assertTrue(all(cell.value is None for row in entries.iter_rows(min_row=2,max_row=ROWS+1) for cell in row))
        self.assertEqual({v.type for v in entries.data_validations.dataValidation},{"decimal","date","list"})
        self.assertTrue(all(v.errorStyle=="stop" and v.showErrorMessage for v in entries.data_validations.dataValidation))
        self.assertTrue(any(v.formula1=="CategoriasValidas" for v in entries.data_validations.dataValidation))
        self.assertIn("CategoriasValidas",book.defined_names)
        self.assertEqual(monthly["A13"].value,"=DATE(Resumo!$B$6,12,1)")
        self.assertIn('DATE(YEAR(A13),MONTH(A13)+1,1)',monthly["B13"].value)
        self.assertEqual(monthly["D13"].value,"=B13-C13")
        self.assertEqual(monthly["G13"].value,"=SUM($D$2:D13)")
        self.assertEqual(budget["P2"].value,'=IF(OR(A2="",N2=""),"",N2-O2)')
        self.assertTrue(all(budget.cell(r,c).value is None for r in range(2,32) for c in range(2,14)))
        # The workbook remains a real editable spreadsheet after adding entries;
        # formula definitions are retained (openpyxl does not calculate formulas).
        import datetime
        entries["A2"]=datetime.date(2027,1,10);entries["C2"]="Salário";entries["D2"]=5500
        entries["A3"]=datetime.date(2027,1,11);entries["C3"]="Moradia";entries["E3"]=1200
        buf=io.BytesIO();book.save(buf)
        second=load_workbook(io.BytesIO(buf.getvalue()))
        self.assertEqual(second["Lançamentos"]["D2"].value,5500)
        self.assertEqual(second["Resumo"]["B9"].data_type,"f")
        self.assertEqual(second["Mensal"]["B2"].data_type,"f")
        self.assertNotIn("vba_archive",getattr(second,"__dict__",{})) if not hasattr(second,"vba_archive") else self.assertIsNone(second.vba_archive)

    def test_real_file_selected_root_and_no_overwrite(self):
        import zipfile
        from openpyxl import load_workbook
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"Downloads";root.mkdir()
            task=parse_spreadsheet("Crie uma planilha Excel financeira profissional em downloads")
            result=run_spreadsheet(task,{"roots":[str(root)]},threading.Event(),lambda:None,lambda s:None)
            path=root/"Controle Financeiro.xlsx"
            self.assertIn(str(path),result)
            with zipfile.ZipFile(path) as archive:self.assertIsNone(archive.testzip())
            book=load_workbook(path)
            self.assertEqual(book["Resumo"]["B4"].data_type,"f")
            cancel=threading.Event();cancel.set()
            with self.assertRaises(OperatorError):
                run_spreadsheet(task,{"roots":[str(root)]},cancel,lambda:None,lambda s:None)
            self.assertEqual(len(list(root.iterdir())),1)
