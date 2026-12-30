"""Create genuine XLSX workbooks without opening the desktop or requiring an LLM."""
import io
import re
import unicodedata
from .operator_tools import OperatorError
from .local_commands import _root

def parse_spreadsheet(objective):
    if not isinstance(objective,str) or len(objective)>1000:
        return None
    clean="".join(c for c in unicodedata.normalize("NFD",objective.lower().strip()) if unicodedata.category(c)!="Mn")
    match=re.fullmatch(r"(?:crie|cria|criar|gere|gerar|monte|montar|faca)\s+(?:(?:uma|um)\s+)?(?:planilha\s+(?:excel\s+|xlsx\s+)?|(?:excel|xlsx)\s+)(.+?)\s*[.!]?",clean)
    if not match:return None
    content=match.group(1)
    # Scope: create a new workbook, never silently interpret a request to edit,
    # share or overwrite existing files, or chain additional operations.
    if re.search(r"\b(?:sobrescrev\w*|apagu\w*|exclu\w*|envie|publique|compartilhe|depois|em seguida|existente|meus dados|meus extratos|meus arquivos)\b",content):return None
    target="Desktop"
    target_match=re.search(r"(?:\s+e\s+(?:poe|ponha|coloque|salve|grave)\s+|\s+)(?:na|no|em)\s+(?:(?:minha|meus|pasta)\s+)?(area de trabalho|desktop|documentos|downloads)\s*$",content)
    if target_match:
        target={"area de trabalho":"Desktop","desktop":"Desktop","documentos":"Documents","downloads":"Downloads"}[target_match.group(1)]
        content=content[:target_match.start()].strip()
    if not re.fullmatch(r"(?:de\s+|para\s+)?(?:controle\s+financeiro|controle\s+(?:de\s+)?(?:receitas e despesas|despesas|gastos)|orcamento\s+(?:mensal|pessoal|domestico)|fluxo de caixa)(?:\s+(?:mensal|pessoal|domestico|simples))?",content.strip()):return None
    return {"kind":"finance","root":target}

def financial_workbook():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.worksheet.table import Table,TableStyleInfo
    except ImportError as exc:
        raise OperatorError("O componente Excel do Estúdio não está instalado. Execute a opção de reparar componentes do instalador.") from exc
    book=Workbook()
    summary=book.active;summary.title="Resumo"
    entries=book.create_sheet("Lançamentos")
    entries.append(["Data","Descrição","Categoria","Receita (R$)","Despesa (R$)","Observação"])
    for _ in range(100):entries.append([None]*6)
    table=Table(displayName="Movimentos",ref="A1:F101")
    table.tableStyleInfo=TableStyleInfo(name="TableStyleMedium2",showFirstColumn=False,showLastColumn=False,showRowStripes=True,showColumnStripes=False)
    entries.add_table(table);entries.freeze_panes="A2"
    for col,width in zip("ABCDEF",(15,36,24,19,19,36)):entries.column_dimensions[col].width=width
    money='"R$" #,##0.00;[Red]-"R$" #,##0.00'
    for i in range(2,102):
        entries[f"A{i}"].number_format="dd/mm/yyyy"
        for col in "DE":entries[f"{col}{i}"].number_format=money
    validation=DataValidation(type="decimal",operator="greaterThanOrEqual",formula1="0",allow_blank=True)
    validation.showErrorMessage=True;validation.error="Informe um valor maior ou igual a zero."
    entries.add_data_validation(validation);validation.add("D2:E101")
    summary.append(["CONTROLE FINANCEIRO","Valores (R$)"])
    summary.append(["Total de receitas","=SUM(Movimentos[Receita (R$)])"])
    summary.append(["Total de despesas","=SUM(Movimentos[Despesa (R$)])"])
    summary.append(["Saldo","=B2-B3"])
    summary.append(["Como usar","Preencha a aba Lançamentos. Os totais atualizam automaticamente."])
    summary.column_dimensions["A"].width=27;summary.column_dimensions["B"].width=72
    for i in range(2,5):summary[f"B{i}"].number_format=money
    summary["B5"].alignment=Alignment(wrap_text=True);summary.row_dimensions[5].height=34
    for sheet in (summary,entries):
        for cell in sheet[1]:
            cell.fill=PatternFill("solid",fgColor="155E75");cell.font=Font(color="FFFFFF",bold=True)
    summary["A4"].font=Font(bold=True);summary["B4"].font=Font(bold=True)
    out=io.BytesIO();book.save(out);return out.getvalue()

def run_spreadsheet(task,scope,cancel,gate,event):
    root=_root(scope,task["root"])
    event("Criando planilha Excel de controle financeiro diretamente, sem depender de IA.")
    data=financial_workbook()
    for n in range(1,1001):
        name="Controle Financeiro.xlsx" if n==1 else f"Controle Financeiro ({n}).xlsx"
        path=root/name
        gate()
        if cancel.is_set():raise OperatorError("Criação cancelada.")
        _root(scope,task["root"])
        from .computer_mode import permitted_path
        if not permitted_path(scope,path):raise OperatorError("O destino está excluído pelas Regras ou é protegido.")
        try:
            with path.open("xb") as f:f.write(data)
        except FileExistsError:continue
        event("Planilha criada na pasta autorizada.")
        return f"Planilha Excel criada: {path}. Inclui receitas, despesas, saldo automático e campos para 100 lançamentos."
    raise OperatorError("Já existem muitos arquivos com esse nome.")
