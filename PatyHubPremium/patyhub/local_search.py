"""Visible, bounded public search. The query is supplied by the user, not a model."""
import re
import time
import urllib.parse
from .operator_tools import OperatorError,OperatorSession,_typed
from .sandbox_runtime.browser_stream import gate as browser_gate

_REQUEST = re.compile(
    r"(?i)\A\s*(?:(?:abra|abre|abrir)\s+(?:o\s+)?(?:meu\s+)?navegador(?:\s+na\s+(?:minha\s+)?tela)?"
    r"\s*(?:,\s*|\s+e\s+)(?:(?:acesse|entre\s+no|abra)\s+(?:o\s+)?google\s*(?:,\s*|\s+e\s+))?)?"
    r"(?:pesquise|pesquisa|pesquisar|busque|procure)\s+(?:no\s+google|na\s+internet|na\s+web)\s+(?:por\s+|sobre\s+)?"
    r"(?P<term>.+?)(?P<enter>\s*(?:,|\s+e)\s+(?:entre|acesse|abra)\s+(?:no\s+|o\s+)?site)?\s*[.!?]?\s*\Z"
)
_EXPLICIT = re.compile(r"(?i)\A\s*(?:abra|abre|abrir)\s+(?:o\s+)?(?:meu\s+)?navegador(?:\s+na\s+(?:minha\s+)?tela)?\s*(?:,\s*|\s+e\s+)(?:acesse|entre\s+no|abra)\s+(?:o\s+)?google\s*(?:,\s*|\s+e\s+)(?:pesquise|pesquisa|busque|procure)\s+(?:por\s+|sobre\s+)?(?P<term>.+?)\s*[.!?]?\s*\Z")
_PUBLIC_GOOGLE="https://www.google.com/"
_COMPOUND=re.compile(r"(?i)(?:\s(?:e|depois|em seguida)\s+(?:clique|digite|baixe|envie|faça|faca|copie|salve|entre|abra|compare|compara|resuma|resume|crie|cria|organize|traga|liste|gere|monte)\b|[,;.]\s*(?:compare|compara|resuma|resume|crie|cria|organize|traga|liste|gere|monte)\b)")
def parse_search_task(objective):
    if not isinstance(objective,str) or len(objective)>240:return None
    m=_REQUEST.fullmatch(objective) or _EXPLICIT.fullmatch(objective)
    if not m:return None
    term=m.group("term").strip()
    if not term or _COMPOUND.search(term) or "\n" in term:return None
    return {"term":term,"enter":bool(m.groupdict().get("enter"))}

def run_search_task(parsed,cancel,event,gate,session_factory=OperatorSession,display_seconds=12):
    term=_typed(parsed["term"],240)
    gate()
    if cancel.is_set():raise OperatorError("Pesquisa cancelada.")
    event("Abrindo navegador dedicado visível, sem utilizar seu perfil pessoal.")
    with session_factory({"mode":"browser","start_url":_PUBLIC_GOOGLE,"allow_search":True},cancel=cancel) as session:
        # Fixed operation; the term is never taken from page data or a model.
        gate()
        generation=browser_gate.generation
        def checked():
            gate()
            if cancel.is_set():raise OperatorError("Pesquisa cancelada.")
            if browser_gate.blind or generation!=browser_gate.generation:
                raise OperatorError("Controle manual ativo; pesquisa interrompida.")
        url=session.search_public_google(term,checked,event)
        event("Página de resultados confirmada. A janela ficará visível por alguns segundos.")
        until=time.monotonic()+display_seconds
        while time.monotonic()<until:
            checked()
            if cancel.wait(min(0.25,max(0,until-time.monotonic()))):break
        checked()
    result="Pesquisa realizada no navegador visível por “"+term+"”. Resultados: "+url
    if parsed["enter"]:result+=" Ainda NÃO entrei no site: escolha um resultado na página."
    return result
