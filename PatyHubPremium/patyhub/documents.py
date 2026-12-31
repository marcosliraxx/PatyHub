"""Escreve trabalhos com as IAs autorizadas e salva um .docx de verdade."""
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from .operator_tools import OperatorError
from .providers import call_provider, ProviderError

_REQUEST = re.compile(
    r"(?is)\A\s*(?:crie|cria|faça|faca|escreva|gere|monte)\s+(?:um|uma)\s+"
    r"(trabalho(?:\s+de\s+tcc)?|tcc|documento|relatório|relatorio|artigo|redação|redacao)\s+"
    r"(?:sobre|com o tema)\s+(.{3,150}?)\s+(?:em|no)\s+(?:um\s+)?(?:word|docx)\b(.{0,200})\Z")
_WORD_FIRST = re.compile(
    r"(?is)\A\s*(?:paty[,!:]?\s+)?(?:crie|cria|criar|faça|faca|escreva|gere|monte)\s+(?:(?:um|uma)\s+)?"
    r"(documento|relatório|relatorio|artigo|trabalho|lista)\s+(?:em\s+|no\s+)?(?:word|docx)\b"
    r"(?:\s+(?:sobre|com(?:\s+o\s+tema)?|de))?\s+(.{3,1250})\Z")
_LONG = ["Resumo", "1 Introdução", "2 Fundamentação teórica", "3 Metodologia",
         "4 Desenvolvimento e discussão", "5 Considerações finais"]
_SHORT = ["1 Introdução", "2 Desenvolvimento", "3 Conclusão"]
_SYSTEM = ("Você é redator acadêmico. Escreva em português do Brasil, em texto corrido, sem Markdown "
           "e sem repetir o título da seção. Nunca invente citações, autores, números ou referências.")


_DEST = re.compile(
    r"(?is)\s*(?:e\s+(?:coloque|salve|grave|ponha)\s+)?(?:na|no|em)\s+"
    r"(?:(?:minha|meus|minhas|pasta)\s+)?(área de trabalho|area de trabalho|desktop|documentos|downloads)"
    r"(?:\s+complet[oa])?\s*[.!]?\s*\Z")
_DEST_NAMES={"área de trabalho":"Desktop","area de trabalho":"Desktop","desktop":"Desktop",
             "documentos":"Documents","downloads":"Downloads"}
_UNSAFE_SUFFIX=re.compile(r"(?i)\b(?:sobrescrev\w*|apague|exclua|envie|publique|compartilhe|macros?|docm|vba|depois|em seguida)\b")


def parse_document(objective):
    if not isinstance(objective,str) or len(objective)>1600:return None
    m=_REQUEST.match(objective)
    root="Desktop"
    if m:
        kind,topic,suffix=m.groups()
        suffix=suffix.strip()
        if suffix and not re.fullmatch(r"(?i)complet[oa]\s*[.!]?",suffix) and suffix not in ".!":
            dest=_DEST.fullmatch(suffix)
            if not dest:return None
            root=_DEST_NAMES[dest.group(1).lower()]
    else:
        m=_WORD_FIRST.match(objective)
        if not m:return None
        kind,topic=m.groups()
        dest=_DEST.search(topic)
        if dest:
            root=_DEST_NAMES[dest.group(1).lower()]
            topic=topic[:dest.start()]
    topic=topic.strip(" \"'!.")
    if len(topic)<3 or _UNSAFE_SUFFIX.search(topic):return None
    return {"kind":kind.lower(),"topic":topic,"root":root}


def _write_section(pairs, prompt, cancel, gate, event, call_text=None):
    if call_text is not None:
        gate()
        try:
            answer=call_text(_SYSTEM,prompt)
            if answer and answer.strip():return answer.strip()
            raise OperatorError("Nenhuma IA autorizada respondeu ao documento.")
        except OperatorError:raise
        except ProviderError as exc:raise OperatorError(str(exc)) from None
        except Exception:raise OperatorError("Falha ao gerar a seção com as IAs autorizadas.") from None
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
            except ProviderError as exc:
                if exc.kind=="cancelled" or cancel.is_set():raise OperatorError("Documento cancelado.") from None
                if not exc.retryable:raise OperatorError(str(exc)) from None
                error="Falha do provedor autorizado."
                event(f"{provider.get('name')}: {error} Tentando outra opção.")
            except Exception:
                error="Falha do provedor autorizado."
                event(f"{provider.get('name')}: {error} Tentando outra opção.")
        if attempt == 0 and cancel.wait(20):
            break
    raise OperatorError("As IAs autorizadas não responderam: " + error)


def _xml_text(text):
    return escape(re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", text))


def _paragraph(text, style="Normal", page_break=False):
    clean = _xml_text(text)
    brk = "<w:pageBreakBefore/>" if page_break else ""
    return (f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{brk}</w:pPr>'
            f'<w:r><w:t xml:space="preserve">{clean}</w:t></w:r></w:p>')


def save_docx(path, title, sections, *, academic=True):
    """Write a real OOXML Word document from supplied text; supports Path/BytesIO.

    This writer never interprets supplied text as executable markup or formulas.
    """
    ns = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    if academic:
        body=_paragraph(title.upper(),"Title")+_paragraph("Autor · Instituição · Cidade · Ano (preencher)","Subtitle")
    else:
        body=_paragraph(title,"Title")
    for number,(heading,text) in enumerate(sections):
        body+=_paragraph(heading,"Heading1",academic and number==0)
        for line in text.splitlines():
            item=line.strip()
            if not item:continue
            if item.startswith("## "):
                body+=_paragraph(item[3:].strip(),"Heading2")
            elif re.match(r"^(?:[-*•]\s+|\d+[.)]\s+)",item):
                body+=_paragraph(item,"ListParagraph")
            else:
                body+=_paragraph(item.lstrip("#* "))
    body+=('<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>'
           '<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1701" w:left="1701" '
           'w:bottom="1134" w:right="1134" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')

    def style(name, label, ppr, size=24, bold=False):
        return (f'<w:style w:type="paragraph" w:styleId="{name}"><w:name w:val="{label}"/><w:pPr>{ppr}</w:pPr>'
                f'<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
                f'{"<w:b/>" if bold else ""}<w:sz w:val="{size}"/></w:rPr></w:style>')

    styles = (f'<w:styles {ns}>'
              + style("Normal", "Normal", '<w:spacing w:line="360" w:lineRule="auto"/><w:ind w:firstLine="709"/><w:jc w:val="both"/>')
              + style("Title", "Title", '<w:spacing w:before="360" w:after="240"/><w:jc w:val="center"/>', 32, True)
              + style("Subtitle", "Subtitle", '<w:spacing w:before="240" w:after="240"/><w:jc w:val="center"/>', 24)
              + style("Heading1", "heading 1", '<w:keepNext/><w:spacing w:before="360" w:after="240"/><w:outlineLvl w:val="0"/>', 26, True)
              + style("Heading2", "heading 2", '<w:keepNext/><w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="1"/>', 24, True)
              + style("ListParagraph", "List Paragraph", '<w:spacing w:after="120"/><w:ind w:left="360"/><w:jc w:val="left"/>')
              + "</w:styles>")
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml."
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    package = "http://schemas.openxmlformats.org/package/2006/"
    files = {
        "[Content_Types].xml": f'<Types xmlns="{package}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{kind}document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{kind}styles+xml"/><Override PartName="/word/footer1.xml" ContentType="{kind}footer+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{package}relationships"><Relationship Id="rId1" Type="{rel}officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": f'<Relationships xmlns="{package}relationships"><Relationship Id="rId1" Type="{rel}styles" Target="styles.xml"/><Relationship Id="rId2" Type="{rel}footer" Target="footer1.xml"/></Relationships>',
        "word/document.xml": f"<w:document {ns}><w:body>{body}</w:body></w:document>",
        "word/styles.xml": styles,
        "word/footer1.xml": (f'<w:ftr {ns}><w:p><w:pPr><w:jc w:val="right"/></w:pPr>'
                             '<w:r><w:t xml:space="preserve">Página </w:t></w:r>'
                             '<w:fldSimple w:instr="PAGE"><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>'),
    }
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as out:
        for name, data in files.items():
            out.writestr(name, data)


def run_document(task, scope, pairs, cancel, gate, event, call_text=None):
    from .local_commands import _root
    root_name = task.get("root","Desktop")
    desk = _root(scope, root_name)
    topic = task["topic"]
    academic="tcc" in task["kind"] or "trabalho" in task["kind"]
    names = _LONG if academic else (["Ideias e próximos passos"] if re.search(r"(?i)lista|ideias",topic) else _SHORT)
    base = re.sub(r"[^\w -]", "", topic)[:60].strip() or "Trabalho"
    if re.fullmatch(r"(?i)(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",base):base="Documento "+base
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
    if academic:sections.append(("Referências", "Pendente: inclua somente fontes que você consultou e conferiu."))
    suffix = " INCOMPLETO" if failure else ""
    from .computer_mode import permitted_path
    for n in range(1,1001):
        path=desk/(f"{base}{suffix}.docx" if n==1 else f"{base}{suffix} ({n}).docx")
        gate()
        if cancel.is_set():raise OperatorError("Documento cancelado.")
        if _root(scope,root_name)!=desk:raise OperatorError("A pasta autorizada mudou.")
        if not permitted_path(scope,path):raise OperatorError("O destino está excluído pelas Regras ou é protegido.")
        try:
            save_docx(path,topic,sections,academic=academic)
            break
        except FileExistsError:continue
    else:raise OperatorError("Já existem muitos arquivos com esse nome.")
    if failure:
        raise OperatorError(f"Salvei o que foi escrito em {path}, mas faltam seções. {failure}")
    return f"Documento salvo em {path}. É um rascunho: revise o texto"+(", preencha a capa e as referências." if academic else ".")
