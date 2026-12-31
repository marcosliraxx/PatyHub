"""Actual PHP-rendered portal and browser: never contact a real endpoint."""
import os, subprocess
from pathlib import Path
from urllib.parse import parse_qs
from playwright.sync_api import expect, sync_playwright
HERE=Path(__file__).resolve().parent
php=os.getenv("PHP_BIN","php")
pages={c:subprocess.check_output([php,"-n",str(HERE/"device-selection-fixture.php"),c,"page"],text=True)
       for c in ("power-ready","power-busy","power-off","power-receipt","power-pending","power-paused","power-stale","power-offline","power-old","power-accepted","power-other-job")}
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=os.getenv("CHROMIUM_BIN"),args=["--no-sandbox"])
    for w,h in ((1440,900),(390,844),(320,740)):
        page=browser.new_page(viewport={"width":w,"height":h})
        posts=[];state=["power-ready"]
        def route(r):
            if r.request.method=="POST":
                posts.append(parse_qs(r.request.post_data or ""))
                state[0]="power-receipt"
            return r.fulfill(status=200,content_type="text/html",body=pages[state[0]])
        page.route("http://portal.test/**",route)
        url="http://portal.test/?view=operation&device=101&panel=overview"
        page.goto(url)
        panel=page.locator("[data-computer-power]")
        expect(panel).to_have_count(1)
        expect(panel.locator("details[data-power-operation]")).to_have_count(3)
        panel.locator("[data-power-operation=shutdown] summary").click()
        form=panel.locator("[data-power-operation=shutdown] form")
        form.get_by_role("button",name="Confirmar desligar").click()
        assert not posts, "unchecked explicit confirmation cannot dispatch"
        form.locator("[name=confirm_power]").check()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),w
        form.get_by_role("button",name="Confirmar desligar").click()
        assert len(posts)==1
        assert posts[0]["operation"]==posts[0]["confirm_power"]==["shutdown"]
        assert posts[0]["device"]==["101"] and posts[0]["generation"]==["b"*32] and posts[0]["revision"]==["c"*32] and posts[0]["csrf"]==["qa-token"]
        expect(page.locator("[data-computer-power]")).to_contain_text("efeito não verificado")
        for c,label in [("power-busy","tarefas ou atualizações pendentes"),("power-off","Autorize Energia e sessão"),("power-pending","solicitação de energia em andamento"),("power-paused","Acesso remoto pausado"),("power-stale","Autorize Energia e sessão"),("power-offline","Computador sem comunicação"),("power-old","Autorize Energia e sessão"),("power-accepted","solicitação de energia em andamento"),("power-other-job","tarefas ou atualizações pendentes")]:
            state[0]=c;page.goto(url)
            expect(page.locator("[data-computer-power]")).to_contain_text(label)
            expect(page.locator("[data-computer-power] form")).to_have_count(0)
            expect(page.locator("[data-computer-power] button[data-power-disabled][disabled]")).to_have_count(3)
        page.close()
        print(f"PASS {w}x{h}: exact-target confirmation, receipt, busy, revoke, width")
    browser.close()
