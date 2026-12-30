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
         for case in ("owned", "mission", "offline", "foreign", "missing", "overview")}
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
            case = ("foreign" if stale[0] else "offline" if dev == "102"
                    else "missing" if not dev else "overview" if view == "account"
                    else "mission" if mode == "mission" else "owned")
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

        # Revoked/unavailable destination disables sending without erasing draft.
        stale[0] = True
        page.clock.fast_forward(8000)
        expect(page.locator("[data-live-status]")).to_contain_text("não está mais disponível")
        expect(page.locator('[data-live-panel="composer"] button[type="submit"]')).to_be_disabled()
        expect(page.locator('textarea[name="objective"]')).to_have_value("Rascunho não pode sumir")
        expect(page.locator(".connection-dot")).to_have_attribute("aria-label", "Nenhum computador selecionado")
        print(f"PASS Chromium {width}x{height}")
        context.close()
    browser.close()
