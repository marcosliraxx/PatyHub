"""Pesquisa no Google pelo navegador padrão do usuário, sem chamada de IA."""
import re
import urllib.parse
import webbrowser

from .operator_tools import OperatorError

_REQUEST = re.compile(
    r"(?i)\A\s*(?:(?:abra|abre|abrir)\s+(?:o\s+)?(?:meu\s+)?navegador\s*(?:,|\s+e)\s+)?"
    r"(?:pesquise|pesquisa|pesquisar|busque|procure)\s+no\s+google\s+(?:por\s+|sobre\s+)?"
    r"(?P<term>.+?)(?P<enter>\s*(?:,|\s+e)\s+(?:entre|acesse|abra)\s+(?:no\s+|o\s+)?site)?\s*[.!?]?\s*\Z"
)


def parse_search_task(objective):
    if not isinstance(objective, str) or len(objective) > 200:
        return None
    m = _REQUEST.fullmatch(objective)
    if not m:
        return None
    term = m.group("term").strip()
    # Pedidos compostos continuam com o planejamento normal.
    if not term or re.search(r"(?i)\s(e|depois)\s+(clique|digite|baixe|envie|faça|copie|salve|entre|abra)\b", term):
        return None
    return {"term": term, "enter": bool(m.group("enter"))}


def run_search_task(parsed, cancel, event, gate):
    gate()
    if cancel.is_set():
        raise OperatorError("Pesquisa cancelada.")
    url = "https://www.google.com/search?" + urllib.parse.urlencode({"q": parsed["term"]})
    if not webbrowser.open(url, new=2):
        raise OperatorError("O Windows não abriu o navegador padrão.")
    event("Pesquisa enviada ao seu navegador padrão.")
    result = "Abri a pesquisa do Google por “" + parsed["term"] + "” no seu navegador (sem IA)."
    if parsed["enter"]:
        result += " Ainda NÃO entrei no site: escolha o resultado na lista."
    return result
