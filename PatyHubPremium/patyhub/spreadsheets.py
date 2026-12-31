"""Create real formula-driven XLSX workbooks in authorized local folders.

The financial workbook is a deterministic template; no account balances or
personal transactions are invented, no macros run, and no provider call is made.
"""
import datetime
import io
import re
import unicodedata
from .operator_tools import OperatorError
from .local_commands import _root

ROWS = 500
MONEY = '"R$" #,##0.00;[Red]-"R$" #,##0.00'
CATEGORIES = (
    "Salário", "Vendas", "Serviços prestados", "Outras receitas",
    "Moradia", "Contas e serviços", "Alimentação", "Transporte",
    "Saúde", "Educação", "Lazer", "Impostos e taxas", "Fornecedores",
    "Equipamentos", "Assinaturas", "Dívidas", "Investimentos", "Outros",
)
CATEGORY_ROWS = 30
_DESTINATIONS = {"area de trabalho":"Desktop","desktop":"Desktop","documentos":"Documents","downloads":"Downloads"}

_FEATURES = (
    "dashboard financeiro", "painel financeiro", "painel de controle",
    "formulas automaticas", "validacao de dados", "formatacao condicional",
    "receitas e despesas", "controle de categorias", "orcamento mensal", "resumo mensal",
    "fluxo de caixa", "saldo acumulado", "graficos", "formulas", "dashboard",
    "painel", "indicadores", "categorias", "orcamento", "saldo", "lancamentos",
    "tabelas", "filtros", "relatorios", "formatacao", "validacoes", "resumo",
)
_FEATURE_PATTERN = r"(?:%s)" % "|".join(re.escape(x) for x in _FEATURES)
_QUALIFIER = r"(?:mensal|anual|pessoal|domestico|familiar|empresarial|simples|completo|completa|profissional|avancado|avancada)"
_PURPOSE = (
    r"(?:de\s+|para\s+)?(?:controle\s+financeiro|gestao\s+financeira|financeir[ao]|"
    r"controle\s+(?:de\s+)?(?:receitas e despesas|despesas|gastos)|"
    r"(?:receitas e despesas|despesas|gastos)|orcamento(?:\s+mensal|\s+pessoal|\s+domestico)?|fluxo de caixa)"
)

def parse_spreadsheet(objective):
    if not isinstance(objective,str) or len(objective)>1000:
        return None
    clean="".join(c for c in unicodedata.normalize("NFD",objective.lower().strip()) if unicodedata.category(c)!="Mn")
    match=re.fullmatch(r"(?:crie|cria|criar|gere|gerar|monte|montar|faca)\s+(?:(?:uma|um)\s+)?(?:planilha\s+(?:excel\s+|xlsx\s+)?|(?:excel|xlsx)\s+)(.+?)\s*[.!]?",clean)
    if not match:return None
    content=match.group(1).rstrip(" .!")
    # Optional explicit macro-free qualifier is a supported plain XLSX request.
    content=re.sub(r"\bsem\s+(?:macros?|vba)\b","",content)
    content=re.sub(r"\s+"," ",content).strip()
    # Create a template only. Reject chains, macros, overwrites, private datasets,
    # unrestricted destinations and instructions we cannot implement directly.
    if re.search(r"\b(?:sobrescrev\w*|apagu\w*|exclu\w*|envie|publique|compartilhe|depois|em seguida|existente|meus dados|meus extratos|meus arquivos|xlsm|macros?|vba|edite|altere|importe|execute)\b",content):return None
    target="Desktop"
    target_match=re.search(r"(?:\s+e\s+(?:poe|ponha|coloque|salve|grave)\s+|\s+)(?:na|no|em)\s+(?:(?:minha|meus|pasta)\s+)?(area de trabalho|desktop|documentos|downloads)\s*$",content)
    if target_match:
        target=_DESTINATIONS[target_match.group(1)]
        content=content[:target_match.start()].strip()
    year=None
    years=list(re.finditer(r"\s+(?:para\s+o\s+ano\s+de\s+|para\s+|ano\s+|de\s+|em\s+)(20\d{2}|2100)\b",content))
    # The explicit forms above are intentionally narrow; allow one analysis year.
    if years:
        if len(years)!=1:return None
        yr=years[0];year=int(yr.group(1));content=(content[:yr.start()]+content[yr.end():]).strip()
    # Recognize a list of features this real workbook actually has.
    pattern=_PURPOSE+r"(?:\s+"+_QUALIFIER+r")*"+r"(?:\s+com\s+"+_FEATURE_PATTERN+r"(?:(?:\s*,\s*|\s+e\s+)"+_FEATURE_PATTERN+r")*)?"
    if not re.fullmatch(pattern,content.strip()):return None
    task={"kind":"finance","root":target}
    if year is not None:task["year"]=year
    return task


def financial_workbook(year=None):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.worksheet.table import Table, TableStyleInfo
        from openpyxl.workbook.defined_name import DefinedName
        from openpyxl.formatting.rule import CellIsRule, FormulaRule
        from openpyxl.chart import BarChart, LineChart, Reference
        from openpyxl.utils import get_column_letter
        from openpyxl.workbook.properties import CalcProperties
    except ImportError as exc:
        raise OperatorError("O componente Excel do Estúdio não está instalado. Execute a opção de reparar componentes do instalador.") from exc
    if isinstance(year,dict):year=year.get("year")
    year = datetime.date.today().year if year is None else year
    if type(year) is not int or not 2000<=year<=2100:
        raise OperatorError("O ano da planilha deve estar entre 2000 e 2100.")
    book=Workbook()
    book.calculation=CalcProperties(calcMode="auto",fullCalcOnLoad=True,forceFullCalc=True)
    summary=book.active;summary.title="Resumo"
    entries=book.create_sheet("Lançamentos")
    monthly=book.create_sheet("Mensal")
    budget=book.create_sheet("Orçamento")
    categories=book.create_sheet("Categorias")
    guide=book.create_sheet("Guia")
    teal="155E75"; navy="1E3A5F"; pale="E0F2FE"; green="DCFCE7"; red="FEE2E2"; yellow="FFF7D6"
    dark_red=Font(color="991B1B")
    red_fill=PatternFill("solid",fgColor=red)
    green_fill=PatternFill("solid",fgColor=green)
    input_fill=PatternFill("solid",fgColor=pale)

    def header(sheet, row=1):
        for cell in sheet[row]:
            cell.fill=PatternFill("solid",fgColor=teal)
            cell.font=Font(color="FFFFFF",bold=True)
            cell.alignment=Alignment(vertical="center",wrap_text=True)
        sheet.row_dimensions[row].height=30

    def dv(sheet, kind, cell_range, error, operator=None, formula1=None, formula2=None):
        v=DataValidation(type=kind,operator=operator,formula1=formula1,formula2=formula2,allow_blank=True)
        v.showErrorMessage=True;v.errorStyle="stop";v.errorTitle="Valor inválido";v.error=error
        sheet.add_data_validation(v);v.add(cell_range)
        return v

    def money(sheet,cols,first,last):
        for r in range(first,last+1):
            for col in cols:sheet.cell(r,col).number_format=MONEY

    def neg(sheet,ref):
        sheet.conditional_formatting.add(ref,CellIsRule(operator="lessThan",formula=["0"],fill=red_fill,font=dark_red))
        sheet.conditional_formatting.add(ref,CellIsRule(operator="greaterThanOrEqual",formula=["0"],fill=green_fill))

    # Movements: blank and editable, with a real filterable Excel table and
    # validations. All totals below refer to the table rather than fixed cells.
    entries.append(["Data","Descrição","Categoria","Receita (R$)","Despesa (R$)","Observação"])
    for _ in range(ROWS):entries.append([None]*6)
    last=ROWS+1
    table=Table(displayName="Movimentos",ref=f"A1:F{last}")
    table.tableStyleInfo=TableStyleInfo(name="TableStyleMedium2",showFirstColumn=False,showLastColumn=False,showRowStripes=True,showColumnStripes=False)
    entries.add_table(table);entries.freeze_panes="D2"
    for col,width in zip("ABCDEF",(15,38,25,20,20,40)):entries.column_dimensions[col].width=width
    for i in range(2,last+1):entries[f"A{i}"].number_format="dd/mm/yyyy"
    money(entries,(4,5),2,last)
    dv(entries,"decimal",f"D2:E{last}","Informe um valor maior ou igual a zero.","greaterThanOrEqual","0")
    dv(entries,"date",f"A2:A{last}","Informe uma data válida entre 2000 e 2100.","between","DATE(2000,1,1)","DATE(2100,12,31)")
    dv(entries,"list",f"C2:C{last}","Escolha uma categoria cadastrada.",formula1="CategoriasValidas")
    entries.conditional_formatting.add(f"A2:F{last}",FormulaRule(
        formula=['AND(OR($D2>0,$E2>0),OR($A2="",$C2="",AND($D2>0,$E2>0)))'],
        fill=PatternFill("solid",fgColor=yellow)))

    # Named range (cross-sheet list validation compatible with Excel).
    categories.append(["Categoria","Orientação"])
    for i in range(CATEGORY_ROWS):
        categories.append([CATEGORIES[i] if i<len(CATEGORIES) else None,
                           "Personalize antes de lançar." if i>=len(CATEGORIES) else None])
        categories[f"A{i+2}"].fill=input_fill
    categories.column_dimensions["A"].width=27;categories.column_dimensions["B"].width=36
    categories.freeze_panes="A2"
    book.defined_names.add(DefinedName("CategoriasValidas",attr_text=f"'Categorias'!$A$2:$A${CATEGORY_ROWS+1}"))
    dv(categories,"custom",f"A2:A{CATEGORY_ROWS+1}","Use categorias com nomes exclusivos.",
       formula1=f'OR(A2="",COUNTIF($A$2:$A${CATEGORY_ROWS+1},A2)=1)')

    # Summary keeps the original all-time totals. Year-specific figures use
    # explicit date boundaries so undated entries are not silently assigned.
    summary.append(["CONTROLE FINANCEIRO","Valores (R$)"])
    summary.append(["Total de receitas (todas)","=SUM(Movimentos[Receita (R$)])"])
    summary.append(["Total de despesas (todas)","=SUM(Movimentos[Despesa (R$)])"])
    summary.append(["Saldo (todas)","=B2-B3"])
    summary.append(["Como usar","Preencha Lançamentos e os valores planejados em Orçamento."])
    summary.append(["Ano de análise",year])
    summary.append(["Receitas do ano","=SUM(Mensal!B2:B13)"])
    summary.append(["Despesas do ano","=SUM(Mensal!C2:C13)"])
    summary.append(["Saldo do ano","=B7-B8"])
    summary.append(["Orçamento anual",'=IF(COUNT(Mensal!E2:E13)=0,"",SUM(Mensal!E2:E13))'])
    summary.append(["Diferença vs orçamento",'=IF(B10="","",B10-B8)'])
    summary.append(["Receitas sem data",'=SUMIF(Movimentos[Data],"",Movimentos[Receita (R$)])'])
    summary.append(["Despesas sem data",'=SUMIF(Movimentos[Data],"",Movimentos[Despesa (R$)])'])
    summary.append(["Atenção","Os gráficos usam apenas lançamentos datados no ano escolhido."])
    summary.column_dimensions["A"].width=32;summary.column_dimensions["B"].width=52
    money(summary,(2,),2,4);money(summary,(2,),7,13)
    summary["B6"].fill=input_fill;summary["B6"].number_format="0";summary.freeze_panes="A2"
    dv(summary,"whole","B6","Informe um ano de 2000 a 2100.","between","2000","2100")
    for i in (5,14):
        summary[f"B{i}"].alignment=Alignment(wrap_text=True);summary.row_dimensions[i].height=38
    for i in (4,9,11):summary[f"A{i}"].font=Font(bold=True);summary[f"B{i}"].font=Font(bold=True)
    neg(summary,"B4");neg(summary,"B9");neg(summary,"B11")

    # Monthly cash-flow and budget comparison. The year selector drives month
    # boundaries, including December -> January of the next year.
    monthly.append(["Mês","Receitas (R$)","Despesas (R$)","Saldo (R$)",
                    "Orçamento (R$)","Diferença vs orçamento (R$)","Saldo acumulado (R$)"])
    for month in range(1,13):
        r=month+1;bc=get_column_letter(r)
        start=f"A{r}";end=f"DATE(YEAR(A{r}),MONTH(A{r})+1,1)"
        budget_range=f"'Orçamento'!{bc}2:{bc}{CATEGORY_ROWS+1}"
        monthly.append([f"=DATE(Resumo!$B$6,{month},1)",
            f'=SUMIFS(Movimentos[Receita (R$)],Movimentos[Data],">="&{start},Movimentos[Data],"<"&{end})',
            f'=SUMIFS(Movimentos[Despesa (R$)],Movimentos[Data],">="&{start},Movimentos[Data],"<"&{end})',
            f"=B{r}-C{r}",
            f'=IF(COUNT({budget_range})=0,"",SUM({budget_range}))',
            f'=IF(E{r}="","",E{r}-C{r})',f"=SUM($D$2:D{r})"])
        monthly[f"A{r}"].number_format="mmm/yyyy"
    money(monthly,range(2,8),2,13)
    for col,width in zip("ABCDEFG",(16,20,20,20,20,28,25)):monthly.column_dimensions[col].width=width
    monthly.freeze_panes="B2";neg(monthly,"D2:D13");neg(monthly,"F2:F13");neg(monthly,"G2:G13")

    # User-entered monthly category targets, annual actuals and differences.
    month_names=("Jan","Fev","Mar","Abr","Mai","Jun","Jul","Ago","Set","Out","Nov","Dez")
    budget.append(["Categoria",*month_names,"Planejado anual","Realizado anual","Diferença"])
    for i in range(CATEGORY_ROWS):
        r=i+2; budget.append([
            f'=IF(Categorias!A{r}="","",Categorias!A{r})',*([None]*12),
            f'=IF(COUNT(B{r}:M{r})=0,"",SUM(B{r}:M{r}))',
            f'=IF(A{r}="","",SUMIFS(Movimentos[Despesa (R$)],Movimentos[Categoria],A{r},Movimentos[Data],">="&DATE(Resumo!$B$6,1,1),Movimentos[Data],"<"&DATE(Resumo!$B$6+1,1,1)))',
            f'=IF(OR(A{r}="",N{r}=""),"",N{r}-O{r})'])
        for col in range(2,14):budget.cell(r,col).fill=input_fill
    dv(budget,"decimal",f"B2:M{CATEGORY_ROWS+1}","Informe um orçamento maior ou igual a zero.",
       "greaterThanOrEqual","0")
    money(budget,range(2,17),2,CATEGORY_ROWS+1)
    budget.column_dimensions["A"].width=28
    for col in range(2,17):budget.column_dimensions[get_column_letter(col)].width=18 if col<=13 else 23
    budget.freeze_panes="B2";neg(budget,f"P2:P{CATEGORY_ROWS+1}")

    # Real embedded Excel charts, driven by live monthly formula ranges.
    income=BarChart();income.type="col";income.grouping="clustered"
    income.title="Receitas e despesas por mês";income.y_axis.title="R$";income.x_axis.title="Mês"
    income.add_data(Reference(monthly,min_col=2,max_col=3,min_row=1,max_row=13),titles_from_data=True)
    income.set_categories(Reference(monthly,min_col=1,min_row=2,max_row=13))
    income.width=21;income.height=11
    summary.add_chart(income,"D2")
    flow=LineChart();flow.title="Saldo acumulado";flow.y_axis.title="R$";flow.x_axis.title="Mês"
    flow.add_data(Reference(monthly,min_col=7,max_col=7,min_row=1,max_row=13),titles_from_data=True)
    flow.set_categories(Reference(monthly,min_col=1,min_row=2,max_row=13))
    flow.width=21;flow.height=11;summary.add_chart(flow,"D23")

    guide.append(["GUIA RÁPIDO","Instrução"])
    for label,desc in [
        ("1. Ano","Em Resumo, escolha o ano da análise. Os totais gerais incluem todos os lançamentos."),
        ("2. Lançamentos",f"Preencha os campos da tabela Movimentos ({ROWS} linhas preparadas). Use uma linha por receita ou despesa; informe data e categoria. Em amarelo aparecem linhas com informação faltando ou dois valores."),
        ("3. Categorias","Edite ou adicione rótulos únicos nas linhas disponíveis antes dos lançamentos; mudar um rótulo não altera lançamentos já escritos."),
        ("4. Orçamento","Preencha os valores planejados de despesas de cada categoria e mês nas células azuis. Sem valores planejados, os indicadores de diferença permanecem vazios."),
        ("5. Mensal","Visualize receitas, despesas, saldo, orçamento e acumulado. Despesas sem data ficam fora do período; confira o Resumo."),
        ("6. Extensão","Acrescente novas linhas à tabela Movimentos pelo Excel; fórmulas de totais usam referências da tabela. Revise as validações ao ampliá-la."),
        ("7. Dados","Modelo em branco: nenhuma movimentação foi inventada e nenhuma conta foi consultada. Valores são em BRL (R$)."),
        ("8. Fórmulas","O Excel recalcula fórmulas e gráficos ao abrir. Não inclui VBA, macros, conexões externas nem importações automáticas."),
    ]:guide.append([label,desc])
    guide.column_dimensions["A"].width=25;guide.column_dimensions["B"].width=95
    for row in range(2,guide.max_row+1):
        guide[f"B{row}"].alignment=Alignment(wrap_text=True,vertical="center");guide.row_dimensions[row].height=48
    for sheet in (summary,entries,monthly,budget,categories,guide):
        header(sheet)
        sheet.sheet_view.showGridLines=False
        sheet.sheet_properties.tabColor=navy if sheet is summary else teal
    out=io.BytesIO();book.save(out);return out.getvalue()


def run_spreadsheet(task,scope,cancel,gate,event):
    root=_root(scope,task["root"])
    gate()
    if cancel.is_set():raise OperatorError("Criação cancelada.")
    event("Criando a planilha Excel financeira com fórmulas, orçamento e gráficos, sem depender de IA.")
    data=financial_workbook(task.get("year"))
    for n in range(1,1001):
        name="Controle Financeiro.xlsx" if n==1 else f"Controle Financeiro ({n}).xlsx"
        path=root/name
        gate()
        if cancel.is_set():raise OperatorError("Criação cancelada.")
        if _root(scope,task["root"])!=root:raise OperatorError("A pasta autorizada mudou.")
        from .computer_mode import permitted_path
        if not permitted_path(scope,path):raise OperatorError("O destino está excluído pelas Regras ou é protegido.")
        try:
            with path.open("xb") as f:f.write(data)
        except FileExistsError:continue
        event("Planilha criada na pasta autorizada.")
        return f"Planilha Excel criada: {path}. Modelo em branco com {ROWS} lançamentos preparados, receitas/despesas, orçamento por categoria, análise mensal e dashboard com gráficos. O Excel recalcula as fórmulas ao abrir."
    raise OperatorError("Já existem muitos arquivos com esse nome.")
