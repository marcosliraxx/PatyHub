import io
import unittest
from patyhub.storage.studio import render,_spreadsheet_cell
from patyhub.store import StoreError

class StudioNumbers(unittest.TestCase):
    def test_native_numeric_cells_for_formulas(self):
        from openpyxl import load_workbook
        book=load_workbook(io.BytesIO(render("Caixa","Item;Valor\nA;1200\nB;1500,50\nTotal;=SUM(B2:B3)","xlsx")))
        sheet=book.active
        self.assertEqual(sheet["B2"].value,1200)
        self.assertEqual(sheet["B3"].value,1500.5)
        self.assertEqual(sheet["B4"].value,"=SUM(B2:B3)")
        self.assertEqual(sheet["B2"].data_type,"n")
    def test_preserve_identifier_and_limit_formula(self):
        self.assertEqual(_spreadsheet_cell("00123"),"00123")
        self.assertEqual(_spreadsheet_cell("-1.25"),-1.25)
        with self.assertRaises(StoreError):
            _spreadsheet_cell("=HYPERLINK(\"https://example.com\")")
