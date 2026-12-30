"""Optional Chromium integration fixture: actual PHP views, CSS and JS.
Run with Python Playwright and Chromium installed, PHP_BIN optionally set.
The browser routes only fictitious data and never opens production.
"""
import os
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
php = os.environ.get("PHP_BIN", "php")
pages = {case: subprocess.check_output([php, "-n", str(HERE / "device-selection-fixture.php"), case, "page"], text=True)
         for case in ("owned", "mission", "offline", "foreign", "missing", "overview",
                      "paused-operation", "devices", "devices-paused", "devices-renamed", "devices-removed")}
assert all("<!doctype html>" in html for html in pages.values())
with sync_playwright() as pw:
    kwargs = {"headless": True, "args": ["--no-sandbox"]}
    if os.environ.get("CHROMIUM_BIN"):
        kwargs["executable_path"] = os.environ["CHROMIUM_BIN"]
    browser = pw.chromium.launch(**kwargs)
    for width, height in [(1440, 900), (390, 844)]:
        context = browser.new_context(viewport={"width": width, "height": height})
        page = context.new_page()
        page.set_default_timeout(5000)
        page.clock.install()
        queries = []
        stale = [False]
        paused = [False]
        devices_case = ["devices"]
        posts = []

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
            if req.request.method == "POST":
                form = parse_qs(req.request.post_data or "")
                posts.append(form)
                assert form["csrf"] == ["qa-token"] and form["device"] == ["101"]
                action = form["action"][0]
                if action == "device_pause":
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
            case = (devices_case[0] if view in ("devices", "downloads") else
                    "foreign" if stale[0] else "offline" if dev == "102"
                    else "missing" if not dev else "overview" if view == "account"
                    else "paused-operation" if paused[0] else "mission" if mode == "mission" else "owned")
            req.fulfill(status=200, content_type="text/html; charset=utf-8", body=pages[case])

        page.route("http://portal.test/**", route)
        page.goto("http://portal.test/?view=operation&device=101")
        expect(page.locator("#active-computer")).to_have_value("101")
        expect(page.locator('input[name="action"][value="device_submit"]')).to_have_count(1)
        expect(page.locator('.connection-dot')).to_have_attribute("aria-label", "Computador online")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "horizontal overflow"
        if width < 800:
            expect(page.locator("#portal-sidebar")).not_to_be_visible()
            page.locator(".mobile-toggle").click()
        else:
            assert page.locator(".client-topbar").bounding_box()["x"] >= page.locator("#portal-sidebar").bounding_box()["width"]
        groups = page.locator(".sidebar-group")
        expect(groups.nth(0)).to_have_attribute("open", "")
        groups.nth(1).locator("summary").click()
        expect(groups.nth(1)).to_have_attribute("open", "")
        expect(groups.nth(0)).not_to_have_attribute("open", "")
        groups.nth(0).locator("summary").click()
        expect(groups.nth(0)).to_have_attribute("open", "")
        expect(groups.nth(1)).not_to_have_attribute("open", "")
        if width >= 800:
            page.locator(".desktop-toggle").click()
            expect(page.locator(".sidebar-group[open]")).to_have_count(1)
            page.locator(".desktop-toggle").click()
        else:
            page.locator(".mobile-toggle").click()

        page.locator(".account-dropdown summary").click()
        for label in ["Planos", "Downloads", "Perfil", "Atendimento"]:
            expect(page.locator(".account-menu").get_by_role("link", name=label)).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator(".account-dropdown")).not_to_have_attribute("open", "")

        # Real GET navigation keeps one owned PC selected and preserves mode.
        page.locator("#active-computer").select_option("102")
        page.wait_for_url("**device=102")
        expect(page.locator(".connection-dot")).to_have_attribute("aria-label", "Computador offline")
        expect(page.locator('input[name="action"][value="device_submit"]')).to_have_count(0)
        page.locator("#active-computer").select_option("101")
        page.wait_for_url("**device=101")
        expect(page.locator("#active-computer")).to_have_value("101")
        page.locator(".client-topbar a[aria-label='Nova missão']").click()
        page.wait_for_url("**mode=mission#nova-tarefa")
        expect(page.locator('input[name="kind"][value="mission"]')).to_have_count(1)
        expect(page.locator('input[name="device"][value="101"]').first).to_have_count(1)
        page.locator('textarea[name="objective"]').fill("Rascunho não pode sumir")
        page.locator('textarea[name="objective"]').blur()
        page.clock.fast_forward(8000)
        expect(page.locator("[data-live-status]")).to_contain_text("Atualizado às")
        expect(page.locator('textarea[name="objective"]')).to_have_value("Rascunho não pode sumir")
        assert queries[-1]["device"] == ["101"] and queries[-1]["mode"] == ["mission"], "refresh changed destination"

        # An external pause must block a typed draft; resuming permits it only
        # once the next response confirms the same destination and mode.
        paused[0] = True
        page.clock.fast_forward(8000)
        expect(page.locator("[data-live-status]")).to_contain_text("Acesso indisponível")
        expect(page.locator('[data-live-panel="composer"] button[type="submit"]')).to_be_disabled()
        expect(page.locator('textarea[name="objective"]')).to_have_value("Rascunho não pode sumir")
        paused[0] = False
        page.clock.fast_forward(8000)
        expect(page.locator('[data-live-panel="composer"] button[type="submit"]')).to_be_enabled()

        # Revoked/unavailable destination disables sending without erasing draft.
        stale[0] = True
        page.clock.fast_forward(8000)
        expect(page.locator("[data-live-status]")).to_contain_text("não está mais disponível")
        expect(page.locator('[data-live-panel="composer"] button[type="submit"]')).to_be_disabled()
        expect(page.locator('textarea[name="objective"]')).to_have_value("Rascunho não pode sumir")
        expect(page.locator(".connection-dot")).to_have_attribute("aria-label", "Nenhum computador selecionado")
        # Downloads opens the same Computers page, not a separate download screen.
        stale[0] = False
        page.locator(".account-dropdown summary").click()
        card_link = page.locator(".account-menu").get_by_role("link", name="Downloads")
        expect(card_link).to_have_attribute("href", "/?view=devices&device=101")
        card_link.click()
        page.wait_for_url("**view=devices&device=101")
        expect(page.locator(".computer-toolbar")).to_have_count(1)
        expect(page.locator(".computer-download")).to_have_attribute(
            "href", "https://github.com/marcosliraxx/PatyHub/archive/refs/heads/homologacao-3.zip")
        expect(page.locator('input[name="action"][value="device_code"]')).to_have_count(0)
        expect(page.locator("[data-device-card]")).to_have_count(4)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "computer cards overflow"
        search = page.locator("#device-search")
        status_filter = page.locator("#device-filter")
        search.fill("maquina")
        expect(page.locator("[data-device-card]:visible")).to_have_count(1)
        expect(page.locator("[data-device-card]:visible h2")).to_contain_text("Máquina pausada")
        status_filter.select_option("offline")
        expect(page.locator("[data-empty-device-filter]")).to_be_visible()
        search.fill("")
        expect(page.locator("[data-device-card]:visible")).to_have_count(1)
        expect(page.locator("[data-device-card]:visible h2")).to_contain_text("PC offline")
        # Live refresh replaces cards but keeps the active search/filter.
        status_filter.blur()
        page.clock.fast_forward(8000)
        expect(status_filter).to_have_value("offline")
        expect(page.locator("[data-device-card]:visible")).to_have_count(1)
        status_filter.select_option("all")
        card = page.locator('[data-device-card][data-device-name="PC próprio & A"]')
        card.get_by_role("button", name="Pausar", exact=True).click()
        expect(page.locator('[data-device-card][data-device-name="PC próprio & A"]')).to_have_attribute("data-paused","1")
        paused_card = page.locator('[data-device-card][data-device-name="PC próprio & A"]')
        expect(paused_card).to_have_attribute("data-online","1")
        paused_card.get_by_role("button", name="Retomar", exact=True).click()
        expect(page.locator('[data-device-card][data-device-name="PC próprio & A"]')).to_have_attribute("data-paused","0")
        card = page.locator('[data-device-card][data-device-name="PC próprio & A"]')
        expect(card.get_by_role("link", name="Abrir Central")).to_have_attribute("href", "/?view=operation&device=101")
        card.locator("details summary").click()
        card.get_by_label("Apelido").fill("Mesa Nova")
        card.get_by_role("button", name="Salvar nome").click()
        renamed = page.locator('[data-device-card][data-device-name="Mesa Nova"]')
        expect(renamed).to_be_visible()
        renamed.locator("details summary").click()
        # Browser validation requires explicit confirmation; no POST yet.
        before = len(posts)
        renamed.get_by_role("button", name="Remover computador").click()
        assert len(posts) == before
        renamed.get_by_label("Confirmo a remoção desta instalação.").check()
        renamed.get_by_role("button", name="Remover computador").click()
        expect(page.locator("[data-device-card]")).to_have_count(3)
        assert [post["action"][0] for post in posts] == ["device_pause","device_resume","device_rename","device_revoke"]
        # Revoking the selected computer in another tab must refresh the cards
        # without defaulting to another target or breaking the filter.
        devices_case[0] = "devices"
        page.goto("http://portal.test/?view=devices&device=101")
        expect(page.locator("[data-device-card]")).to_have_count(4)
        page.locator("#device-filter").select_option("online")
        page.locator("#device-filter").blur()
        devices_case[0] = "devices-removed"
        page.clock.fast_forward(8000)
        expect(page.locator("[data-device-card]")).to_have_count(3)
        expect(page.locator("#active-computer")).to_have_value("")
        expect(page.locator("#device-filter")).to_have_value("online")
        expect(page.locator("[data-device-card]:visible")).to_have_count(2)
        print(f"PASS Chromium {width}x{height}: Central, computadores, filtros, pausa/reinício e confirmação")
        context.close()
    browser.close()
