"""Live workbench: never freeze fresh data or silently change draft scope."""
import os, subprocess
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
HERE=Path(__file__).resolve().parent
pages={c:subprocess.check_output([os.getenv("PHP_BIN","php"),"-n",str(HERE/"device-selection-fixture.php"),c,"page"],text=True) for c in ["mission","work-task-changed","work-task-revoked","work-task-regrant"]}
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=os.environ.get("CHROMIUM_BIN"),args=["--no-sandbox"])
    for w,h in [(1250,775),(390,844)]:
        page=browser.new_page(viewport={"width":w,"height":h})
        page.clock.install()
        state=["mission"];posts=[]
        def route(r):
            if r.request.method=="POST":posts.append(r.request.post_data)
            r.fulfill(status=200,content_type="text/html",body=pages[state[0]])
        page.route("http://portal.test/**",route)
        page.goto("http://portal.test/?view=operation&device=101&mode=mission")
        search=page.locator("[data-wb-search]")
        search.fill("Relatório")
        search.evaluate("(el)=>el.dataset.identity='unchanged'")
        state[0]="work-task-changed";page.clock.fast_forward(9000)
        expect(page.locator("[data-wb-row]:visible .wb-badge")).to_have_text("Concluída")
        expect(search).to_have_attribute("data-identity","unchanged")
        expect(search).to_be_focused()
        search.fill("Não existe")
        expect(page.locator("[data-wb-filter-empty]")).to_be_visible()
        search.fill("")
        page.get_by_role("button",name="Nova tarefa").click()
        form=page.locator(".wb-compose form")
        form.locator("input[name=title]").fill("Rascunho QA")
        objective=form.locator("textarea")
        objective.fill("Não executar até eu criar");objective.evaluate("(el)=>el.dataset.identity='editing'")
        state[0]="mission";page.clock.fast_forward(9000)
        expect(page.locator("[data-wb-row]").filter(has_text="Relatório QA").locator(".wb-badge")).to_have_text("Executando")
        expect(objective).to_have_attribute("data-identity","editing")
        expect(objective).to_be_focused()
        expect(objective).to_have_value("Não executar até eu criar")
        # Scope lost, direct relay is a different action; old draft must not
        # repopulate the new form or accidentally change to immediate execution.
        state[0]="work-task-revoked";page.clock.fast_forward(9000)
        expect(page.locator(".wb-retained textarea")).to_have_value("Não executar até eu criar")
        expect(page.locator(".wb-compose [name=action]")).to_have_value("device_submit")
        expect(page.locator(".wb-compose textarea")).to_have_value("")
        expect(page.locator("[data-wb-row]")).to_have_count(0)
        # New grant revision is not the old draft's binding, even same action.
        state[0]="work-task-regrant";page.clock.fast_forward(9000)
        expect(page.locator(".wb-compose [name=action]")).to_have_value("device_work_mission_new")
        expect(page.locator(".wb-compose textarea")).to_have_value("")
        expect(page.locator(".wb-retained textarea")).to_have_value("Não executar até eu criar")
        assert not posts
        page.close()
        print("PASS focused search, draft identity, live state, grant/action loss and regrant",w,h)
    browser.close()
