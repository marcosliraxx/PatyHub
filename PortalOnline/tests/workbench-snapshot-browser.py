"""Scoped workbench parity; only synthetic metadata and intercepted POSTs."""
import json, os, re, subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import sync_playwright, expect
HERE=Path(__file__).resolve().parent
php=os.getenv("PHP_BIN","php")
def render(view,case="control",mobile=False,task="",tab="arquivos"):
    return subprocess.check_output([php,"-n",str(HERE/"workbench-snapshot-fixture.php"),view,case,"mobile" if mobile else "desktop",task,tab],text=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=os.getenv("CHROMIUM_BIN"),args=["--no-sandbox"])
    for w,h,mobile in [(1440,900,False),(390,844,True),(320,740,True)]:
        ctx=browser.new_context(viewport={"width":w,"height":h})
        page=ctx.new_page()
        page.clock.install()
        state=[render("tasks",mobile=mobile)];posts=[];pause_posts=[]
        def route(r):
            if r.request.method=="POST" and urlparse(r.request.url).path=="/device-settings.php":
                form=json.loads(r.request.post_data or "{}")
                assert parse_qs(urlparse(r.request.url).query)=={"device":["101"]}
                assert r.request.headers["x-csrf-token"]=="qa-token"
                assert r.request.headers["content-type"]=="application/json"
                assert form["action"]=="device_settings" and form["section"]=="queue_pause"
                assert form["expected_revision"]=="d"*64 and re.fullmatch(r"[a-f0-9]{32}",form["request_id"])
                pause_posts.append(form)
                if form["payload"]=={"paused":True}:
                    state[0]=render("fila","settings-pending",mobile)
                    return r.fulfill(status=200,content_type="application/json",body=json.dumps({"ok":True,"request_id":form["request_id"]}))
                assert form["payload"]=={"paused":False}
                return r.fulfill(status=409,content_type="application/json",body=json.dumps({"ok":False,"error":"Configuração mudou no computador. Atualize antes de salvar."}))
            if r.request.method=="POST":
                form=parse_qs(r.request.post_data or "")
                assert form["device"]==["101"] and form["csrf"]==["qa-token"]
                assert form["action"]==["device_work_control"] and form["revision"]==["b"*32]
                posts.append(form)
            r.fulfill(status=200,content_type="text/html",body=state[0])
        url="http://portal.test/mobile/?view=tasks&device=101" if mobile else "http://portal.test/?view=operation&device=101&mode=mission"
        page.route("http://portal.test/**",route)
        def show(view,case="control",task="",tab="arquivos"):
            state[0]=render(view,case,mobile,task,tab)
            page.goto(url)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(w,view,case)
        show("tasks")
        expect(page.get_by_text("6 de 20 registros compartilhados.")).to_be_visible()
        expect(page.locator("[data-wb-row]")).to_have_count(6)
        expect(page.get_by_text("<QA> somente título")).to_be_visible()
        assert page.get_by_role("heading",name="<QA> somente título").count()==1
        filt=page.locator("[data-wb-filter]")
        filt.select_option("active");expect(page.locator("[data-wb-row]:visible")).to_have_count(1)
        filt.select_option("pausada");expect(page.locator("[data-wb-row]:visible")).to_have_text([re.compile("Operação pausada")])
        for status in ("falhou","cancelada","aguardando_acoes","rascunho"):
            filt.select_option(status);expect(page.locator("[data-wb-row]:visible")).to_have_count(1)
        filt.select_option("interrompida");expect(page.locator("[data-wb-filter-empty]")).to_be_visible()
        page.locator("[data-wb-clear]").click()
        expect(page.locator("[data-wb-row]:visible")).to_have_count(6)
        expect(page.locator("[data-wb-clear]")).to_be_hidden()
        show("tasks",task="c")
        expect(page.get_by_text("A tarefa não foi concluída.")).to_be_visible()
        expect(page.get_by_text("A entrega registrada está incompleta.")).to_be_visible()
        expect(page.get_by_text("1 de 5 comprovantes de arquivos compartilhados.")).to_be_visible()
        expect(page.get_by_text("2/3",exact=True)).to_be_visible()
        expect(page.get_by_text("1",exact=True).first).to_be_visible()
        expect(page.get_by_text("entrega-qa.txt",exact=True)).to_be_visible()
        assert page.locator(".wb-evidence a").count()==0
        show("tasks",task="e",tab="acoes")
        expect(page.get_by_text("Há ações aguardando revisão.",exact=False)).to_be_visible()
        expect(page.get_by_text("1 ações pendentes informadas pelo recibo.")).to_be_visible()
        expect(page.get_by_text("A lista e a aprovação das ações",exact=False)).to_be_visible()
        show("tasks",task="9")
        expect(page.get_by_text("Tarefa indisponível",exact=True)).to_be_visible()
        assert page.locator(".wb-control").count()==0
        show("tasks",task="b")
        retomar=page.get_by_role("button",name="Retomar",exact=True)
        retomar.focus()
        page.clock.fast_forward(9000)
        expect(retomar).to_be_focused()
        state[0]=render("tasks","read-only",mobile,"b")
        page.clock.fast_forward(9000)
        expect(page.get_by_role("button",name="Retomar",exact=True)).to_have_count(0)
        expect(page.get_by_text("Consulta sincronizada",exact=False)).to_be_visible()
        show("fila")
        expect(page.locator(".wb-queue-metrics strong")).to_have_text(["5","4","11","30"])
        expect(page.get_by_text("Fila ativa · desktop bloqueado")).to_be_visible()
        expect(page.get_by_text("3 de 50 registros compartilhados.")).to_be_visible()
        expect(page.get_by_text("Em espera",exact=True)).to_be_visible()
        expect(page.get_by_text("Requer atenção. Detalhes",exact=False)).to_be_visible()
        page.locator("[data-wb-filter]").select_option("active")
        expect(page.locator("[data-wb-row]:visible")).to_have_count(1)
        page.locator("[data-wb-clear]").click()
        expect(page.locator("[data-wb-count]")).to_have_text("3")
        for case,msg in [("queue-paused","Fila pausada · novos trabalhos aguardam"),("disabled","Autonomia desativada."),("stale","Última configuração sincronizada.")]:
            show("fila",case)
            expect(page.get_by_text(msg,exact=False).first).to_be_visible()
        # The Settings grant and exact revision are independent of work controls.
        show("fila","no-settings")
        expect(page.locator("[data-settings-queue-pause]")).to_have_count(0)
        for case in ("disabled","stale","offline","device-paused","settings-other-busy","revoked"):
            show("fila",case)
            expect(page.locator("[data-settings-queue-pause]")).to_have_count(0)
        show("fila","read-only")
        expect(page.locator("[data-settings-queue-pause]")).to_have_count(1)
        show("fila")
        pause=page.get_by_role("button",name="Pausar novos trabalhos")
        pause.click()
        expect(page.locator(".wb-queue-pause-response")).to_have_text("Solicitação registrada. Aguarde a confirmação da Central.")
        expect(pause).to_be_disabled()
        expect(page.get_by_text("Fila ativa · desktop bloqueado")).to_be_visible()
        page.clock.fast_forward(9000)
        expect(page.get_by_text("Alteração da pausa aguardando confirmação da Central.")).to_be_visible()
        expect(page.locator("[data-settings-queue-pause]")).to_have_count(0)
        state[0]=render("fila","settings-confirmed",mobile)
        page.clock.fast_forward(9000)
        expect(page.get_by_text("A Central confirmou a alteração da pausa.")).to_be_visible()
        expect(page.get_by_text("Fila pausada · novos trabalhos aguardam")).to_be_visible()
        page.get_by_role("button",name="Liberar fila").click()
        expect(page.locator(".wb-queue-pause-response")).to_contain_text("Configuração mudou no computador")
        expect(page.get_by_text("Fila pausada · novos trabalhos aguardam")).to_be_visible()
        assert len(pause_posts)==2
        show("fila","control","modelos")
        expect(page.get_by_text("2 de 7 registros compartilhados.")).to_be_visible()
        expect(page.get_by_text("1/3 etapas concluídas")).to_be_visible()
        expect(page.get_by_role("progressbar")).to_have_attribute("value","1")
        expect(page.get_by_text("Início indisponível pelas autorizações atuais da fila.")).to_be_visible()
        launch=page.get_by_role("button",name="Iniciar",exact=True)
        page.once("dialog",lambda d:d.dismiss());launch.click()
        assert not posts
        page.once("dialog",lambda d:d.accept());launch.click()
        assert posts[-1]["source"]==["template"] and posts[-1]["target"]==["4"*32] and posts[-1]["template_revision"]==["c"*32]
        expect(page.get_by_role("button",name="Parar fluxo",exact=True)).to_be_visible()
        for case in ("stale","read-only","offline","device-paused","revoked"):
            show("fila",case,"modelos")
            expect(page.locator(".wb-control")).to_have_count(0)
            if case=="revoked":
                expect(page.get_by_text("Modelo QA",exact=True)).to_have_count(0)
        print("PASS",w,h,"scope, filters, errors, receipts, queue policy, progress, confirmed model launch, revocation/offline")
        ctx.close()
    browser.close()
