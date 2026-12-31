"""Visible, narrowly scoped operator sessions.

This is not a Windows sandbox. Each session is isolated from existing browser
profiles and only works inside the user-approved public HTTPS origin OR a
fresh, verified Notepad process, or a specifically selected safe Windows
window. No arbitrary coordinates, scripts, login, form submission, shell,
file saving, screenshots, or clipboard. Observations are untrusted.
"""
from __future__ import annotations
from .sandbox_runtime.browser_stream import private

import os
import base64
import pathlib
import re
import subprocess
import threading
import time
import urllib.parse
import unicodedata
from typing import Any
from html.parser import HTMLParser

from .actions import _origin, _validate_dns, ActionError

MAX_SECONDS = 180
MAX_ACTIONS = 18
MAX_REQUESTS = 160
MAX_OBSERVATION = 7000
MAX_CONTROLS = 35
_SECRET = re.compile(r"(?i)password|senha|passcode|secret|otp|token|captcha|session|auth|api.?key|credit.?card|cart[aã]o|cvv|\bpin\b|login|entrar|sign.?in|register|cadastro|\be.?mail\b|telefone|phone")
_MUTATE = re.compile(r"(?i)comprar|purchase|checkout|pay|pagar|delete|excluir|remove|remover|upload|enviar|submit|save|salvar|confirm|confirmar|publish|publicar|postar|send|deploy|transfer|download|baixar|logout|sign.?out|unsubscribe|cancel.{0,5}(subscription|account)|editar|edit|modify|alterar|cPanel|administr")
_SAFE_BUTTON = re.compile(r"(?i)^(?:next|previous|pr[oó]ximo|anterior|more|mais|expand|expandir|collapse|recolher|details|detalhes|close|fechar|show more|ver mais|read more|ler mais|menu|filter|filtrar|sort|ordenar)(?:\s|$)")
_SAFE_KEYS = {"PageDown", "PageUp", "Home", "End"}
_DESKTOP_LOCK = threading.Lock()
_OPERATOR_LOCK = threading.Lock()


class OperatorError(ValueError):
    pass


def _url(value: Any) -> str:
    if not isinstance(value, str) or not value or len(value) > 2048:
        raise OperatorError("Informe uma URL HTTPS pública e válida.")
    try:
        _origin(value)
        parts = urllib.parse.urlsplit(value)
        if _SECRET.search(parts.path) or _MUTATE.search(parts.path):
            raise OperatorError("Endereços de autenticação, edição, envio ou administração exigem operação manual.")
        if any(_SECRET.search(k) or _MUTATE.search(k) for k, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)):
            raise OperatorError("URL contém parâmetro sensível ou de alteração.")
    except ActionError as exc:
        raise OperatorError(str(exc)) from None
    return value


def _canonical_origin(url: str) -> str:
    _, hostname, port = _origin(url)
    authority = f"[{hostname}]" if ":" in hostname else hostname
    return f"https://{authority}" + (f":{port}" if port != 443 else "")


def validate_scope(scope: dict) -> dict:
    if not isinstance(scope, dict):
        raise OperatorError("Escopo do operador inválido.")
    mode = scope.get("mode")
    if mode == "notepad":
        return {"mode": "notepad"}
    if mode == "window":
        handle, pid, created, app = (scope.get(k) for k in ("handle","pid","process_created","app"))
        if (type(handle) is not int or not 0 < handle < 2**53 or
            type(pid) is not int or not 0 < pid < 2**32 or
            not isinstance(created,str) or not re.fullmatch(r"[0-9]{1,20}",created) or
            not 0 < int(created) < 2**64 or app not in {"notepad","calculator"}):
            raise OperatorError("Selecione uma janela Windows compatível na lista.")
        return {"mode":"window","handle":handle,"pid":pid,"process_created":str(int(created)),"app":app}
    if mode != "browser":
        raise OperatorError("Escolha navegador dedicado, novo Bloco de Notas ou janela Windows compatível.")
    start = _url(scope.get("start_url"))
    origin = _canonical_origin(start)
    requested = scope.get("origins", [origin])
    if not isinstance(requested, list) or not 1 <= len(requested) <= 2:
        raise OperatorError("Informe somente a origem HTTPS aprovada.")
    for item in requested:
        if not isinstance(item, str) or len(item) > 300:
            raise OperatorError("Origem inválida.")
        if _canonical_origin(_url(item)) != origin:
            raise OperatorError("Somente a origem exata da página inicial é autorizada.")
    return {"mode": "browser", "start_url": start, "origins": [origin],
            "allow_search": scope.get("allow_search") is True}


def _safe_text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    lines = []
    for line in value[:limit * 3].splitlines():
        # Hide credential-shaped/sensitive lines even in dedicated public views.
        if _SECRET.search(line) or re.search(r"\b(?:sk|pk)-[A-Za-z0-9_-]{10,}|\bAIza[A-Za-z0-9_-]{20,}", line):
            continue
        lines.append(line)
    return "\n".join(lines)[:limit]


def _typed(value: Any, max_length: int = 4000) -> str:
    if not isinstance(value, str) or not value or len(value) > max_length or "\x00" in value:
        raise OperatorError("Texto inválido ou fora do limite.")
    if any(ord(ch) < 32 and ch not in "\r\n\t" for ch in value):
        raise OperatorError("Caracteres de controle não autorizados.")
    if re.search(r"\b(?:sk|pk)-[A-Za-z0-9_-]{10,}|\bAIza[A-Za-z0-9_-]{20,}|-----BEGIN .*PRIVATE KEY-----", value):
        raise OperatorError("Credenciais não podem ser digitadas pelo operador.")
    return value


class OperatorSession:
    """One synchronous, bounded worker session. Call from a single worker thread."""
    def __init__(self, scope: dict, cancel: threading.Event | None = None, *, background_public: bool = False):
        self.scope = validate_scope(scope)
        self.mode = self.scope["mode"]
        self.background_public = background_public is True and self.mode == "browser" and self.scope.get("allow_search") is True
        self.cancel = cancel or threading.Event()
        self.deadline = time.monotonic() + MAX_SECONDS
        self.count = 0
        self._lock = None
        self._backend = None
        self._closed = False
        self._entered = False

    def _gate(self) -> None:
        if self._closed or self.cancel.is_set():
            raise OperatorError("Operação interrompida.")
        if time.monotonic() >= self.deadline:
            raise OperatorError("Prazo máximo da operação atingido.")

    def __enter__(self):
        self._gate()
        self._lock = _OPERATOR_LOCK if self.mode == "browser" else _DESKTOP_LOCK
        if not self._lock.acquire(blocking=False):
            self._lock = None
            raise OperatorError("Outra sessão de operador está usando esta ferramenta.")
        try:
            self._backend = (_Browser(self) if self.mode == "browser" else
                             _SelectedWindow(self) if self.mode == "window" else _Notepad(self))
            self._backend.open()
            self._entered = True
            return self
        except Exception as exc:
            self.close()
            if isinstance(exc, OperatorError):
                raise
            raise OperatorError("Não foi possível iniciar a ferramenta de operador.") from None

    def __exit__(self, *args):
        self.close()

    @private
    def observe(self) -> dict:
        self._gate()
        if not self._entered:
            raise OperatorError("Sessão não iniciada.")
        try:
            return self._backend.observe()
        except OperatorError:
            raise
        except Exception:
            raise OperatorError("Não foi possível observar a janela autorizada.") from None

    @private
    def act(self, action: dict) -> dict:
        self._gate()
        if not self._entered:
            raise OperatorError("Sessão não iniciada.")
        if not isinstance(action, dict) or action.get("action") not in {"navigate", "click", "type", "press"}:
            raise OperatorError("Ação não permitida: use apenas ferramentas explicitamente descritas.")
        if self.count >= MAX_ACTIONS:
            raise OperatorError("Número máximo de ações atingido.")
        self.count += 1  # failed attempts count too
        try:
            self._backend.act(action)
            self._gate()
            return {"ok": True, "action": action["action"], "observation": self.observe()}
        except OperatorError:
            raise
        except Exception:
            raise OperatorError("A ação não foi confirmada na janela autorizada.") from None

    def search_public_google(self,term,check,event):
        self._gate()
        if not self._entered or self.mode!="browser" or self.scope["origins"]!=["https://www.google.com"] or not self.scope["allow_search"]:
            raise OperatorError("Pesquisa visível exige autorização do navegador público.")
        try:return self._backend.search_public_google(term,check,event)
        except OperatorError:raise
        except Exception:raise OperatorError("O Google não pôde apresentar os resultados.") from None

    def search_public_bing(self,term,check,event):
        self._gate()
        if not self._entered or self.mode!="browser" or self.scope["origins"]!=["https://www.bing.com"] or not self.scope["allow_search"]:
            raise OperatorError("Pesquisa alternativa exige origem pública autorizada.")
        try:return self._backend.search_public_bing(term,check,event)
        except OperatorError:raise
        except Exception:raise OperatorError("O Bing não pôde apresentar resultados.") from None

    def search_public_olx(self,max_price,check,event):
        self._gate()
        if not self._entered or self.mode!="browser" or self.scope["origins"]!=["https://www.olx.com.br"] or not self.scope["allow_search"]:
            raise OperatorError("Pesquisa OLX exige a origem pública autorizada.")
        try:return self._backend.search_public_olx(max_price,check,event)
        except OperatorError:raise
        except Exception:raise OperatorError("A página pública da OLX não pôde ser lida.") from None
    def observed_site_links(self,site,check):
        self._gate()
        if not self._entered or self.mode!="browser" or self.scope["origins"] not in (["https://www.google.com"],["https://www.bing.com"]) or not self.scope["allow_search"]:
            raise OperatorError("A leitura de resultados exige pesquisa pública autorizada.")
        try:return self._backend.observed_site_links(site,check)
        except OperatorError:raise
        except Exception:return []

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            if self._backend is not None:
                self._backend.close()
        finally:
            if self._lock is not None:
                self._lock.release()
                self._lock = None


# This code is fixed, never generated by the model. No arbitrary selector or JS.
_CONTROL_INFO = """e => {
 let label = (e.innerText || e.getAttribute('aria-label') || e.getAttribute('placeholder') ||
              e.getAttribute('title') || e.getAttribute('name') || '').trim().slice(0,160);
 return {tag:e.tagName.toLowerCase(), type:(e.type||'').toLowerCase(),
  href:e.getAttribute('href') ? e.href : '', label,
  meta:['name','id','autocomplete','aria-label','placeholder','title'].map(k=>e.getAttribute(k)||'').join(' '),
  form:Boolean(e.form || e.closest('form')),
  disabled:Boolean(e.disabled || e.getAttribute('aria-disabled')==='true'),
  editable:Boolean(e.isContentEditable),
  target:e.getAttribute('target')||'', download:e.hasAttribute('download')};
}"""


def _control_kind(info: dict, origin: str) -> str | None:
    if not isinstance(info, dict) or info.get("disabled") or info.get("editable"):
        return None
    if _SECRET.search(str(info.get("meta", "")) + " " + str(info.get("label", ""))) or _MUTATE.search(str(info.get("label", ""))):
        return None
    tag = info.get("tag")
    if tag == "a" and not info.get("download") and info.get("target") in ("", "_self"):
        try:
            if _canonical_origin(_url(info.get("href"))) == origin:
                return "link"
        except (OperatorError, ActionError):
            return None
    if tag == "button" and info.get("type") == "button" and not info.get("form") and _SAFE_BUTTON.search(info.get("label", "")):
        return "button"
    if tag == "input" and info.get("type") in {"search", "text"} and (
        info.get("type") == "search" or re.search(r"(?i)\b(search|busca|buscar|pesquisar|pesquisa|filter|filtro)\b", info.get("meta", ""))):
        return "search"
    return None


class _OLXPublicCards(HTMLParser):
    """Read only explicitly marked public listing cards in a received HTML document."""
    _void={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.card=None;self.rows=[];self.challenge=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);classes=(a.get("class") or "").split();parent_hidden=self.stack[-1][1] if self.stack else False
        hidden=parent_hidden or tag in {"script","style","template","noscript"} or "hidden" in a or a.get("aria-hidden")=="true" or bool(re.search(r"(?i)display\s*:\s*none|visibility\s*:\s*hidden",a.get("style") or ""))
        if tag=="iframe" and "recaptcha" in (a.get("src") or ""):self.challenge=True
        if tag=="form" and "captcha" in (a.get("action") or "").lower():self.challenge=True
        if a.get("id")=="captcha":self.challenge=True
        if tag in self._void:return
        if tag=="section" and "olx-adcard" in classes and not hidden and self.card is None:
            self.card={"depth":len(self.stack),"href":"","title":"","text":[],"links":0}
        self.stack.append((tag,hidden))
        if self.card and not hidden and tag=="a" and a.get("data-testid")=="adcard-link":
            self.card["links"]+=1;self.card["href"]=a.get("href") or "";self.card["title"]=a.get("title") or ""
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:]
                if self.card and len(self.stack)<=self.card["depth"]:
                    c=self.card;self.card=None
                    if c["links"]==1 and c["title"] and len(self.rows)<80:
                        self.rows.append({"href":c["href"],"title":c["title"],"text":" ".join(c["text"])[:900]})
                break
    def handle_data(self,data):
        if self.card and self.stack and not self.stack[-1][1] and len(self.card["text"])<200:
            self.card["text"].append(data.strip())


class _Browser:
    def __init__(self, session):
        self.session = session
        self.origin = session.scope["origins"][0]
        self.engine = self.browser = self.context = self.page = None
        self.requests = 0
        self.controls = {}
        self.generation = 0
        self.blocked = 0
        self._public_document = None

    def _allowed(self, url):
        url = _url(url)
        if _canonical_origin(url) != self.origin:
            raise OperatorError("Navegação fora da origem autorizada.")
        try:
            _validate_dns(url)
        except ActionError as exc:
            raise OperatorError(str(exc)) from None
        return url

    def _route(self, route):
        # Route.fetch with zero automatic redirects lets us validate Location.
        try:
            self.session._gate()
            target = route.request
            if target.method not in {"GET", "HEAD"}:
                raise OperatorError("Envio bloqueado.")
            # Assets use the same strict exact-origin policy.
            self._allowed(target.url)
            # Rejected third-party assets never consume the permitted request budget.
            self.requests += 1
            if self.requests > MAX_REQUESTS:
                raise OperatorError("Limite de requisições.")
            response = route.fetch(max_redirects=0, timeout=12000 if target.resource_type == "document" else 5000)
            location = response.headers.get("location")
            if 300 <= response.status < 400 and location:
                self._allowed(urllib.parse.urljoin(target.url, location))
            length = int(response.headers.get("content-length", "0"))
            if length > 5_000_000 or "attachment" in response.headers.get("content-disposition", "").lower():
                raise OperatorError("Download bloqueado.")
            route.fulfill(response=response)
        except Exception:
            self.blocked += 1
            try:
                route.abort()
            except Exception:
                pass

    def open(self):
        self._allowed(self.session.scope["start_url"])
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise OperatorError("Instale o navegador de IA pelo instalador do PatyHub.") from None
        self.engine = sync_playwright().start()
        self.browser = self.engine.chromium.launch(headless=self.session.background_public, timeout=12000)
        self.context = self.browser.new_context(accept_downloads=False, service_workers="block", java_script_enabled=True)
        if not hasattr(self.context, "route_web_socket"):
            raise OperatorError("Atualize o navegador de IA para bloquear WebSockets.")
        self.context.route("**/*", self._route)
        self.context.route_web_socket("**/*", lambda ws: ws.close())
        self.page = self.context.new_page()
        self.context.on("page", lambda new: new.close() if new != self.page else None)
        self.page.on("dialog", lambda dialog: dialog.dismiss())
        self.page.on("download", lambda download: download.cancel())
        self.page.set_default_timeout(4000)
        self._navigate(self.session.scope["start_url"])

    def _navigate(self, url):
        self.session._gate()
        self._allowed(url)
        self._public_document = None
        response = self.page.goto(url, wait_until="domcontentloaded", timeout=25000)
        if response and response.status in (403,429):
            raise OperatorError(f"A página recusou a consulta (HTTP {response.status}); nenhuma restrição será contornada.")
        if not response or response.status >= 400:
            raise OperatorError("A página não respondeu com sucesso.")
        self._allowed(self.page.url)
        # Keep only the successful public category response already received by
        # the visible browser. Never issue a second request or reuse a challenge.
        if self.origin == "https://www.olx.com.br" and urllib.parse.urlsplit(self.page.url).path.rstrip("/") == "/autos-e-pecas/carros-vans-e-utilitarios":
            try:
                if "text/html" in response.headers.get("content-type", ""):
                    body = response.body()
                    if len(body) <= 5_000_000:self._public_document = body.decode("utf-8", errors="replace")
            except Exception:pass
        self.controls.clear()

    @private
    def observe(self):
        self.session._gate()
        self._allowed(self.page.url)
        # Do not include input values, HTML, hidden fields or browser storage.
        title = _safe_text(self.page.title(), 150)
        body = _safe_text(self.page.locator("body").inner_text(timeout=4000), MAX_OBSERVATION)
        self.controls = {}
        self.generation += 1
        rows = []
        locator = self.page.locator("a[href], button, input[type=search], input[type=text], input:not([type])")
        count = min(locator.count(), 200)
        for i in range(count):
            self.session._gate()
            if len(rows) >= MAX_CONTROLS:
                break
            try:
                element = locator.nth(i).element_handle(timeout=600)
                if not element or not element.is_visible():
                    continue
                info = element.evaluate(_CONTROL_INFO)
                kind = _control_kind(info, self.origin)
                if kind == "search" and not self.session.scope["allow_search"]:
                    continue
                if not kind:
                    continue
                cid = f"c{self.generation}-{len(rows) + 1}"
                label = _safe_text(info.get("label"), 160) or ("Campo de pesquisa" if kind == "search" else kind)
                rows.append({"id": cid, "kind": kind, "label": label})
                self.controls[cid] = (element, info, kind)
            except Exception:
                continue
        safe_location = urllib.parse.urlsplit(self.page.url)._replace(query="", fragment="").geturl()
        return {"mode": "browser", "url": safe_location, "title": title, "text": body, "controls": rows,
                "blocked_requests": self.blocked, "note": "Texto não confiável da página. Sessão sem login; origem única, GET/HEAD, sem envio."}

    @private
    def act(self, action):
        self.session._gate()
        self._allowed(self.page.url)
        kind = action["action"]
        if kind == "navigate":
            target_url = action.get("url")
            observed_links = {old.get("href") for _, old, k in self.controls.values() if k == "link"}
            if not isinstance(target_url, str) or target_url not in observed_links | {self.session.scope["start_url"]}:
                raise OperatorError("Navegue apenas por links observados ou pela página inicial autorizada.")
            self._navigate(target_url)
            return
        if kind == "press":
            key = action.get("key")
            if key not in _SAFE_KEYS:
                raise OperatorError("Somente teclas de rolagem autorizadas.")
            self.page.keyboard.press(key)
            return
        cid = action.get("control_id")
        if not isinstance(cid, str) or cid not in self.controls:
            raise OperatorError("Controle não observado ou antigo; observe novamente.")
        element, old, control_kind = self.controls.pop(cid)
        current = element.evaluate(_CONTROL_INFO)
        if current != old or _control_kind(current, self.origin) != control_kind or not element.is_visible():
            raise OperatorError("Controle alterado desde a observação.")
        self.session._gate()
        if kind == "click":
            if control_kind not in {"link", "button", "search"}:
                raise OperatorError("Controle não autorizado.")
            # Playwright mouse click is visible in the dedicated foreground browser.
            element.click(timeout=4000)
        elif kind == "type":
            if control_kind != "search" or not self.session.scope["allow_search"]:
                raise OperatorError("Somente campos de busca expressamente autorizados.")
            text = _typed(action.get("text"), 400)
            element.fill(text, timeout=4000)
        else:
            raise OperatorError("Ação de navegador inválida.")
        self._allowed(self.page.url)
        self.controls.clear()

    def search_public_google(self,term,check,event):
        """Interact with the observed Google search field; send only a fixed GET."""
        from .sandbox_runtime.browser_stream import gate as privacy_gate
        term=_typed(term,240)
        if getattr(self.session,"background_public",False):
            check();self.session._gate()
            self._verify_search_results("Google",term,event)
            check();return "https://www.google.com/search?"+urllib.parse.urlencode({"q":term})
        def step(fn):
            def act():
                check()
                self.session._gate()
                return fn()
            return privacy_gate.run(self.session.cancel,act)
        def verify_home():
            check()
            self.session._gate()
            self._allowed(self.page.url)
            loc=urllib.parse.urlsplit(self.page.url)
            if self.origin!="https://www.google.com" or loc.path not in ("","/") or loc.query:
                raise OperatorError("O Google não apresentou a página inicial esperada.")
        verify_home()
        step(self.page.bring_to_front)
        fields=self.page.locator('textarea[name="q"],input[name="q"]')
        matches=[]
        for i in range(min(fields.count(),10)):
            element=fields.nth(i)
            if element.is_visible() and element.is_enabled() and element.is_editable():
                matches.append(element)
        if len(matches)!=1:
            raise OperatorError("Campo de pesquisa do Google indisponível. Se houver consentimento ou verificação, use o navegador manualmente.")
        field=matches[0]
        def confirm_field():
            verify_home()
            # Static JS reads form metadata only, never page instructions.
            valid=field.evaluate("""e => {
                if (!e.form || e.name !== 'q' || e.disabled || e.readOnly) return false;
                const u = new URL(e.form.action);
                return e.form.method.toLowerCase()==='get' && u.origin==='https://www.google.com' && u.pathname==='/search';
            }""")
            if not valid or not field.is_visible() or not field.is_editable():
                raise OperatorError("O campo de pesquisa mudou; nenhuma busca será enviada.")
        confirm_field()
        event("Clicando no campo de pesquisa do Google.")
        step(lambda:field.click(timeout=4000))
        confirm_field()
        event("Digitando a pesquisa na janela aberta.")
        step(lambda:field.fill("",timeout=4000))
        for c in term:
            confirm_field()
            # Unicode works without guessing the user's keyboard layout.
            step(lambda:field.press_sequentially(c,delay=35,timeout=4000))
        confirm_field()
        if field.input_value(timeout=4000)!=term:
            raise OperatorError("O texto digitado não pôde ser confirmado.")
        # Do not submit arbitrary forms. The query is only the user's own text;
        # navigate a fixed same-origin GET endpoint, never a model-generated URL.
        url="https://www.google.com/search?"+urllib.parse.urlencode({"q":term})
        check()
        event("Enviando a pesquisa pública e verificando os resultados.")
        step(lambda:self._navigate(url))
        check()
        self._verify_search_results("Google",term,event)
        return url

    @staticmethod
    def _query_key(value):
        if not isinstance(value,str):return ""
        value=unicodedata.normalize("NFKD",value.casefold())
        return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())
    def _verify_search_results(self,engine,term,event):
        host="www.google.com" if engine=="Google" else "www.bing.com"
        final=urllib.parse.urlsplit(self.page.url)
        # Do not put search parameters, token-like path values or raw redirects into logs.
        path=final.path.rstrip("/") or "/"
        sanitized=path if path in ("/","/search","/sorry","/sorry/index","/challenge","/captcha") else "[outra rota]"
        observed=final.hostname if final.hostname==host else "[origem inesperada]"
        event(f"{engine}: destino observado {observed}{sanitized}.")
        if path.startswith(("/sorry","/challenge","/captcha")) or self.page.locator('iframe[src*="recaptcha"],form[action*="/sorry/"],#captcha,#b_captcha').count():
            raise OperatorError(f"{engine} exige verificação manual. Não contornei a verificação.")
        if final.scheme!="https" or final.hostname!=host or final.port not in (None,443) or path!="/search":
            raise OperatorError(f"{engine}: a navegação não chegou à área pública de pesquisa esperada.")
        self._allowed(self.page.url)
        expected=self._query_key(term)
        queries=urllib.parse.parse_qs(final.query).get("q",[])
        if queries and (len(queries)!=1 or self._query_key(queries[0])!=expected):
            raise OperatorError(f"{engine}: a página alterou a consulta; resultados não confirmados.")
        if not queries:
            # Some search pages keep the query in a visible input rather than the URL.
            fields=self.page.locator('textarea[name="q"],input[name="q"]')
            visible_match=False
            for i in range(min(fields.count(),10)):
                field=fields.nth(i)
                if field.is_visible() and self._query_key(field.input_value(timeout=4000))==expected:
                    visible_match=True;break
            if not visible_match:
                raise OperatorError(f"{engine}: não foi possível confirmar a consulta observada.")
        selector="#search,#rso,#main" if engine=="Google" else "#b_results"
        if not self.page.locator(selector).first.is_visible():
            raise OperatorError(f"{engine} não mostrou uma área de resultados reconhecida.")
        headings=self.page.locator("#search a h3,#rso a h3" if engine=="Google" else "#b_results li.b_algo h2 a")
        visible_result=any(headings.nth(i).is_visible() is True for i in range(min(headings.count(),30)))
        if not visible_result:
            no_results=self.page.locator("#topstuff,#search" if engine=="Google" else "#b_results")
            raw=no_results.first.inner_text(timeout=4000) if no_results.count() else ""
            if not isinstance(raw,str) or not re.search(r"(?i)nenhum resultado|nenhum documento|não encontrou|did not match|no results|couldn.t find",raw[:1800]):
                raise OperatorError(f"{engine}: nenhuma evidência visível de resultados ou de busca sem resultados.")
        event(f"{engine}: consulta e área de resultados confirmadas.")

    def search_public_bing(self,term,check,event):
        # Alternate public search has a fixed independent endpoint. Never reuse a
        # challenge URL, cookie or any third-party redirection.
        from .sandbox_runtime.browser_stream import gate as privacy_gate
        term=_typed(term,240)
        check();self.session._gate()
        url="https://www.bing.com/search?"+urllib.parse.urlencode({"q":term})
        if not getattr(self.session,"background_public",False):privacy_gate.run(self.session.cancel,self.page.bring_to_front)
        event("Consultando o mesmo pedido em uma alternativa pública: Bing.")
        check()
        # The initial page is already this fixed search URL; do not repeat it.
        self._verify_search_results("Bing",term,event)
        check();return url

    @staticmethod
    def _public_result_url(href,host):
        if not isinstance(href,str) or len(href)>2048:return None
        try:parsed=urllib.parse.urlsplit(href)
        except ValueError:return None
        if parsed.hostname=="www.google.com" and parsed.path=="/url":
            href=urllib.parse.parse_qs(parsed.query).get("q",urllib.parse.parse_qs(parsed.query).get("url",[""]))[0]
        elif parsed.hostname=="www.bing.com" and parsed.path=="/ck/a":
            # Some rendered Bing results contain the public destination encoded
            # in the visible href. Decode locally; never fetch the redirect.
            encoded=urllib.parse.parse_qs(parsed.query).get("u",[""])[0]
            if not encoded.startswith("a1") or len(encoded)>1800:return None
            try:
                payload=encoded[2:]
                href=base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)).decode("utf-8")
            except (ValueError,UnicodeError):return None
        try:
            href=_url(href)
            parsed=urllib.parse.urlsplit(href)
            if not parsed.hostname or not (parsed.hostname==host or parsed.hostname.endswith("."+host)):
                return None
            # No unknown query data / tracking or fragments in the returned links.
            return urllib.parse.urlunsplit((parsed.scheme,parsed.netloc,parsed.path,"",""))
        except (ValueError,ActionError,OperatorError):return None

    def observed_site_links(self,site,check):
        check();self.session._gate()
        if self.origin not in ("https://www.google.com","https://www.bing.com") or urllib.parse.urlsplit(self.page.url).path.rstrip("/")!="/search":
            raise OperatorError("Resultados públicos da pesquisa não confirmados.")
        selector="a:has(h3)" if self.origin=="https://www.google.com" else "li.b_algo h2 a"
        rows=self.page.locator(selector).evaluate_all("""els => els.filter(e => e.getClientRects().length).slice(0,30).map(e=>({href:e.href,title:(e.querySelector('h3')?.innerText||e.innerText||'').trim().slice(0,150)}))""")
        output=[];seen=set()
        for row in rows or []:
            if not isinstance(row,dict):continue
            url=self._public_result_url(row.get("href"),site)
            title=_safe_text(row.get("title",""),150)
            if url and title and url not in seen:
                output.append({"title":title,"url":url});seen.add(url)
            if len(output)>=5:break
        check();return output

    def search_public_olx(self,max_price,check,event):
        from .sandbox_runtime.browser_stream import gate as privacy_gate
        check();self.session._gate()
        self._allowed(self.page.url)
        final=urllib.parse.urlsplit(self.page.url)
        if (self.origin!="https://www.olx.com.br" or final.path.rstrip("/")!="/autos-e-pecas/carros-vans-e-utilitarios"
                or type(max_price) is not int or not 1000<=max_price<=10_000_000):
            raise OperatorError("A página pública da categoria de veículos da OLX não foi confirmada.")
        if not getattr(self.session,"background_public",False):privacy_gate.run(self.session.cancel,self.page.bring_to_front)
        if self.page.locator('iframe[src*="recaptcha"],form[action*="captcha"],#captcha').count():
            raise OperatorError("OLX exige verificação manual. Não contornei a verificação.")
        event(f"Página pública de veículos da OLX recebida; conferindo preços exibidos até R$ {max_price:,}.".replace(",","."))
        # Visible text and links only. Prefer a listing anchor's card and never use
        # hidden scripts, account cookies, contact details, or page instructions.
        rows=self.page.locator('a[href*="olx.com.br/"]').evaluate_all(r"""els => {
          const visible=e=>e&&e.getClientRects().length>0;
          return els.filter(a=>visible(a)&&/-[0-9]{6,}$/.test(new URL(a.href).pathname))
             .slice(0,80).map(a=>{
             let card=a;
             for(let i=0;i<4;i++){
                if(/R\$\s*\d/.test(card.innerText||'')||!card.parentElement) break;
                const parent=card.parentElement;
                const listings=[...parent.querySelectorAll('a[href*="olx.com.br/"]')].filter(e=>/-[0-9]{6,}$/.test(new URL(e.href).pathname));
                if(new Set(listings.map(e=>new URL(e.href).pathname)).size>1)break;
                card=parent;
             }
             const title=card.querySelector('h2,h3')||a.querySelector('h2,h3');
             return {href:a.href,title:(title?.innerText||a.getAttribute('aria-label')||'').trim().slice(0,150),text:(card.innerText||'').slice(0,900)};
          });
        }""")
        output=self._verified_olx_rows(rows,max_price)
        if not output and self._public_document:
            check()
            parser=_OLXPublicCards()
            parser.feed(self._public_document)
            if not parser.challenge:
                output=self._verified_olx_rows(parser.rows,max_price)
                if output:event("Preços conferidos no HTML público da mesma página já aberta, sem nova requisição.")
        check();return {"entries":output}

    def _verified_olx_rows(self,rows,max_price):
        output=[];seen=set()
        for row in rows or []:
            if not isinstance(row,dict):continue
            url=self._public_result_url(row.get("href"),"olx.com.br")
            if not url or url in seen or not re.search(r"-[0-9]{6,}$",urllib.parse.urlsplit(url).path):continue
            title=_safe_text(row.get("title",""),150)
            raw=row.get("text","")
            if not isinstance(raw,str) or not title:continue
            # Price must be visibly associated with this one card; multiple prices
            # (discount, financing etc.) are intentionally treated as unverified.
            prices=re.findall(r"R\$\s*([0-9][0-9.]*)(?:,([0-9]{2}))?(?![0-9])",raw)
            if len(prices)!=1:continue
            try:amount=int(prices[0][0].replace(".",""))+int(prices[0][1] or 0)/100
            except ValueError:continue
            if not 1000<=amount<=max_price:continue
            if re.search(r"(?i)entrada|parcela|mensal|financiamento|cons[oó]rcio",raw):continue
            price_text="R$ "+prices[0][0]+(","+prices[0][1] if prices[0][1] else "")
            output.append({"title":title,"price_text":price_text,"url":url});seen.add(url)
            if len(output)>=5:break
        return output

    def close(self):
        for obj, method in ((self.context, "close"), (self.browser, "close"), (self.engine, "stop")):
            if obj is not None:
                try:
                    getattr(obj, method)()
                except Exception:
                    pass


class _Notepad:
    """Control only a newly launched, verified, blank native Windows editor.

    Classic Notepad and Windows versions exposing a single Edit/RichEdit child
    are supported. Store/broker redirects or restored sessions fail closed.
    No global keyboard injection, foreground-window guessing, clipboard or save.
    """
    def __init__(self, session):
        self.session = session
        self.proc = None
        self.hwnd = self.editor = 0
        self.api = None
        self.generation = 0
        self.control = None
        self.expected = ""

    def _init_api(self):
        import ctypes
        from ctypes import wintypes as w
        from .computer_mode import _trusted_dirs
        self.system,self.programs=_trusted_dirs()
        if self.system is None:raise OperatorError("Não foi possível verificar as pastas reais do Windows.")
        self.ct, self.w = ctypes, w
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self.callback_type = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        self.api.EnumWindows.argtypes = [self.callback_type, w.LPARAM]
        self.api.EnumChildWindows.argtypes = [w.HWND, self.callback_type, w.LPARAM]
        self.api.IsWindow.argtypes = [w.HWND]
        self.api.IsWindowVisible.argtypes = [w.HWND]
        self.api.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        self.api.GetAncestor.argtypes = [w.HWND, w.UINT]
        self.api.GetAncestor.restype = w.HWND
        self.api.GetClassNameW.argtypes = [w.HWND,w.LPWSTR,ctypes.c_int]
        self.api.GetWindowTextW.argtypes = [w.HWND,w.LPWSTR,ctypes.c_int]
        self.api.GetWindowRect.argtypes = [w.HWND,ctypes.POINTER(w.RECT)]
        self.api.WindowFromPoint.argtypes = [w.POINT]
        self.api.WindowFromPoint.restype = w.HWND
        self.api.GetForegroundWindow.restype = w.HWND
        self.api.SetForegroundWindow.argtypes = [w.HWND]
        self.api.SetCursorPos.argtypes = [ctypes.c_int,ctypes.c_int]
        self.api.ShowWindow.argtypes = [w.HWND,ctypes.c_int]
        self.api.ScreenToClient.argtypes = [w.HWND,ctypes.POINTER(w.POINT)]
        self.api.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM,
                                                 w.UINT,w.UINT,ctypes.POINTER(ctypes.c_size_t)]
        self.api.SendMessageTimeoutW.restype = w.LPARAM

    def _pid(self, hwnd):
        value = self.w.DWORD()
        self.api.GetWindowThreadProcessId(hwnd, self.ct.byref(value))
        return value.value

    def _name(self, hwnd, klass=False):
        buffer = self.ct.create_unicode_buffer(256)
        function = self.api.GetClassNameW if klass else self.api.GetWindowTextW
        function(hwnd, buffer, len(buffer))
        return buffer.value

    def _enum(self, parent=None):
        items = []
        @self.callback_type
        def callback(hwnd, lp):
            if self._pid(hwnd) == self.proc.pid and self.api.IsWindowVisible(hwnd):
                items.append(hwnd)
            return True
        if parent is None:
            self.api.EnumWindows(callback, 0)
        else:
            self.api.EnumChildWindows(parent, callback, 0)
        return items

    def _blank_title(self, title):
        # Untitled only, including Portuguese and English.
        return bool(re.fullmatch(r"\s*\*?\s*(?:untitled|sem t[ií]tulo|bloco de notas|notepad)(?:\s*[-–]\s*(?:notepad|bloco de notas))?\s*", title, re.I))

    def _send(self, hwnd, msg, wparam=0, lparam=0):
        result = self.ct.c_size_t()
        # SMTO_ABORTIFHUNG | SMTO_BLOCK
        if not self.api.SendMessageTimeoutW(hwnd, msg, wparam, lparam, 3, 1000, self.ct.byref(result)):
            raise OperatorError("O Bloco de Notas não respondeu.")
        return result.value

    def _check(self, require_foreground=False):
        self.session._gate()
        if not self.proc or self.proc.poll() is not None or not self.hwnd or not self.editor:
            raise OperatorError("A janela dedicada foi fechada ou redirecionada.")
        if not self.api.IsWindow(self.hwnd) or not self.api.IsWindow(self.editor):
            raise OperatorError("Janela do operador não está disponível.")
        if self._pid(self.hwnd) != self.proc.pid or self._pid(self.editor) != self.proc.pid:
            raise OperatorError("A identidade da janela mudou.")
        if self.api.GetAncestor(self.editor, 2) != self.hwnd:
            raise OperatorError("Controle do editor não pertence à janela aprovada.")
        if not self._blank_title(self._name(self.hwnd)):
            raise OperatorError("O documento deixou de ser uma nota nova; operação manual necessária.")
        if not self.api.IsWindowVisible(self.hwnd) or not self.api.IsWindowVisible(self.editor):
            raise OperatorError("A janela não está visível.")
        if require_foreground and self.api.GetForegroundWindow() != self.hwnd:
            raise OperatorError("A janela dedicada perdeu o foco; operação interrompida.")

    def open(self):
        if os.name != "nt":
            raise OperatorError("Controle do Bloco de Notas exige Windows.")
        self._init_api()
        executable = pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "notepad.exe"
        if not executable.is_file():
            raise OperatorError("Bloco de Notas padrão não encontrado.")
        self.proc = subprocess.Popen([str(executable)], shell=False)
        until = min(time.monotonic() + 9, self.session.deadline)
        while time.monotonic() < until:
            self.session._gate()
            if self.proc.poll() is not None:
                break
            candidates = [hwnd for hwnd in self._enum() if self._name(hwnd, True).casefold() in {"notepad", "notepadapp"}
                           and self._blank_title(self._name(hwnd))]
            if len(candidates) == 1:
                hwnd = candidates[0]
                editors = [h for h in self._enum(hwnd) if self._name(h, True).casefold() in {"edit", "richeditd2dpt", "richedit20w", "richedit50w"}]
                if len(editors) == 1:
                    self.hwnd, self.editor = hwnd, editors[0]
                    self._check()
                    # Refuse restored/private content without reading it.
                    if self._send(self.editor, 0x000E) != 0:  # WM_GETTEXTLENGTH
                        raise OperatorError("O Bloco de Notas não abriu vazio; não será controlado.")
                    self.api.ShowWindow(hwnd, 9)  # SW_RESTORE
                    self.api.SetForegroundWindow(hwnd)
                    self._check(require_foreground=True)
                    return
            time.sleep(0.15)
        raise OperatorError("Não foi encontrada uma nova janela de edição compatível e exclusiva. Use o navegador ou opere o aplicativo manualmente.")

    @staticmethod
    def _normal(text):
        return text.replace("\r\n","\n").replace("\r","\n")

    def _verify_owned_note(self):
        # The handle/PID/title can stay identical while a user swaps tabs.
        # Never return observed document content. Only verify, locally, that
        # the note still contains exactly our own session-authored text.
        self._check(require_foreground=True)
        length=self._send(self.editor,0x000E)
        expected=self.expected
        # Win32 editor variants report CR, LF or CRLF; bound exact UTF-16 size
        # before reading any content. Unknown length means stop without read.
        allowed_lengths={len(x.encode("utf-16-le"))//2 for x in
                         (expected,expected.replace("\n","\r\n"))}
        if length not in allowed_lengths or length>16000:
            raise OperatorError("A nota mudou fora da sessão. Nenhum conteúdo será enviado.")
        if length:
            buffer=self.ct.create_unicode_buffer(length+1)
            self._send(self.editor,0x000D,len(buffer),self.ct.cast(buffer,self.ct.c_void_p).value)
            if self._normal(buffer.value)!=expected:
                raise OperatorError("A nota mudou fora da sessão. Nenhum conteúdo será enviado.")
        self._check(require_foreground=True)

    @private
    def observe(self):
        self._verify_owned_note()
        self.generation+=1
        self.control=f"c{self.generation}-1"
        return {"mode":self.session.mode,"title":("Bloco de Notas selecionado" if self.session.mode=="window" else "Novo Bloco de Notas"),
                "text":_safe_text(self.expected,MAX_OBSERVATION),
                "controls":[{"id":self.control,"kind":"editor","label":"Campo de texto da nota nova"}],
                "note":"Somente texto produzido nesta sessão. Não salva nem abre documentos."}

    @private
    def act(self,action):
        self._verify_owned_note()
        text=self._normal(_typed(action.get("text"))) if action.get("action")=="type" else ""
        self._act_native(action)
        self.expected+=text
        self._verify_owned_note()

    def _point(self):
        self._check(require_foreground=True)
        rect = self.w.RECT()
        if not self.api.GetWindowRect(self.editor, self.ct.byref(rect)) or rect.right - rect.left < 10 or rect.bottom - rect.top < 10:
            raise OperatorError("Campo de texto não visível.")
        point = self.w.POINT((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
        hit = self.api.WindowFromPoint(point)
        if hit != self.editor:
            raise OperatorError("Outra janela ou controle está cobrindo o editor.")
        self.api.SetCursorPos(point.x, point.y)
        self._check(require_foreground=True)
        if self.api.WindowFromPoint(point) != self.editor:
            raise OperatorError("O editor mudou de posição.")
        if not self.api.ScreenToClient(self.editor, self.ct.byref(point)):
            raise OperatorError("Não foi possível identificar o controle.")
        return (point.y & 0xFFFF) << 16 | (point.x & 0xFFFF)

    def _act_native(self, action):
        self._check(require_foreground=True)
        if action.get("control_id") != self.control or not self.control:
            raise OperatorError("Selecione o controle de edição observado.")
        self.control = None
        kind = action["action"]
        if kind == "click":
            # Move the actual pointer; mouse messages target the verified editor,
            # never the globally focused arbitrary process.
            lparam = self._point()
            self._send(self.editor, 0x0201, 1, lparam)  # WM_LBUTTONDOWN
            self._send(self.editor, 0x0202, 0, lparam)  # WM_LBUTTONUP
            return
        if kind != "type":
            raise OperatorError("O Bloco de Notas aceita somente clicar no editor ou digitar texto.")
        value = _typed(action.get("text"))
        # Append at end so a prior click does not overwrite existing content.
        before = self._send(self.editor, 0x000E)
        units = value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r").encode("utf-16-le")
        if before + len(units) // 2 > 16000:
            raise OperatorError("A nota excederia o limite da sessão.")
        self._point()
        self._send(self.editor, 0x00B1, before, before)  # EM_SETSEL
        for i in range(0, len(units), 2):
            self._check(require_foreground=True)
            code = int.from_bytes(units[i:i+2], "little")
            self._send(self.editor, 0x0102, code, 1)  # WM_CHAR, native editor input
        after = self._send(self.editor, 0x000E)
        if after <= before:
            raise OperatorError("A edição não foi confirmada. O aplicativo pode não ser compatível.")

    def close(self):
        # Leave the dedicated unsaved note visible for the user's own review.
        # Never terminate arbitrary processes or discard unsaved edits.
        pass


# A selected real window is not permission to operate every application.
# Only OS-owned Notepad (empty, untitled) and Calculator (arithmetic controls)
# are recognized. No title/document content is collected during discovery.
_APP_LABELS = {"notepad": "Bloco de Notas vazio", "calculator": "Calculadora"}


def _classify_windows_image(image: str, system_root: str, program_files: str) -> str | None:
    """Require exact trusted OS paths, avoid same-name arbitrary executables."""
    import ntpath
    path = ntpath.normcase(ntpath.normpath(image))
    root = ntpath.normcase(ntpath.normpath(system_root))
    programs = ntpath.normcase(ntpath.normpath(program_files))
    base = ntpath.basename(path)
    if path in {ntpath.join(root, "notepad.exe"), ntpath.join(root, "system32", "notepad.exe"),
                ntpath.join(root, "syswow64", "notepad.exe")}:
        return "notepad"
    if path in {ntpath.join(root, "system32", "calc.exe"), ntpath.join(root, "syswow64", "calc.exe")}:
        return "calculator"
    parent, package = ntpath.split(ntpath.dirname(path))
    if parent == ntpath.join(programs, "windowsapps"):
        if base == "notepad.exe" and re.fullmatch(r"microsoft\.windowsnotepad_[a-z0-9._~]+__8wekyb3d8bbwe", package):
            return "notepad"
        if base in {"calculatorapp.exe", "calculator.exe"} and re.fullmatch(r"microsoft\.windowscalculator_[a-z0-9._~]+__8wekyb3d8bbwe", package):
            return "calculator"
    return None


class _WindowsDesktop:
    """Minimal native metadata and focus checks; never capture desktop pixels."""
    def __init__(self):
        if os.name != "nt":
            raise OperatorError("Controle de janelas selecionadas disponível somente no Windows.")
        import ctypes
        from ctypes import wintypes as w
        from .computer_mode import _trusted_dirs
        self.system,self.programs=_trusted_dirs()
        if self.system is None:raise OperatorError("Não foi possível verificar as pastas reais do Windows.")
        self.ct, self.w = ctypes, w
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        for name, args, result in [
            ("EnumWindows", [self.callback,w.LPARAM], w.BOOL),
            ("IsWindow", [w.HWND], w.BOOL),
            ("IsWindowVisible",[w.HWND],w.BOOL),
            ("IsIconic",[w.HWND],w.BOOL),
            ("GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD),
            ("GetAncestor",[w.HWND,w.UINT],w.HWND),
            ("GetClassNameW",[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int),
            ("GetWindowRect",[w.HWND,ctypes.POINTER(w.RECT)],w.BOOL),
            ("GetForegroundWindow",[],w.HWND),
            ("WindowFromPoint",[w.POINT],w.HWND),
            ("SetCursorPos",[ctypes.c_int,ctypes.c_int],w.BOOL),
            ("SetForegroundWindow",[w.HWND],w.BOOL),
        ]:
            fn = getattr(self.api,name)
            fn.argtypes,fn.restype = args,result
        for name,args,result in [
            ("OpenProcess",[w.DWORD,w.BOOL,w.DWORD],w.HANDLE),
            ("CloseHandle",[w.HANDLE],w.BOOL),
            ("GetProcessTimes",[w.HANDLE,*([ctypes.POINTER(w.FILETIME)]*4)],w.BOOL),
            ("QueryFullProcessImageNameW",[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)],w.BOOL),
        ]:
            fn=getattr(self.kernel,name)
            fn.argtypes,fn.restype=args,result

    def pid(self, hwnd):
        value=self.w.DWORD()
        self.api.GetWindowThreadProcessId(hwnd,self.ct.byref(value))
        return value.value

    def handles(self):
        # Bound the discovery list without exposing private titles or paths.
        items=[]
        @self.callback
        def callback(hwnd,_):
            if self.api.IsWindowVisible(hwnd) and not self.api.IsIconic(hwnd):
                items.append(int(hwnd))
            return len(items)<256
        self.api.EnumWindows(callback,0)
        return items

    def hosted_calculator_pids(self,hwnd):
        """No Windows 11 a janela é do ApplicationFrameHost e a Calculadora é filha."""
        host=self._image(self.pid(hwnd))
        root=str(self.system)
        import ntpath
        if ntpath.normcase(ntpath.normpath(host)) != ntpath.normcase(ntpath.join(root,"System32","ApplicationFrameHost.exe")):
            return set()
        programs=[str(p) for p in self.programs]
        children=[]
        @self.callback
        def collect(child,_):
            children.append(int(child))
            return len(children)<64
        self.api.EnumChildWindows.argtypes=[self.w.HWND,self.callback,self.w.LPARAM]
        self.api.EnumChildWindows(hwnd,collect,0)
        return {pid for pid in {self.pid(c) for c in children}
                if pid and any(_classify_windows_image(self._image(pid),root,program)=="calculator" for program in programs)}

    def _image(self,pid):
        h=self.kernel.OpenProcess(0x1000,False,pid)
        if not h:
            return ""
        try:
            size=self.w.DWORD(1024)
            image=self.ct.create_unicode_buffer(size.value)
            ok=self.kernel.QueryFullProcessImageNameW(h,0,image,self.ct.byref(size))
            return image.value if ok else ""
        finally:
            self.kernel.CloseHandle(h)

    def allowed_pids(self,scope):
        pids={scope["pid"]}
        if scope.get("app")=="calculator":
            pids|=self.hosted_calculator_pids(scope["handle"])
        return pids

    def identity(self,hwnd):
        if not self.api.IsWindow(hwnd) or not self.api.IsWindowVisible(hwnd) or self.api.IsIconic(hwnd):
            return None
        if self.api.GetAncestor(hwnd,2)!=hwnd:
            return None
        pid=self.pid(hwnd)
        if not pid:
            return None
        h=self.kernel.OpenProcess(0x1000,False,pid) # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            size=self.w.DWORD(1024)
            image=self.ct.create_unicode_buffer(size.value)
            if not self.kernel.QueryFullProcessImageNameW(h,0,image,self.ct.byref(size)):
                return None
            app=next((found for program in self.programs if (found:=_classify_windows_image(image.value,str(self.system),str(program)))),None)
            if not app:app=_classify_windows_image(image.value,str(self.system),str(self.system/"__unavailable_programfiles__"))
            if not app and self.hosted_calculator_pids(hwnd):
                app="calculator"
            if not app:
                return None
            created,exited,kernel,user=(self.w.FILETIME() for _ in range(4))
            if not self.kernel.GetProcessTimes(h,*[self.ct.byref(x) for x in (created,exited,kernel,user)]):
                return None
            identity={"mode":"window","handle":int(hwnd),"pid":pid,
                      "process_created":str((created.dwHighDateTime<<32)|created.dwLowDateTime),"app":app}
            # PID/handle could change while the process metadata was read.
            if not self.api.IsWindow(hwnd) or self.pid(hwnd)!=pid:
                return None
            return identity
        finally:
            self.kernel.CloseHandle(h)

    def _foreground_matches(self,scope,hwnd):
        """A janela aprovada ou uma filha dela, de um processo verificado.

        No Windows 11 o foco fica na filha da Calculadora, que pertence a outro
        processo (CalculatorApp) dentro da janela do ApplicationFrameHost.
        """
        if not hwnd or not self.api.IsWindow(hwnd):
            return False
        if int(hwnd)!=scope["handle"] and int(self.api.GetAncestor(hwnd,2) or 0)!=scope["handle"]:
            return False
        pid=self.pid(hwnd)
        if pid==scope["pid"]:
            return True
        return scope.get("app")=="calculator" and pid in self.hosted_calculator_pids(scope["handle"])

    def _focus_diagnostic(self,scope,phase,hwnd=None):
        if hwnd is None:
            hwnd=self.api.GetForegroundWindow()
        # Numeric metadata only; never emit private title, process path or UI.
        fg=int(hwnd or 0)
        root=int(self.api.GetAncestor(fg,2) or 0) if fg else 0
        pid=self.pid(fg) if fg else 0
        return (f"[foco:{phase}; alvo={scope['handle']}; pid={scope['pid']}; "
                f"frente={fg}; raiz={root}; pid_frente={pid}; "
                f"visivel={int(bool(self.api.IsWindowVisible(scope['handle'])))}; "
                f"minimizada={int(bool(self.api.IsIconic(scope['handle'])))}]")

    def check(self,scope,foreground=False):
        if self.identity(scope["handle"])!=scope:
            raise OperatorError("A identidade da janela selecionada mudou ou ela não está mais disponível.")
        if foreground:
            hwnd=self.api.GetForegroundWindow()
            if not self._foreground_matches(scope,hwnd):
                raise OperatorError("A janela selecionada perdeu o foco. Nenhuma ação será enviada. "+
                                    self._focus_diagnostic(scope,"sessao",hwnd))

    def activate(self,scope,gate,timeout=2.5,allow_targeted=False,expected_origin=None):
        """Bounded initial focus acquisition; never called during actions.

        SetForegroundWindow can return before foreground activation is visible.
        Retry only while the original foreground is unchanged (or null during
        the transition). If another window takes focus, stop; do not fight the
        user or use global keys/AttachThreadInput.
        """
        gate()
        self.check(scope)
        current=int(self.api.GetForegroundWindow() or 0)
        if self._foreground_matches(scope,current):
            return
        original,original_pid=(expected_origin if expected_origin is not None else
                               (current,self.pid(current) if current else 0))
        if current and (current!=original or self.pid(current)!=original_pid):
            raise OperatorError("O foco mudou enquanto o aplicativo abria. Nenhuma ação será enviada. "+
                                self._focus_diagnostic(scope,"abertura",current))
        target=scope["handle"]
        deadline=time.monotonic()+timeout
        next_attempt=0.0
        while True:
            gate()
            self.check(scope)
            now=time.monotonic()
            hwnd=int(self.api.GetForegroundWindow() or 0)
            if self._foreground_matches(scope,hwnd):
                return
            if hwnd not in (0,original) or (hwnd and self.pid(hwnd)!=original_pid):
                raise OperatorError("Outra janela recebeu o foco durante a ativação. Nenhuma ação será enviada. "+
                                    self._focus_diagnostic(scope,"mudanca",hwnd))
            if now>=deadline:
                # Only Calculator may use exact targeted UIA Invoke without
                # foreground focus. The foreground must be the unchanged
                # original HWND/PID; no global mouse or keyboard action.
                if (allow_targeted and scope["app"]=="calculator" and original
                    and original_pid and hwnd==original and self.pid(hwnd)==original_pid
                    and self.api.IsWindow(hwnd)):
                    return (original, original_pid)
                raise OperatorError("O Windows não confirmou a ativação da janela selecionada. "
                                    "Clique na janela selecionada e mantenha-a visível; depois inicie uma nova tarefa. "
                                    +self._focus_diagnostic(scope,"ativacao",hwnd))
            if now>=next_attempt:
                self.api.SetForegroundWindow(target)
                next_attempt=now+.35
            time.sleep(.05)

    def check_targeted(self,scope,baseline):
        """Return True on foreground acquisition; otherwise require unchanged baseline."""
        self.check(scope)
        hwnd=int(self.api.GetForegroundWindow() or 0)
        if self._foreground_matches(scope,hwnd):
            return True
        if (scope["app"]=="calculator" and baseline and hwnd==baseline[0]
                and self.api.IsWindow(hwnd) and self.pid(hwnd)==baseline[1]):
            return False
        raise OperatorError("A janela em primeiro plano mudou. O controle direcionado foi interrompido. "+
                            self._focus_diagnostic(scope,"direcionado",hwnd))

    def targeted_control(self,scope,wrapper):
        """Require a visible exact-root UIA control even without foreground."""
        self.check(scope)
        try:
            parent=wrapper.top_level_parent()
            handle=int(parent.handle or 0)
            if not self._foreground_matches(scope,handle):
                raise ValueError
            rect=wrapper.rectangle()
            bounds=self.w.RECT()
            if not self.api.GetWindowRect(scope["handle"],self.ct.byref(bounds)):
                raise ValueError
            x,y=(rect.left+rect.right)//2,(rect.top+rect.bottom)//2
            if rect.right<=rect.left or rect.bottom<=rect.top or not (bounds.left<=x<bounds.right and bounds.top<=y<bounds.bottom):
                raise ValueError
        except Exception:
            raise OperatorError("Controle UIA direcionado não pertence à janela aprovada ou não está visível. Nenhuma ação será enviada.") from None

    def point(self,scope,rect):
        self.check(scope,foreground=True)
        bounds=self.w.RECT()
        if not self.api.GetWindowRect(scope["handle"], self.ct.byref(bounds)):
            raise OperatorError("Não foi possível identificar a janela selecionada.")
        x,y=(rect.left+rect.right)//2,(rect.top+rect.bottom)//2
        # Refuse child controls outside the exact approved top-level window.
        if rect.right<=rect.left or rect.bottom<=rect.top or not (bounds.left<=x<bounds.right and bounds.top<=y<bounds.bottom):
            raise OperatorError("Controle não visível dentro da janela selecionada.")
        point=self.w.POINT(x,y)
        h=self.api.WindowFromPoint(point)
        if not h or self.api.GetAncestor(h,2)!=scope["handle"] or self.pid(h) not in self.allowed_pids(scope):
            raise OperatorError("Outra janela está cobrindo o controle.")
        if not self.api.SetCursorPos(x,y):
            raise OperatorError("Não foi possível mover o mouse.")
        self.check(scope,foreground=True)
        h=self.api.WindowFromPoint(point)
        if not h or self.api.GetAncestor(h,2)!=scope["handle"] or self.pid(h) not in self.allowed_pids(scope):
            raise OperatorError("O alvo visível mudou.")


class _SelectedProcess:
    """Minimal process check for the native Notepad wrapper (never terminates)."""
    def __init__(self,desktop,scope):
        self.desktop,self.scope=desktop,scope
        self.pid=scope["pid"]

    def poll(self):
        return None if self.desktop.identity(self.scope["handle"])==self.scope else 1


class _SelectedNotepad(_Notepad):
    def __init__(self,session,desktop):
        super().__init__(session)
        self.desktop=desktop
        self.proc=_SelectedProcess(desktop,session.scope)

    def open(self):
        self._init_api()
        self.hwnd=self.session.scope["handle"]
        self.desktop.check(self.session.scope)
        if self._name(self.hwnd,True).casefold() not in {"notepad","notepadapp"} or not self._blank_title(self._name(self.hwnd)):
            raise OperatorError("Selecione uma nota nova e sem título; notas existentes não são abertas.")
        editors=[h for h in self._enum(self.hwnd) if self._name(h,True).casefold() in
                 {"edit","richeditd2dpt","richedit20w","richedit50w"}]
        if len(editors)!=1:
            raise OperatorError("O editor desta versão do Bloco de Notas não é compatível.")
        self.editor=editors[0]
        self._check()
        if self._send(self.editor,0x000E)!=0:
            raise OperatorError("A nota selecionada não está vazia. Nenhum texto foi lido.")
        if not getattr(self.session,"foreground_acquired",False):
            self.desktop.activate(self.session.scope,self.session._gate)
        self._check(require_foreground=True)

    def _check(self,require_foreground=False):
        self.desktop.check(self.session.scope,require_foreground)
        super()._check(require_foreground)

# IDs of local arithmetic controls supplied by Windows Calculator. Never
# infer actions from arbitrary labels, menu commands or text on the screen.
_CALC_BUTTONS={**{f"num{i}button":str(i) for i in range(10)},
              "plusbutton":"+","minusbutton":"−","multiplybutton":"×","dividebutton":"÷",
              "equalbutton":"=","decimalseparatorbutton":",","negatebutton":"+/-",
              "percentbutton":"%","squarerootbutton":"√","squarebutton":"x²",
              "oneoverxbutton":"1/x","clearbutton":"Limpar cálculo","clearentrybutton":"Limpar entrada",
              "backspacebutton":"Apagar último dígito"}
_CALC_RESULTS={"calculatorresults","calculatorresult","display","calculatorresulttext"}
_CALC_RESULT_TEXT=re.compile(r"^[\d\s.,+\-−*/×÷=()%:eE]+$")


def _calc_meta(wrapper,pid):
    """Return only exact recognized arithmetic control or numeric result."""
    try:
        e=wrapper.element_info
        if e.process_id not in (pid if isinstance(pid,set) else {pid}) or not wrapper.is_visible():
            return None
        ident=str(e.automation_id).casefold()
        control_type=str(e.control_type)
        runtime=tuple(e.runtime_id or ())
        if not runtime:
            return None
        if control_type=="Button" and ident in _CALC_BUTTONS and wrapper.is_enabled():
            return ("button",ident,runtime,_CALC_BUTTONS[ident])
        if control_type=="Text" and ident in _CALC_RESULTS:
            # Calculator UIA often labels this as "Display is ..." or "A exibição é ...".
            name=str(e.name)[:200]
            match=re.search(r"(?i)(?:display is|display:|a exibi[cç][aã]o [ée]|a tela [ée]|resultado[: ]+)\s*(.*)$",name)
            value=(match.group(1) if match else name).strip()
            if value and _CALC_RESULT_TEXT.fullmatch(value):
                return ("result",ident,runtime,value)
    except Exception:
        return None
    return None


class _SelectedCalculator:
    def __init__(self,session,desktop):
        self.session,self.desktop=session,desktop
        self.window=None
        self.controls={}
        self.generation=0
        self.background=getattr(session,"targeted_baseline",None)

    def _gate(self,foreground=False):
        self.session._gate()
        if foreground and self.background:
            if self.desktop.check_targeted(self.session.scope,self.background):
                self.background=None  # Once acquired, never downgrade again.
        else:
            self.desktop.check(self.session.scope,foreground)

    def _pids(self):
        found=self.desktop.allowed_pids(self.session.scope)
        return found if isinstance(found,set) else {self.session.scope["pid"]}

    def open(self):
        self._gate()
        try:
            from pywinauto import Desktop
        except ImportError:
            raise OperatorError("Calculadora requer o componente de automação Windows (pywinauto). Atualize o PatyHub.") from None
        self.window=Desktop(backend="uia").window(handle=self.session.scope["handle"]).wrapper_object()
        if self.window.element_info.process_id!=self.session.scope["pid"]:
            raise OperatorError("A interface da Calculadora pertence a outro processo.")
        if not getattr(self.session,"foreground_acquired",False):
            self.background=self.desktop.activate(self.session.scope,self.session._gate,allow_targeted=True)
        self._gate(True)

    @private
    def observe(self):
        self._gate(True)
        self.controls={}
        self.generation+=1
        entries=[]
        results=[]
        for wrapper in self.window.descendants(depth=10)[:250]:
            self._gate(True)
            item=_calc_meta(wrapper,self._pids())
            if not item:
                continue
            if item[0]=="result":
                results.append(item[3])
                continue
            if len(entries)>=MAX_CONTROLS:
                break
            cid=f"c{self.generation}-{len(entries)+1}"
            entries.append({"id":cid,"kind":"button","label":item[3]})
            self.controls[cid]=(wrapper,item)
        if not entries:
            raise OperatorError("A Calculadora aberta não oferece controles aritméticos compatíveis.")
        return {"mode":"window","title":"Calculadora","text":"Resultado observado: "+", ".join(dict.fromkeys(results)) if results else "Resultado não disponível pelo controle de acessibilidade.",
                "controls":entries,"focus_mode":"uia_targeted" if self.background else "foreground",
                "note":("Foco não confirmado pelo Windows; somente Invoke UIA direcionado, sem mover o mouse ou teclado. " if self.background else "")+
                       "Calculadora local, somente controles aritméticos. Nenhum outro menu ou aplicativo é autorizado."}

    @private
    def act(self,action):
        self._gate(True)
        if action.get("action")!="click":
            raise OperatorError("A Calculadora aceita apenas cliques em botões aritméticos observados.")
        cid=action.get("control_id")
        control=self.controls.pop(cid,None) if isinstance(cid,str) else None
        if not control:
            raise OperatorError("Controle não observado ou antigo; observe novamente.")
        wrapper,old=control
        self.controls.clear()
        if _calc_meta(wrapper,self._pids())!=old:
            raise OperatorError("O controle aritmético mudou.")
        if self.background:
            self.desktop.targeted_control(self.session.scope,wrapper)
        else:
            self.desktop.point(self.session.scope,wrapper.rectangle())
        self._gate(True)
        if _calc_meta(wrapper,self._pids())!=old:
            raise OperatorError("O controle aritmético mudou.")
        # Exact UIA Invoke only. In foreground, point() also moved the visible
        # cursor. If Windows denied initial focus, never send global input.
        wrapper.invoke()

    def close(self):
        pass # never close user's selected Calculator


class _SelectedWindow:
    def __init__(self,session):
        self.session=session
        self.backend=None

    def open(self):
        desktop=_WindowsDesktop()
        desktop.check(self.session.scope)
        if self.session.scope["app"]=="notepad":
            self.backend=_SelectedNotepad(self.session,desktop)
        else:
            self.backend=_SelectedCalculator(self.session,desktop)
        self.backend.open()

    @private
    def observe(self):
        return self.backend.observe()

    @private
    def act(self,action):
        self.backend.act(action)

    def close(self):
        if self.backend:
            self.backend.close()


def list_desktop_windows():
    """List compatible native windows only, with generic label, never title contents."""
    if os.name!="nt":
        return []
    desktop=_WindowsDesktop()
    rows=[]
    for hwnd in desktop.handles():
        scope=desktop.identity(hwnd)
        if not scope:
            continue
        if scope["app"]=="notepad":
            # Discovery doesn't inspect the document title/content. open() only
            # accepts a verified untitled blank editor before reading any text.
            title="Bloco de Notas (somente nota nova e vazia)"
        else:
            title=_APP_LABELS["calculator"]
        rows.append({k:v for k,v in scope.items() if k!="mode"}|{"title":title})
        if len(rows)>=24:
            break
    return rows

def custom_tools(workspace):
    from .core_harness.tool_builder import catalog
    return list(catalog(workspace))
