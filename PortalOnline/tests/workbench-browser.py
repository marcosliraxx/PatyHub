"""Shared workbench parity: real Chromium, synthetic scoped device metadata."""
import os, re, subprocess
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
HERE=Path(__file__).resolve().parent
php=os.environ.get("PHP_BIN","php")
pages={c:subprocess.check_output([php,"-n",str(HERE/"device-selection-fixture.php"),c,"page"],text=True) for c in ["overview-panel","mission","settings-fila","work-detail","work-modelos","work-offline","work-revoked"]}
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=os.environ.get("CHROMIUM_BIN"),args=["--no-sandbox"])
    for w,h in [(1250,775),(1907,906),(390,844),(320,740)]:
        ctx=browser.new_context(viewport={"width":w,"height":h})
        page=ctx.new_page();posts=[];override=[None]
        def route(r):
            query=parse_qs(urlparse(r.request.url).query)
            if r.request.method=="POST":
                payload=parse_qs(r.request.post_data or "")
                posts.append(payload)
                assert payload['device']==['101'] and payload['csrf']==['qa-token']
                assert re.fullmatch(r"[a-f0-9]{32}",payload["revision"][0])
                assert re.fullmatch(r"[a-f0-9]{32}",payload["request_id"][0])
            if query.get("task"):case="work-detail"
            elif query.get("mode")==["mission"]:case="mission"
            elif query.get("panel")==["fila"]:case="work-modelos" if query.get("tab")==["modelos"] else "settings-fila"
            else:case=override[0] or "overview-panel"
            r.fulfill(status=200,content_type="text/html",body=pages[case])
        page.route("http://portal.test/**",route)
        root="http://portal.test/?view=operation&device=101"
        def screenshot(label):
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(w,label)
            path=os.environ.get("QA_SCREENSHOT_DIR")
            if path:page.screenshot(path=str(Path(path)/f"portal-{label}-{w}.png"),animations="disabled")
        page.goto(root+"&panel=overview")
        expect(page.locator(".wb-stat-value")).to_have_text(["2","1","0","6"])
        expect(page.locator(".wb-grid-2 .wb-listrow")).to_have_count(8)
        screenshot("painel")
        page.goto(root+"&mode=mission")
        expect(page.locator("[data-wb-row]")).to_have_count(2)
        screenshot("tarefas")
        page.locator("[data-wb-search]").fill("financeiro")
        expect(page.locator("[data-wb-row]:visible")).to_have_count(1)
        page.locator("[data-wb-search]").fill("")
        page.locator("[data-wb-filter]").select_option("active")
        expect(page.locator("[data-wb-row]:visible")).to_have_count(1)
        page.locator("[data-wb-filter]").select_option("")
        page.locator("[data-wb-row]").filter(has_text="Relatório QA").get_by_role("link",name="Abrir").click()
        expect(page.locator(".wb-tabs a")).to_have_text(["Equipe1","Ações","Atividade","Arquivos1","Contexto"])
        expect(page.get_by_text("relatorio.txt",exact=True)).to_be_visible()
        expect(page.get_by_role("button",name="Pausar",exact=True)).to_be_visible()
        screenshot("detalhe")
        page.goto(root+"&mode=mission")
        page.get_by_role("button",name="Nova tarefa").click()
        page.locator(".wb-compose input[name=title]").fill("Controle de estoque")
        page.locator(".wb-compose textarea").fill("Criar relatório isolado")
        page.get_by_role("button",name="Criar tarefa").click()
        assert posts[-1]["action"]==["device_work_mission_new"] and posts[-1]["title"]==["Controle de estoque"]
        page.goto(root+"&panel=fila")
        expect(page.locator(".wb-tabs a")).to_have_text(["Fila","Modelos"])
        expect(page.locator(".wb-queue-metrics strong")).to_have_text(["2","1","1","1"])
        expect(page.locator("[data-wb-row]")).to_have_count(3)
        screenshot("fila")
        page.locator(".wb-compose textarea").fill("Relatório agendado")
        page.locator("[data-wb-when]").fill("2027-01-31T11:30")
        page.get_by_role("button",name="Adicionar tarefa").click()
        assert posts[-1]["action"]==["device_work_enqueue"] and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",posts[-1]["not_before"][0])
        page.get_by_role("link",name="Modelos").click()
        expect(page.get_by_text("Relatório semanal")).to_be_visible()
        screenshot("modelos")
        page.once("dialog",lambda dialog: dialog.accept())
        page.get_by_role("button",name="Iniciar",exact=True).click()
        assert posts[-1]["source"]==["template"] and posts[-1]["operation"]==["launch"] and posts[-1]["template_revision"]==["7"*32]
        override[0]="work-offline";page.goto(root+"&panel=overview")
        expect(page.locator(".wb-page")).to_contain_text("Últimos dados sincronizados")
        expect(page.locator(".wb-stat-value")).to_have_text(["2","1","0","6"])
        override[0]="work-revoked";page.goto(root+"&panel=overview")
        expect(page.locator(".wb-stat-value")).to_have_text(["—"]*4)
        expect(page.locator(".wb-grid-2 .wb-listrow")).to_have_count(0)
        print("PASS",w,h,"dashboard/task/detail/draft/queue/schedule/models/offline/revoked")
        ctx.close()
    browser.close()
