"""Visible, bounded public search. The query is supplied by the user, not a model."""
import os
import re
import secrets
import webbrowser
import time
import urllib.parse
from .operator_tools import OperatorError,OperatorSession,_typed
from .sandbox_runtime.browser_stream import gate as browser_gate
from .native_visual_search import run_native_visual_search

_REQUEST = re.compile(
    r"(?i)\A\s*(?:(?:abra|abre|abrir)\s+(?:o\s+)?(?:meu\s+)?navegador(?:\s+na\s+(?:minha\s+)?tela)?"
    r"\s*(?:,\s*|\s+e\s+)(?:(?:acesse|entre\s+no|abra)\s+(?:o\s+)?google\s*(?:,\s*|\s+e\s+))?)?"
    r"(?:pesquise|pesquisa|pesquisar|busque|procure)\s+(?:no\s+google|na\s+internet|na\s+web)\s+(?:por\s+|sobre\s+)?"
    r"(?P<term>.+?)(?P<enter>\s*(?:,|\s+e)\s+(?:entre|acesse|abra)\s+(?:no\s+|o\s+)?site)?\s*[.!?]?\s*\Z"
)
_EXPLICIT = re.compile(r"(?i)\A\s*(?:abra|abre|abrir)\s+(?:o\s+)?(?:meu\s+)?navegador(?:\s+na\s+(?:minha\s+)?tela)?\s*(?:,\s*|\s+e\s+)(?:acesse|entre\s+no|abra)\s+(?:o\s+)?google\s*(?:,\s*|\s+e\s+)(?:pesquise|pesquisa|busque|procure)\s+(?:por\s+|sobre\s+)?(?P<term>.+?)\s*[.!?]?\s*\Z")
_PUBLIC_GOOGLE="https://www.google.com/"
_COMPOUND=re.compile(r"(?i)(?:\s(?:e|depois|em seguida)\s+(?:clique|digite|baixe|envie|faça|faca|copie|salve|entre|abra|compare|compara|resuma|resume|crie|cria|organize|traga|liste|gere|monte)\b|[,;.]\s*(?:compare|compara|resuma|resume|crie|cria|organize|traga|liste|gere|monte)\b)")
_PUBLIC_OLX="https://www.olx.com.br/"
_FIND=r"(?:pesquise|pesquisa|pesquisar|busque|busca|procure|encontre|encontra|encontrar|ache|acha|achar|localize|localiza|localizar)"
_SITES={"olx":"olx.com.br","mercado livre":"mercadolivre.com.br","youtube":"youtube.com",
        "wikipedia":"wikipedia.org","wikipédia":"wikipedia.org"}
_NAMED_SITE=re.compile(r"(?i)\A\s*"+_FIND+r"\s+(?:no|na|em)\s+(?:site\s+(?:do|da|de)\s+)?(?P<site>olx|mercado livre|youtube|wikip[eé]dia|(?:[a-z0-9-]+\.)+[a-z]{2,})\s+(?:por\s+|sobre\s+)?(?P<term>.+?)\s*[.!?]?\s*\Z")
_NAMED_AFTER=re.compile(r"(?i)\A\s*"+_FIND+r"\s+(?P<term>.+?)\s+(?:no|na|em)\s+(?:site\s+(?:do|da|de)\s+)?(?P<site>olx|mercado livre|youtube|wikip[eé]dia|(?:[a-z0-9-]+\.)+[a-z]{2,})\s*[.!?]?\s*\Z")
_FIND_WEB=re.compile(r"(?i)\A\s*"+_FIND+r"\s+(?:no\s+google|na\s+internet|na\s+web)\s+(?:por\s+|sobre\s+)?(?P<term>.+?)\s*[.!?]?\s*\Z")
_SIMPLE_VEHICLE=re.compile(r"(?i)\A(?:algum[ao]?\s+|um[ao]?\s+|uns\s+)?(?:ve[ií]culos?|carros?|autom[oó]veis?|autom[oó]vel)\s+(?:at[eé]|por at[eé])\s+(?:R\$\s*)?(?P<amount>\d+(?:[.,]\d+)?)\s*(?P<mil>mil)?(?:\s+reais)?\Z")
def _site_name(site):
    site=site.lower()
    return _SITES.get(site,site)
def _site_query(term,site):
    return f"site:{site} {term}"
def _vehicle_price(term):
    match=_SIMPLE_VEHICLE.fullmatch(term)
    if not match:return None
    amount=match["amount"]
    try:
        if match["mil"]:return int(float(amount.replace(",","."))*1000)
        return int(amount.replace(".","").split(",")[0])
    except ValueError:return None
def parse_search_task(objective):
    if not isinstance(objective,str) or len(objective)>240:return None
    m=_REQUEST.fullmatch(objective) or _EXPLICIT.fullmatch(objective)
    if not m:
        m=_NAMED_SITE.fullmatch(objective) or _NAMED_AFTER.fullmatch(objective) or _FIND_WEB.fullmatch(objective)
    if not m:return None
    term=m.group("term").strip()
    if not term or _COMPOUND.search(term) or "\n" in term:return None
    result={"term":term,"enter":bool(m.groupdict().get("enter"))}
    if m.groupdict().get("site"):
        site=_site_name(m["site"])
        # DNS and navigation validation remains at the operator boundary.
        if site.endswith((".local",".localhost",".internal",".test",".invalid")):return None
        result["site"]=site
        if site=="olx.com.br":
            price=_vehicle_price(term)
            if price and 1000<=price<=10_000_000:result["vehicle_price"]=price
    return result

def _display(cancel,checked,display_seconds):
    until=time.monotonic()+display_seconds
    while time.monotonic()<until:
        checked()
        if cancel.wait(min(.25,max(0,until-time.monotonic()))):break
    checked()

def _open_system_browser(url):
    # Windows shell selects the registered default browser (existing session if supported).
    # This does not attach to, read, close, or automate any personal tab or credentials.
    if os.name=="nt":
        os.startfile(url)
        return True
    return webbrowser.open(url,new=2)


def run_search_task(parsed,cancel,event,gate,session_factory=OperatorSession,display_seconds=12,*,system_browser=None,opener=_open_system_browser,visual_browser=None,visual_driver=run_native_visual_search):
    term=_typed(parsed["term"],240)
    gate()
    if cancel.is_set():raise OperatorError("Pesquisa cancelada.")
    system_browser=(os.name=="nt") if system_browser is None else system_browser
    visual_browser=system_browser and ((os.name=="nt") if visual_browser is None else visual_browser)
    visual_confirmed=False
    generation=browser_gate.generation
    def checked():
        gate()
        if cancel.is_set():raise OperatorError("Pesquisa cancelada.")
        if browser_gate.blind or generation!=browser_gate.generation:
            raise OperatorError("Controle manual ativo; pesquisa interrompida.")
    site=parsed.get("site")
    query=_typed(_site_query(term,site) if site else term,240)
    google_url=_PUBLIC_GOOGLE+"search?"+urllib.parse.urlencode({"q":query})
    bing_url="https://www.bing.com/search?"+urllib.parse.urlencode({"q":query})
    olx_url=None
    if site=="olx.com.br" and parsed.get("vehicle_price"):
        olx_url=_PUBLIC_OLX+"autos-e-pecas/carros-vans-e-utilitarios?"+urllib.parse.urlencode({"pe":parsed["vehicle_price"]})
    if system_browser:
        checked()
        marker=secrets.token_hex(8) if visual_browser else None
        visual_url=_PUBLIC_GOOGLE+"?patyhub_view="+marker if marker else None
        try:opened=opener(visual_url or olx_url or google_url)
        except (OSError,ValueError):opened=False
        checked()
        if not opened:raise OperatorError("O Windows não aceitou abrir o navegador padrão. Nenhuma janela separada foi aberta.")
        event("Endereço encaminhado ao navegador padrão; a aba permanece sob teu controle.")
        if visual_browser:
            visual_confirmed=visual_driver(query,cancel,checked,event,marker=marker) is True
            checked()
        event("Conferindo fontes públicas em segundo plano, sem ler teu perfil.")
    else:event("Abrindo navegador dedicado visível, sem utilizar seu perfil pessoal.")
    def visual_result(result):
        if not visual_browser:return result
        if visual_confirmed:return result+"\nPesquisa visual: consulta digitada e navegação confirmada na aba do navegador padrão."
        prefix="" if result.startswith("Pesquisa parcial:") else "Pesquisa parcial: "
        return prefix+result+"\nOperação visual não confirmada (campo, foco ou navegação); o controle foi interrompido. A aba permanece aberta."
    def session_for(url):
        scope={"mode":"browser","start_url":url,"allow_search":True}
        if system_browser:return session_factory(scope,cancel=cancel,background_public=True)
        return session_factory(scope,cancel=cancel)
    def display(seconds):
        if not system_browser:_display(cancel,checked,seconds)
    if olx_url:
        price=parsed["vehicle_price"];url=olx_url
        try:
            checked()
            with session_for(url) as session:
                try:
                    observed=session.search_public_olx(price,checked,event)
                except OperatorError as exc:
                    checked();event(f"OLX: {str(exc)[:250]}"+(" A aba do navegador padrão continua sob teu controle." if system_browser else " Janela mantida por alguns segundos para inspeção."))
                    display(display_seconds)
                    raise
                if not observed.get("entries"):event("Nenhum preço confirmado ainda; mantendo a página de pesquisa disponível para inspeção.")
                checked();display(display_seconds)
            entries=observed.get("entries",[])
            if entries:
                rows=[("Abri a pesquisa no navegador padrão e conferi anúncios públicos em segundo plano." if system_browser else "Abri a OLX e encontrei anúncios públicos exibindo preço dentro do limite.")+" Não confirmei disponibilidade com os vendedores."]
                for entry in entries:
                    rows.append(f"• {entry['title']} — {entry['price_text']}\n{entry['url']}")
                return visual_result("\n".join(rows)+f"\nPesquisa: {url}")
            event("Página da OLX aberta, mas nenhum anúncio com preço verificável foi identificado. Buscando links públicos indexados.")
        except OperatorError as exc:
            checked()
            event(f"OLX: {str(exc)[:250]} Vou consultar apenas resultados públicos indexados; nenhuma verificação será contornada.")
    # Independent, finite routes, both carrying only the original public query.
    # Scope is rechecked before every attempt, and CAPTCHA is never solved.
    confirmed=[];links=[];failures=[]
    for name,start_url,method,manual_url in (
        ("Google",google_url if system_browser else _PUBLIC_GOOGLE,"search_public_google",google_url),
        ("Bing",bing_url,"search_public_bing",bing_url),
    ):
        checked()
        event(f"Tentando pesquisa pública: {name}.")
        try:
            with session_for(start_url) as session:
                try:
                    url=getattr(session,method)(query,checked,event)
                except OperatorError as exc:
                    checked()
                    event(f"{name}: {str(exc)[:250]}"+ (" A aba do navegador padrão continua disponível; nenhuma verificação será contornada." if system_browser else " Mantendo a janela visível para inspeção, sem contornar verificações."))
                    # Keep the last successful navigation visible while the user can observe.
                    display(display_seconds if name=="Google" else min(30,display_seconds*2))
                    raise
                checked()
                found=session.observed_site_links(site,checked) if site else []
                checked()
                confirmed.append((name,url))
                for row in found:
                    if not any(x["url"]==row["url"] for x in links):links.append(row)
                event(f"{name}: consulta confirmada"+(f"; {len(found)} link(s) do domínio solicitado exibidos." if site else "."))
                display(display_seconds)
            # For general searches one confirmed page is enough. For site search,
            # also try the alternate engine when no verified target link was seen.
            if not site or links:break
        except OperatorError as exc:
            checked()
            failures.append(name)
            # Only application-produced sanitized failures are retained.
            event(f"{name}: {str(exc)[:250]} Continuando pelas alternativas públicas autorizadas.")
        except Exception:
            checked()
            failures.append(name)
            event(f"{name}: não foi possível concluir a leitura da página. Tentando alternativa pública.")
    checked()
    if not confirmed:
        return visual_result("Pesquisa parcial: não consegui confirmar nenhuma página de resultados automaticamente. Nenhum anúncio ou preço foi verificado. Links de pesquisa preparados para continuar manualmente: "+((olx_url+" ou ") if olx_url else "")+google_url+" ou "+bing_url)
    first_name,first_url=confirmed[0]
    if site:
        result=f"Pesquisa parcial: consultei {', '.join(n for n,_ in confirmed)} {'em segundo plano' if system_browser else 'no navegador visível'} por “{term}”, restringindo ao site {site}. Resultados: {first_url}"
        if links:
            result+="\nLinks públicos realmente exibidos na pesquisa (não verifiquei os preços ou disponibilidade de cada anúncio):"
            result+="".join(f"\n• {r['title']} — {r['url']}" for r in links[:5])
        else:
            result+="\nNão consegui confirmar anúncios individuais ou preços; o link acima abre a pesquisa realizada."
        if failures:result+="\nAlgumas tentativas não puderam ser confirmadas: "+", ".join(failures)+"."
    else:
        result=f"Pesquisa realizada {'em segundo plano; endereço aberto no navegador padrão' if system_browser else 'no navegador visível'} ({first_name}) por “{term}”. Resultados: {first_url}"
        if failures:result+="\nA primeira opção não respondeu corretamente; usei uma alternativa pública."
    if parsed["enter"]:
        if not result.startswith("Pesquisa parcial:"):result="Pesquisa parcial: "+result
        result+=" Ainda NÃO entrei no site: escolha um resultado na página."
    return visual_result(result)
