"""Chromium regression of the one authenticated neural console.

The browser routes only synthetic PHP-rendered fixture data, never production.
Run with Python Playwright + Chromium; PHP_BIN/CHROMIUM_BIN are optional.
"""
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
php = os.environ.get("PHP_BIN", "php")
pages = {case: subprocess.check_output([php, "-n", str(HERE / "device-selection-fixture.php"), case, "page"], text=True)
         for case in ("owned", "update", "update-running", "update-success", "update-error", "update-old", "history", "history-search", "history-search-none", "history-foreign", "mission", "offline", "foreign", "missing", "overview",
                      "paused-operation", "devices", "devices-paused", "devices-renamed", "devices-removed",
                      "settings", "settings-fila", "settings-trabalho", "settings-conhecimento", "settings-controle", "account-menu", "overview-panel", "billing", "profile", "support", "devices-empty")}
assert all("<!doctype html>" in html for html in pages.values())

with sync_playwright() as pw:
    kwargs = {"headless": True, "args": ["--no-sandbox"]}
    if os.environ.get("CHROMIUM_BIN"):
        kwargs["executable_path"] = os.environ["CHROMIUM_BIN"]
    browser = pw.chromium.launch(**kwargs)
    for width, height in [(1440, 900), (390, 844)]:
        context = browser.new_context(viewport={"width": width, "height": height})
        page = context.new_page()
        page.set_default_timeout(7000)
        page.clock.install()
        queries, posts = [], []
        stale, paused, devices_case = [False], [False], ["devices"]
        history_enabled = [True]
        update_override=[None]

        def route(req):
            path = urlparse(req.request.url)
            if path.path.endswith(".svg"):
                req.fulfill(status=200, content_type="image/svg+xml", body=(HERE.parent/"public"/"paty-logo.svg").read_text())
                return
            query = parse_qs(path.query)
            queries.append(query)
            dev = query.get("device", [""])[0]
            mode = query.get("mode", [""])[0]
            view = query.get("view", [""])[0]
            panel = query.get("panel", [""])[0]
            if req.request.method == "POST":
                form = parse_qs(req.request.post_data or "")
                posts.append(form)
                assert form["csrf"] == ["qa-token"] and form["device"] == ["101"]
                action = form["action"][0]
                if action == "device_submit":
                    assert re.fullmatch(r"[a-f0-9]{32}", form["request_id"][0])
                    if form["kind"] == ["chat"]:
                        assert form["chat_id"] == ["c"*32] and form["objective"] == ["Continuar conversa QA"]
                    else:
                        assert form["kind"] == ["computer"] and form["objective"] == ["Teste explícito de operação"]
                elif action == "device_pause":
                    devices_case[0] = "devices-paused"
                elif action == "device_resume":
                    devices_case[0] = "devices"
                elif action == "device_rename":
                    assert form["name"] == ["Mesa Nova"]
                    devices_case[0] = "devices-renamed"
                elif action == "device_revoke":
                    assert form["confirm_revoke"] == ["1"]
                    devices_case[0] = "devices-removed"
                else:
                    raise AssertionError(action)
            if view=="operation" and query.get("qa_update"):
                case=update_override[0] or query["qa_update"][0]
            elif view=="operation" and query.get("chat_search") and history_enabled[0]:
                case="history-search" if query["chat_search"]==["Resposta local"] else "history-search-none"
            elif view=="operation" and query.get("chat") and history_enabled[0]:
                case="history" if query.get("chat")==["c"*32] else "history-foreign"
            elif view in ("devices", "downloads"):
                case = devices_case[0]
            elif view in ("billing", "profile", "support"):
                case = view
            elif panel in ("settings","account","overview","fila","trabalho","conhecimento","controle"):
                case = {"settings":"settings","account":"account-menu","overview":"overview-panel","fila":"settings-fila","trabalho":"settings-trabalho","conhecimento":"settings-conhecimento","controle":"settings-controle"}[panel]
            else:
                case = ("foreign" if stale[0] else "offline" if dev == "102"
                        else "missing" if not dev else "overview" if view == "account"
                        else "paused-operation" if paused[0] else "mission" if mode == "mission" else "owned")
            req.fulfill(status=200, content_type="text/html; charset=utf-8", body=pages[case])

        page.route("http://portal.test/**", route)
        page.goto("http://portal.test/?view=operation&device=101")
        expect(page.locator(".neural-board")).to_have_count(1)
        expect(page.locator(".portal-sidebar")).to_have_count(0)
        expect(page.locator(".neural-orb")).to_be_visible()
        expect(page.locator(".neural-chat")).to_contain_text("QA objetivo permitido")
        expect(page.locator(".neural-system")).to_have_count(0)
        expect(page.locator(".neural-picker-option.selected")).to_have_attribute("value","101")
        expect(page.locator(".neural-sidebar .neural-sidebar-computer")).to_contain_text("PC próprio & A")
        expect(page.locator(".neural-titlebar .neural-brand")).to_be_visible()
        expect(page.locator('input[name="action"][value="device_submit"]')).to_have_count(1)
        expect(page.locator('[data-live-panel="connection"] .connection-dot')).to_have_attribute("aria-label","Computador online")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "horizontal overflow"
        if width > 820:
            assert page.evaluate("document.documentElement.scrollHeight <= innerHeight"), "outer vertical scroll"
        assert page.locator("canvas.presence-particles").count()==1
        expect(page.locator("#neural-objective")).to_have_attribute("placeholder","O que quer que eu faça?" if page.locator("#neural-kind").input_value()=="computer" else "Fale comigo" if page.locator("#neural-kind").input_value()=="chat" else "Descreva a tarefa")
        assert page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(7, 19, 28)"
        chatbox = page.locator(".neural-chat").bounding_box()
        orbbox = page.locator(".neural-center").bounding_box()
        composebox = page.locator(".neural-composer").bounding_box()
        assert chatbox and orbbox and composebox
        assert chatbox["y"] >= orbbox["y"] + orbbox["height"] - 1
        assert composebox["y"] >= chatbox["y"] + chatbox["height"] - 1
        if width > 820:
            assert page.locator(".neural-sidebar").bounding_box()["x"] < orbbox["x"]
        if os.environ.get("QA_SCREENSHOT_DIR"):
            page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"portal-neural-{width}.png"),full_page=True,animations="disabled")

        # Sidebar state chevron and informational dashboard (no buried redirects).
        toggle=page.locator("[data-sidebar-toggle]")
        if width>820:
            expect(toggle).to_have_attribute("aria-expanded","true")
            toggle.click();expect(toggle).to_have_attribute("aria-expanded","false");expect(page.locator(".neural-sidebar")).to_be_hidden()
            toggle.click();expect(toggle).to_have_attribute("aria-expanded","true")
        else:
            expect(toggle).to_have_attribute("aria-expanded","false");toggle.click()
        page.locator(".neural-sidebar").get_by_role("link",name="Painel",exact=True).click()
        page.wait_for_url("**panel=overview")
        expect(page.locator(".neural-page-label").get_by_text("Painel",exact=True)).to_be_visible()
        expect(page.locator(".client-hero a,.client-kpi a,.client-grid a")).to_have_count(0)
        if width<=820: page.locator("[data-sidebar-toggle]").click()
        page.locator(".neural-sidebar").get_by_role("link",name="Fila",exact=True).click()
        page.wait_for_url("**panel=fila")
        expect(page.locator("#settings-app")).to_have_attribute("data-direct-group","")
        expect(page.locator("[data-settings-tab]")).to_have_text(["Fila","Modelos","Permissões"])
        # Each work/knowledge/control group opens its actual synced center once.
        for label,panel,expected_tabs in [("Trabalho","trabalho",["Agentes","Metas","Monitoramento","Entrada"]),("Conhecimento","conhecimento",["Pesquisa","Espaços","Estúdio","Armazenamento"]),("Controle","controle",["Aprovações","Auditoria"])]:
            expect(page.locator(".neural-sidebar").get_by_role("link",name=label,exact=True)).to_have_count(0)
            gear=page.locator(".neural-settings-menu>summary")
            gear.click()
            expect(page.locator(".neural-settings-popover")).to_be_visible()
            expect(page.locator(".neural-settings-popover a")).to_have_text(["Configurações","Trabalho","Conhecimento","Controle"])
            page.locator(".neural-settings-popover").get_by_role("link",name=label,exact=True).click()
            page.wait_for_url("**panel="+panel)
            expect(page.locator(".neural-page-label")).to_have_text(label)
            expect(page.locator("[data-settings-tab]")).to_have_text(expected_tabs)
            expect(page.locator(".neural-nav-group")).to_have_count(0)
            page.locator(".neural-settings-menu>summary").click()
            expect(page.locator(".neural-settings-popover").get_by_role("link",name=label,exact=True)).to_have_attribute("aria-current","page")
            page.keyboard.press("Escape")
            expect(page.locator(".neural-settings-popover")).to_be_hidden()
        page.goto("http://portal.test/?view=operation&device=101")

        # One click dispatches only to the currently selected computer. A blocked
        # or running instance exposes an informative receipt instead of a duplicate POST.
        page.goto("http://portal.test/?view=operation&device=101&qa_update=update")
        expect(page.locator(".update-compact-form input[name=device]")).to_have_value("101")
        expect(page.locator(".update-compact-form input[name=confirm_update]")).to_have_value("1")
        expect(page.get_by_role("button",name="Atualizar aplicativo: PC próprio & A")).to_be_visible()
        assert not posts
        update_override[0]="update-old";page.clock.fast_forward(8000)
        expect(page.locator(".update-compact-form")).to_have_count(0);expect(page.locator(".update-compact-details")).to_have_count(1);update_override[0]=None
        page.goto("http://portal.test/?view=operation&device=101&qa_update=update-running")
        expect(page.locator(".device-update")).to_contain_text("Instalando pacote oficial");expect(page.locator(".update-compact-form")).to_have_count(0)
        if os.environ.get("QA_SCREENSHOT_DIR"):
            page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"portal-update-{width}.png"),full_page=True,animations="disabled")
        expect(page.locator(".update-spinner")).to_have_count(1)
        update_override[0]="update-success";page.clock.fast_forward(8000)
        expect(page.locator('[data-update-outcome="success"]')).to_be_visible()
        expect(page.locator(".update-spinner")).to_have_count(0)
        expect(page.locator("[data-dismiss-update]")).to_have_count(0)
        page.clock.fast_forward(4100)
        expect(page.locator(".update-compact-receipt")).not_to_have_attribute("open","")
        update_override[0]=None
        page.goto("http://portal.test/?view=operation&device=101&qa_update=update-error")
        expect(page.locator('[data-update-outcome="error"]')).to_be_visible()
        page.clock.fast_forward(4100)
        expect(page.locator('[data-update-outcome="error"]')).to_be_visible()
        page.get_by_role("button",name="Fechar aviso de atualização").click()
        expect(page.locator(".update-compact-receipt")).not_to_have_attribute("open","")
        page.goto("http://portal.test/?view=operation&device=101&qa_update=update-old")
        expect(page.locator(".device-update")).to_contain_text("Permitir atualização pelo portal");expect(page.locator(".update-compact-form")).to_have_count(0)
        page.goto("http://portal.test/?view=operation&device=101")

        # Selecting another device is explicit; offline never exposes Send.
        if not page.locator(".neural-picker>summary").is_visible():page.locator("[data-sidebar-toggle]").click()
        page.locator(".neural-picker>summary").click(); page.locator('.neural-picker-option[value="102"]').click()
        page.wait_for_url("**device=102")
        expect(page.locator('[data-live-panel="connection"] .connection-dot')).to_have_attribute("aria-label","Computador offline")
        expect(page.locator('input[name="action"][value="device_submit"]')).to_have_count(0)
        if not page.locator(".neural-picker>summary").is_visible():page.locator("[data-sidebar-toggle]").click()
        page.locator(".neural-picker>summary").click(); page.locator('.neural-picker-option[value="101"]').click()
        page.wait_for_url("**device=101")
        expect(page.locator(".neural-picker-option.selected")).to_have_attribute("value","101")
        # Pilot changes the permitted form option, but does not send anything.
        page.locator('[data-remote-kind="computer"]').click()
        expect(page.locator("#neural-kind")).to_have_value("computer")
        assert posts == []
        page.locator("#neural-objective").fill("Teste explícito de operação")
        page.get_by_role("button",name="Enviar",exact=True).click()
        expect(page.locator(".neural-picker-option.selected")).to_have_attribute("value","101")
        assert posts[-1]["action"] == ["device_submit"]

        if width<=820: page.locator("[data-sidebar-toggle]").click()
        page.locator(".neural-sidebar").get_by_role("link",name="Tarefas",exact=True).click()
        page.wait_for_url("**mode=mission")
        pending=page.locator('[data-job="'+("d"*32)+'"]')
        cancel=pending.get_by_role("button",name="Cancelar envio")
        expect(cancel).to_be_visible();expect(cancel.locator("svg")).to_have_count(1);expect(cancel).to_have_text("")
        completed=page.locator('[data-job="'+("e"*32)+'"]')
        expect(completed.get_by_role("button",name="Cancelar envio")).to_have_count(0)
        detail=completed.locator("summary.task-action-icon")
        expect(detail).to_have_attribute("aria-label","Detalhes do resultado");expect(detail).to_have_text("")
        detail.click();body=completed.locator(".task-receipt-body");expect(body).to_be_visible();expect(body).to_have_text("Evidência <script>QA</script>")
        assert body.evaluate("(e)=>getComputedStyle(e).backgroundColor")=="rgb(12, 37, 48)"
        assert body.evaluate("(e)=>getComputedStyle(e).color")=="rgb(224, 244, 237)"
        detail.click()
        running=page.locator('[data-job="'+("b"*32)+'"]')
        expect(running.get_by_role("button",name="Pausar tarefa")).to_be_visible()
        expect(running.get_by_role("button",name="Cancelar tarefa")).to_be_visible()
        expect(running.get_by_role("button",name="Retomar tarefa")).to_have_count(0)
        expect(running.locator('input[name="action"][value="device_job_control"]')).to_have_count(2)
        running.locator("summary.task-action-icon").click()
        expect(running.locator(".task-evidence-file")).to_contain_text("teste.txt")
        expect(running.locator(".task-evidence-file a")).to_have_count(0)
        running.locator("summary.task-action-icon").click()

        expect(page.locator('select[name="kind"] option[value="mission"]')).to_have_count(1)
        expect(page.locator('input[name="device"][value="101"]').first).to_have_count(1)
        page.locator("#neural-objective").fill("Rascunho não pode sumir")
        page.locator("#neural-objective").blur()
        page.clock.fast_forward(8000)
        expect(page.locator("[data-live-status]")).to_contain_text("Atualizado às")
        expect(page.locator("#neural-objective")).to_have_value("Rascunho não pode sumir")
        assert queries[-1]["device"] == ["101"] and queries[-1]["mode"] == ["mission"]

        # External pause/revoke keeps a typed draft, disabling Send.
        paused[0] = True
        page.clock.fast_forward(8000)
        expect(page.locator("[data-live-status]")).to_contain_text("Acesso indisponível")
        expect(page.locator('[data-live-panel="composer"] button[type="submit"]')).to_be_disabled()
        expect(page.locator("#neural-objective")).to_have_value("Rascunho não pode sumir")
        paused[0] = False
        page.clock.fast_forward(8000)
        expect(page.locator('[data-live-panel="composer"] button[type="submit"]')).to_be_enabled()
        stale[0] = True
        page.clock.fast_forward(8000)
        expect(page.locator("[data-live-status]")).to_contain_text("não está mais disponível")
        expect(page.locator('[data-live-panel="composer"] button[type="submit"]')).to_be_disabled()
        expect(page.locator("#neural-objective")).to_have_value("Rascunho não pode sumir")
        expect(page.locator('[data-live-panel="connection"] .connection-dot')).to_have_attribute("aria-label","Nenhum computador selecionado")

        # Synced chat is the actual selected local transcript, not task receipts.
        stale[0] = False
        page.goto("http://portal.test/?view=operation&device=101&chat="+"c"*32)
        expect(page.locator("[data-chat-message]")).to_have_count(2)
        expect(page.locator("[data-job]")).to_have_count(0)
        expect(page.locator(".neural-chat-link.active")).to_have_attribute("aria-current","page")
        expect(page.locator("#neural-kind")).to_have_value("chat")
        expect(page.locator(".neural-chat")).to_contain_text("Conversa anterior QA")
        if os.environ.get("QA_SCREENSHOT_DIR"):
            page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"portal-chat-{width}.png"),full_page=True,animations="disabled")
        page.locator("#neural-objective").fill("Continuar conversa QA")
        page.get_by_role("button",name="Enviar",exact=True).click()
        assert posts[-1]["chat_id"] == ["c"*32]
        page.locator("#neural-objective").fill("Rascunho privado")
        history_enabled[0]=False
        page.clock.fast_forward(8000)
        expect(page.locator("[data-chat-message]")).to_have_count(0)
        expect(page.locator("#neural-objective")).to_have_value("Rascunho privado")
        expect(page.get_by_role("button",name="Enviar",exact=True)).to_be_disabled()
        history_enabled[0]=True
        page.goto("http://portal.test/?view=operation&device=101&chat="+"f"*32)
        expect(page.locator("[data-chat-message]")).to_have_count(0)
        expect(page.locator('input[name="action"][value="device_submit"]')).to_have_count(0)

        # Settings replace the center instead of obscuring the shell.
        stale[0] = False
        page.goto("http://portal.test/?view=operation&device=101")
        page.locator(".neural-settings-menu>summary").focus()
        page.keyboard.press("Enter")
        expect(page.locator(".neural-settings-popover")).to_be_visible()
        page.locator(".neural-page-label").click()
        expect(page.locator(".neural-settings-popover")).to_be_hidden()
        page.locator(".neural-settings-menu>summary").click()
        page.locator(".neural-settings-popover").get_by_role("link",name="Configurações").click()
        page.wait_for_url("**panel=settings")
        expect(page.locator(".neural-view-content")).to_be_visible()
        expect(page.locator(".neural-drawer")).to_have_count(0)
        expect(page.locator(".neural-orb")).to_have_count(0)
        expect(page.locator("[data-settings-tab]")).to_have_count(10)
        assert page.locator(".settings-tabs").evaluate("(el)=>getComputedStyle(el).flexWrap") == "nowrap"
        for tab in page.locator("[data-settings-tab]").all():
            assert tab.locator("svg").count() == 1
            assert tab.evaluate("(el)=>getComputedStyle(el).flexDirection") == "column"
        expect(page.locator(".neural-page-label")).to_have_text("Configurações")
        expect(page.locator(".neural-view-heading")).to_have_count(0)
        page.get_by_role("button",name="Permissões",exact=True).click()
        expect(page.locator("#permissoes")).to_be_visible()
        expect(page.locator("#voz")).to_be_hidden()
        expect(page.locator("#aparencia")).to_be_hidden()
        if width<=820: page.locator("[data-sidebar-toggle]").click()
        page.locator(".neural-profile>summary").click()
        expect(page.locator(".neural-profile-menu")).to_be_visible()
        expect(page.locator(".neural-profile>summary")).to_contain_text("Profissional")
        page.locator(".neural-profile-menu").get_by_role("link",name="Conta").click()
        page.wait_for_url("**panel=account")
        for label, view, field in [("Plano","billing",'input[name="action"][value="request_plan"]'),
                                   ("Perfil","profile",'input[name="action"][value="profile"]'),
                                   ("Atendimento","support",'input[name="action"][value="ticket"]')]:
            if width<=820: page.locator("[data-sidebar-toggle]").click()
            page.locator(".neural-profile>summary").click()
            page.locator(".neural-profile-menu").get_by_role("link",name=label,exact=True).click()
            page.wait_for_url(f"**view={view}&device=101")
            expect(page.locator(".neural-board")).to_have_count(1)
            expect(page.locator(".neural-view-content").locator(field)).to_have_count(1)
            if label=="Perfil":
                box=page.locator(".photo-picker .profile-avatar").bounding_box();assert box and abs(box["width"]-120)<2 and abs(box["height"]-120)<2
                expect(page.locator('.photo-picker input[type="file"]')).to_have_count(1)
                if os.environ.get("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"portal-profile-{width}.png"))
            if label=="Plano":
                expect(page.locator(".account-plan-card")).to_be_visible()
                assert page.locator(".account-plan-card").evaluate("e=>getComputedStyle(e).backgroundColor")=="rgb(12, 41, 52)"
                if os.environ.get("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"portal-plan-{width}.png"))

            page.goto("http://portal.test/?view=operation&device=101&panel=account")
        if width<=820: page.locator("[data-sidebar-toggle]").click()
        page.locator(".neural-sidebar-computer").click();page.locator(".neural-picker-popover").get_by_role("link",name="Computadores",exact=True).click()
        page.wait_for_url("**view=devices&device=101")
        expect(page.locator(".neural-view-content .computer-toolbar")).to_have_count(1)
        expect(page.locator(".computer-download")).to_have_attribute("href","https://github.com/marcosliraxx/PatyHub/archive/refs/heads/homologacao-3.zip")
        expect(page.locator('input[name="action"][value="device_code"]')).to_have_count(0)
        expect(page.locator("[data-device-card]")).to_have_count(4)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator(".neural-view-content .computer-card").first.evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(14, 44, 55)"
        search, status_filter = page.locator("#device-search"),page.locator("#device-filter")
        search.fill("maquina")
        expect(page.locator("[data-device-card]:visible")).to_have_count(1)
        expect(page.locator("[data-device-card]:visible h2")).to_contain_text("Máquina pausada")
        status_filter.select_option("offline")
        expect(page.locator("[data-empty-device-filter]")).to_be_visible()
        search.fill("")
        expect(page.locator("[data-device-card]:visible")).to_have_count(1)
        expect(page.locator("[data-device-card]:visible h2")).to_contain_text("PC offline")
        status_filter.blur()
        page.clock.fast_forward(8000)
        expect(status_filter).to_have_value("offline")
        expect(page.locator("[data-device-card]:visible")).to_have_count(1)
        status_filter.select_option("all")
        card = page.locator('[data-device-card][data-device-name="PC próprio & A"]')
        card.get_by_role("button",name="Pausar",exact=True).click()
        expect(page.locator('[data-device-card][data-device-name="PC próprio & A"]')).to_have_attribute("data-paused","1")
        paused_card = page.locator('[data-device-card][data-device-name="PC próprio & A"]')
        expect(paused_card).to_have_attribute("data-online","1")
        paused_card.get_by_role("button",name="Retomar",exact=True).click()
        expect(page.locator('[data-device-card][data-device-name="PC próprio & A"]')).to_have_attribute("data-paused","0")
        card = page.locator('[data-device-card][data-device-name="PC próprio & A"]')
        expect(card.get_by_role("link",name="Abrir Central")).to_have_attribute("href","/?view=operation&device=101")
        card.locator("details summary").click()
        card.get_by_label("Apelido").fill("Mesa Nova")
        card.get_by_role("button",name="Salvar nome").click()
        renamed = page.locator('[data-device-card][data-device-name="Mesa Nova"]')
        expect(renamed).to_be_visible()
        renamed.locator("details summary").click()
        before = len(posts)
        renamed.get_by_role("button",name="Remover computador").click()
        assert len(posts) == before
        renamed.get_by_label("Confirmo a remoção desta instalação.").check()
        renamed.get_by_role("button",name="Remover computador").click()
        expect(page.locator("[data-device-card]")).to_have_count(3)
        assert [post["action"][0] for post in posts] == ["device_submit","device_submit","device_pause","device_resume","device_rename","device_revoke"]

        devices_case[0] = "devices"
        page.goto("http://portal.test/?view=devices&device=101")
        expect(page.locator("[data-device-card]")).to_have_count(4)
        page.locator("#device-filter").select_option("online")
        page.locator("#device-filter").blur()
        devices_case[0] = "devices-removed"
        page.clock.fast_forward(8000)
        expect(page.locator("[data-device-card]")).to_have_count(3)
        expect(page.locator(".neural-picker-option.selected")).to_have_count(0)
        expect(page.locator("#device-filter")).to_have_value("online")
        expect(page.locator("[data-device-card]:visible")).to_have_count(2)
        history_enabled[0]=True;stale[0]=False
        page.goto("http://portal.test/?view=operation&device=101&chat="+"c"*32)
        if width<=820 and not page.locator(".neural-sidebar").is_visible():page.locator("[data-sidebar-toggle]").click()
        query_field=page.locator(".neural-history-search input[type=search]")
        query_field.fill("Resposta local")
        page.locator(".neural-history-search button").click()
        page.wait_for_url("**chat_search=Resposta+local")
        if width<=820 and not page.locator(".neural-sidebar").is_visible():page.locator("[data-sidebar-toggle]").click()
        expect(page.locator(".neural-chat-index-list")).to_contain_text("Conversa QA")
        page.locator(".neural-history-search input[type=search]").fill("inexistente")
        page.locator(".neural-history-search button").click()
        page.wait_for_url("**chat_search=inexistente")
        expect(page.locator(".neural-chat-index-list")).to_contain_text("Nenhuma conversa encontrada.")
        print(f"PASS Chromium {width}x{height}: neural console, remote form, central settings, account controls, devices, polling safeguards")
        context.close()
    browser.close()
