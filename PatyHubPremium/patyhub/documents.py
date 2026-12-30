"""Escreve trabalhos com as IAs autorizadas e salva um .docx de verdade."""
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from .operator_tools import OperatorError
from .providers import call_provider

_REQUEST = re.compile(
    r"(?is)\A\s*(?:crie|cria|faça|faca|escreva|gere|monte)\s+(?:um|uma)\s+"
    r"(trabalho(?:\s+de\s+tcc)?|tcc|documento|relatório|relatorio|artigo|redação|redacao)\s+"
    r"(?:sobre|com o tema)\s+(.{3,150}?)\s+(?:em|no)\s+(?:um\s+)?(?:word|docx)\b.{0,200}\Z")
_WORD_FIRST = re.compile(
    r"(?is)\A\s*(?:paty[,!:]?\s+)?(?:crie|cria|criar|faça|faca|escreva|gere|monte)\s+(?:(?:um|uma)\s+)?"
    r"(documento|relatório|relatorio|artigo|trabalho|lista)\s+(?:em\s+|no\s+)?(?:word|docx)\b"
    r"(?:\s+(?:sobre|com(?:\s+o\s+tema)?|de))?\s+(.{3,1250})\Z")
_LONG = ["Resumo", "1 Introdução", "2 Fundamentação teórica", "3 Metodologia",
         "4 Desenvolvimento e discussão", "5 Considerações finais"]
_SHORT = ["1 Introdução", "2 Desenvolvimento", "3 Conclusão"]
_SYSTEM = ("Você é redator acadêmico. Escreva em português do Brasil, em texto corrido, sem Markdown "
           "e sem repetir o título da seção. Nunca invente citações, autores, números ou referências.")


def parse_document(objective):
    m = (_REQUEST.match(objective) or _WORD_FIRST.match(objective)) if isinstance(objective, str) else None
    if not m:
        return None
    return {"kind": m.group(1).lower(), "topic": m.group(2).strip(" \"'")}


def _write_section(pairs, prompt, cancel, gate, event, call_text=None):
    if call_text is not None:
        gate()
        try:
            answer=call_text(_SYSTEM,prompt)
            if answer and answer.strip():return answer.strip()
            raise OperatorError("Nenhuma IA autorizada respondeu ao documento.")
        except OperatorError:raise
        except Exception as exc:raise OperatorError(str(exc)) from None
    # Serviços remotos primeiro; o modelo local pequeno fica como último recurso.
    ordered = sorted(pairs, key=lambda x: "localhost" in x[0].get("url", "") or "127.0.0.1" in x[0].get("url", ""))
    error = "nenhuma IA disponível"
    for attempt in range(2):
        for provider, secret in ordered:
            gate()
            if cancel.is_set():
                raise OperatorError("Documento cancelado.")
            try:
                text = call_provider(provider, secret, _SYSTEM, prompt, cancel)
                if text.strip():
                    return text.strip()
            except Exception as exc:
                error = str(exc)
                event(f"{provider.get('name')}: {error} Tentando outra opção.")
        if attempt == 0 and cancel.wait(20):
            break
    raise OperatorError("As IAs autorizadas não responderam: " + error)


def _paragraph(text, style="Normal", page_break=False):
    clean = escape(re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd]", "", text))
    brk = "<w:pageBreakBefore/>" if page_break else ""
    return (f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{brk}</w:pPr>'
            f'<w:r><w:t xml:space="preserve">{clean}</w:t></w:r></w:p>')


def save_docx(path, title, sections):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = _paragraph(title.upper(), "Title") + _paragraph("[Nome do autor · Instituição · Cidade · Ano]", "Title")
    for number, (heading, text) in enumerate(sections):
        body += _paragraph(heading, "Heading1", number == 0)
        body += "".join(_paragraph(line.strip().lstrip("#* ")) for line in text.split("\n") if line.strip())
    body += ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1701" w:left="1701" '
             'w:bottom="1134" w:right="1134" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')

    def style(name, label, ppr, size=24, bold=False):
        return (f'<w:style w:type="paragraph" w:styleId="{name}"><w:name w:val="{label}"/><w:pPr>{ppr}</w:pPr>'
                f'<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
                f'{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/></w:rPr></w:style>')

    styles = (f'<w:styles {ns}>'
              + style("Normal", "Normal", '<w:spacing w:line="360" w:lineRule="auto"/><w:ind w:firstLine="709"/><w:jc w:val="both"/>')
              + style("Title", "Title", '<w:spacing w:before="2400"/><w:jc w:val="center"/>', 28, True)
              + style("Heading1", "heading 1", '<w:spacing w:before="360" w:after="240"/><w:outlineLvl w:val="0"/>', 24, True)
              + "</w:styles>")
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml."
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    package = "http://schemas.openxmlformats.org/package/2006/"
    files = {
        "[Content_Types].xml": f'<Types xmlns="{package}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{kind}document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{kind}styles+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{package}relationships"><Relationship Id="rId1" Type="{rel}officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": f'<Relationships xmlns="{package}relationships"><Relationship Id="rId1" Type="{rel}styles" Target="styles.xml"/></Relationships>',
        "word/document.xml": f"<w:document {ns}><w:body>{body}</w:body></w:document>",
        "word/styles.xml": styles,
    }
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as out:
        for name, data in files.items():
            out.writestr(name, data)


def run_document(task, scope, pairs, cancel, gate, event, call_text=None):
    from .local_commands import _root
    desk = _root(scope, "Desktop")
    topic = task["topic"]
    names = _LONG if ("tcc" in task["kind"] or "trabalho" in task["kind"]) else (["Ideias e próximos passos"] if re.search(r"(?i)lista|ideias",topic) else _SHORT)
    base = re.sub(r"[^\w -]", "", topic)[:60].strip() or "Trabalho"
    sections, failure = [], None
    for number, name in enumerate(names, 1):
        event(f"Escrevendo {number}/{len(names)}: {name}")
        size = "150 a 250" if name == "Resumo" or len(names)==1 else "500 a 800"
        prompt = f"Tema: {topic}\nSeções do trabalho: {', '.join(names)}\nEscreva somente a seção “{name}”, com {size} palavras."
        try:
            sections.append((name, _write_section(pairs, prompt, cancel, gate, event,call_text)))
        except OperatorError as exc:
            if cancel.is_set() or not sections:
                raise
            failure = str(exc)
            break
    if len(names)>1:sections.append(("Referências", "Pendente: inclua somente fontes que você consultou e conferiu."))
    suffix = " INCOMPLETO" if failure else ""
    path, n = desk / f"{base}{suffix}.docx", 1
    while path.exists():
        n += 1
        path = desk / f"{base}{suffix} ({n}).docx"
    gate()
    from .computer_mode import permitted_path
    desk=_root(scope,"Desktop")
    if not permitted_path(scope,path):raise OperatorError("O destino está excluído pelas Regras ou é protegido.")
    save_docx(path, topic, sections)
    if failure:
        raise OperatorError(f"Salvei o que foi escrito em {path}, mas faltam seções. {failure}")
    return f"Documento salvo em {path}. É um rascunho: revise o texto, preencha a capa e as referências."
