"""Conservative intent routing for a single user-authored composer.

This is a routing hint only. Actual operator/mission scope and consent are
verified again by the executor. Model replies never enter this endpoint.
"""
from __future__ import annotations

import re
import unicodedata


def normalize(text):
    if not isinstance(text,str):return ""
    text=text.strip()
    text=re.sub(r"(?i)^\s*(?:oi[,:!]?\s+)?(?:paty|pati)[,:!]?\s+","",text)
    text=re.sub(r"(?i)^\s*(?:por favor[,]?\s+|pode\s+|quero que (?:tu |você |voce )?)","",text)
    return text.strip()


def command_route(text):
    from .local_commands import parse_command
    from .local_calculator import parse_calculator_task
    from .local_search import parse_search_task
    from .documents import parse_document
    from .spreadsheets import parse_spreadsheet
    normalized=normalize(text)
    from .instant_answers import kind as instant_kind
    if instant_kind(normalized):return {"local":True,"route":"instant","objective":normalized}
    if not normalized or len(normalized)>12000:return {"local":False,"route":"chat","conversation_only":True}
    plain="".join(ch for ch in unicodedata.normalize("NFD",normalized.lower()) if unicodedata.category(ch)!="Mn")
    # Explicitly conversational, hypothetical or negated instructions are not action requests.
    if re.search(r"\b(?:nao (?:execute|executar|mexa|mexer|abra|crie|faca|salve|envie|rode|altere|pesquise|busque|encontre|ache|localize)|apenas (?:explique|planeje|sugira|me diga)|somente (?:explique|planeje|sugira|me diga)|sem (?:executar|mexer|alterar|criar arquivos))\b",plain):
        return {"local":False,"route":"chat","conversation_only":True}
    if re.match(r"^(?:como|por que|porque|o que|qual|quais|devo|e se|me explique|explique|me ensine|ensine|sugira|planeje|me diga)\b",plain):
        return {"local":False,"route":"chat","conversation_only":True}
    known=any(f(normalized) is not None for f in (parse_command,parse_calculator_task,parse_search_task,parse_document,parse_spreadsheet))
    if known:
        from .operator_run import basic_local_task
        return {"local":True,"route":"computer","objective":normalized,"basic":basic_local_task(normalized)}
    action=re.match(r"^(?:abra|abre|abrir|acesse|acessa|entre|clique|digite|pesquise|pesquisa|pesquisar|busque|busca|procure|encontre|encontra|encontrar|ache|acha|achar|localize|localiza|localizar|organize|crie|cria|criar|gere|gerar|salve|salva|salvar|escreva|edite|altere|mova|copie|execute|executa|use|utilize|calcule|instale|desinstale|rode|faça|faca)\b",plain)
    concrete=re.search(r"\b(?:computador|windows|navegador|calculadora|bloco de notas|paint|pasta|pastas|arquivo|arquivos|documento word|docx|planilha|excel|pdf|pptx|powerpoint|desktop|area de trabalho|site|programa|aplicativo|google|youtube|internet|web|olx|mercado livre)\b",plain)
    if action and concrete:return {"local":False,"route":"computer","objective":normalized}
    return {"local":False,"route":"chat"}
