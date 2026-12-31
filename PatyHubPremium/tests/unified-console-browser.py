"""Exercise the actual local entry point in Chromium with an isolated mock API.

No user credentials, local computer operations, microphone or live provider.
Run explicitly with CHROMIUM_BIN and optional QA_SCREENSHOT_DIR.
"""
import os
import re
import json
import base64
import io
from PIL import Image
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"web"
VERSION=re.search(r'__version__\s*=\s*"([^"]+)"',(ROOT/"patyhub/__init__.py").read_text()).group(1)
CSP=re.search(r'self.send_header\("Content-Security-Policy","([^"]+)"\)',(ROOT/"patyhub/server.py").read_text()).group(1)
avatar_writes=[]
portal_flags={"sync_history":True,"remote_update_saved":True,"remote_settings_saved":True,"remote_task_control_saved":False,"remote_task_control":False,"remote_work_saved":False,"remote_work":False,"remote_work_control_saved":False,"remote_work_control":False}
portal_control_ack=False
portal_control_refused=False
portal_work_ack=False
portal_work_control_ack=False
portal_writes=[]
A="a"*32;B="b"*32
chats=[{"id":A,"title":"Revisão de projetos","updated_at":"2026-12-30T21:59:00+00:00"},{"id":B,"title":"Outro projeto","updated_at":"2026-12-30T21:58:00+00:00"}]
messages=[{"id":"message-a","role":"user","text":"Vamos organizar esta área?","time":"2026-12-30T21:59:00+00:00"},
          {"id":"message-b","role":"assistant","text":"Claro. Posso separar as tarefas por projeto.","time":"2026-12-30T22:00:00+00:00","provider":"Ollama","model":"qwen3.5:2b"}]
calls=[]
queue_fixture={"id":"qa-queue-job","objective":"Trabalho de teste","kind":"mission","status":"queued","hold":False,"events":[],"evidence":[],"result":""}
mission_fixture={"id":"qa-task","title":"Tarefa de teste","status":"rascunho","objective":"Teste de layout","runs":[],"actions":[],"events":[],"changed":[],"context":[],"permissions":{}}
account_fixture={"id":42,"name":"Cliente QA","email":"qa@example.invalid","plan":"Profissional"}
def route(req):
    global portal_control_ack, portal_control_refused, portal_work_ack, portal_work_control_ack
    path=urlparse(req.request.url).path
    if path.startswith("/api/"):
        calls.append((req.request.method,path))
        value={"ok":True}
        if path=="/api/state":value.update(providers=[{"id":1,"name":"Ollama local","model":"llama3.2:1b","url":"http://localhost:11434/v1","adapter":"openai","connection_status":"tested"},{"id":2,"name":"Ollama (local)","model":"qwen3.5:2b","url":"http://localhost:11434/v1","adapter":"openai","connection_status":"tested"}],catalogue=[],agents=[{"id":i,"name":"Especialista "+str(i+1),"role":"Função de teste","enabled":True} for i in range(6)],missions=[mission_fixture],chats=chats,settings={"max_agents":6},platform={"windows":True,"credential_storage":"DPAPI"},assistant_profile={},local_bootstrap={"state":"ready","model":"qwen3.5:2b"})
        elif path.startswith("/api/chat/") and path.split("/")[-1] in (A,B):value.update(id=path.split("/")[-1],status="idle",messages=messages,operators=[])
        elif path=="/api/hosted-mobile/settings":
            body=json.loads(req.request.post_data or "{}")
            if body.get("action") in ("remote_chat","remote_update","remote_settings","remote_task_control"):
                assert body.get("confirmed") is True and type(body.get("enabled")) is bool
                portal_writes.append(body.copy())
                if body["action"]=="remote_task_control" and portal_control_refused:
                    req.fulfill(status=403,content_type="application/json",body=json.dumps({"error":"Autorização não confirmada pelo computador."}))
                    return
                portal_flags[{"remote_chat":"sync_history","remote_update":"remote_update_saved","remote_settings":"remote_settings_saved","remote_task_control":"remote_task_control_saved"}[body["action"]]]=body["enabled"]
                if body["action"]=="remote_task_control":
                    portal_flags["remote_task_control"]=body["enabled"]
            if body.get("action")=="remote_work":
                assert set(body)=={"action","enabled","allow_control","confirmed"} and body["confirmed"] is True
                assert type(body["enabled"]) is bool and type(body["allow_control"]) is bool
                assert body["enabled"] or not body["allow_control"]
                portal_writes.append(body.copy())
                portal_flags.update(remote_work_saved=body["enabled"],remote_work=body["enabled"],
                                    remote_work_control_saved=body["enabled"] and body["allow_control"],
                                    remote_work_control=body["enabled"] and body["allow_control"])
            if body.get("action")=="account_profile_save":
                assert set(body)=={"action","name"}
                account_fixture["name"]=body["name"]
            if body.get("action")=="account_avatar_upload":
                assert set(body)=={"action","avatar"}
                raw=base64.b64decode(body["avatar"].split(",",1)[1],validate=True)
                assert raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9") and len(raw)<=131072
                account_fixture["avatar"]=body["avatar"];avatar_writes.append(body["avatar"])
            if body.get("action")=="account_avatar_remove":
                assert set(body)=={"action"}
                account_fixture.pop("avatar",None)
            value.update(mode="account",enabled=True,connected=True,licensed=True,account_verified=True,device_name="Computador QA",account=account_fixture,**portal_flags,portal_permissions={"confirmed":True,"chat":True,"history":True,"update":True,"settings":True,"control":portal_control_ack,"work":portal_work_ack,"work_control":portal_work_control_ack},remote_update_supported=True,plan_details={"name":"Profissional","description":"Plano de teste","price_cents":10000,"active":True})
        elif path=="/api/missions/qa-task":value.update(mission_fixture)
        elif path=="/api/mission/prepare":value.update(providers=[{"id":1,"name":"Ollama local","model":"llama3.2:1b","url":"http://localhost:11434/v1","adapter":"openai","connection_status":"tested","consent_token":"qa-token"}],standing_approval=False)
        elif path=="/api/autonomy":value.update(policy={"enabled":True},jobs=[queue_fixture],counts={},scheduled=0)
        elif path=="/api/autonomy/control":
            body=json.loads(req.request.post_data or "{}")
            assert body=={"id":queue_fixture["id"],"action":"cancel"}
            queue_fixture["status"]="cancelled"
            value.update(queue_fixture)
        elif path=="/api/autonomy/workflows":value.update(templates=[],runs=[])
        elif path=="/api/autonomy/configuration":value.update(policy={"enabled":True},providers=[],workstation={},computer={})
        elif path=="/api/chat/search":value.update(ids=[A] if json.loads(req.request.post_data)["query"]=="Posso separar" else [])
        elif path=="/api/chat/profile":value.update(unified_instructions="Preferência de exemplo")
        elif path=="/api/assistant/telemetry":value.update(cpu_percent=12,ram_bytes=17179869184,ram_available_bytes=8589934592)
        req.fulfill(status=200,content_type="application/json",body=json.dumps(value));return
    file=WEB/"brand-default.png" if path=="/brand/logo.png" else WEB/path.lstrip("/") if path!="/" else WEB/"index.html"
    if file.is_file():
        if file.suffix==".html":req.fulfill(status=200,content_type="text/html",headers={"Content-Security-Policy":CSP},body=file.read_text().replace("__PATY_TOKEN__","qa-token").replace("__PATY_VERSION__",VERSION))
        else:req.fulfill(path=str(file))
    else:req.fulfill(status=404,body="")
with sync_playwright() as pw:
    opts={"headless":True,"args":["--no-sandbox"]}
    if os.getenv("CHROMIUM_BIN"):opts["executable_path"]=os.environ["CHROMIUM_BIN"]
    browser=pw.chromium.launch(**opts)
    for w,h in ((1440,900),(390,844)):
        account_fixture["name"]="Cliente QA";account_fixture.pop("avatar",None)
        mission_fixture.update(status="rascunho",events=[],runs=[],actions=[],changed=[],context=[],workspace="",delivery_incomplete=False)
        queue_fixture.update(status="queued",hold=False,events=[],evidence=[],result="")
        portal_flags.update(sync_history=True,remote_update_saved=True,remote_settings_saved=True,remote_task_control_saved=False,remote_task_control=False,remote_work_saved=False,remote_work=False,remote_work_control_saved=False,remote_work_control=False)
        portal_control_ack=False;portal_control_refused=False;portal_work_ack=False;portal_work_control_ack=False
        page=browser.new_page(viewport={"width":w,"height":h})
        errors=[]
        if w>850:page.add_init_script("window.__patyNativeWindow=true;window.__nativeRoutes=[];window.open=(url)=>{window.__nativeRoutes.push(url);return null}")
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.route("http://central.test/**",route)
        page.goto("http://central.test/")
        expect(page.locator("#shell")).to_have_attribute("data-companion-mode","focus")
        expect(page.locator("#chatInput")).to_be_visible(timeout=15000)
        expect(page.locator("#installedVersion")).to_have_text("v"+VERSION)
        assert page.locator('meta[name=paty-version]').get_attribute("content")==VERSION
        footer=page.locator("#shell>.footer").bounding_box()
        assert footer["x"]==0 and footer["width"]==w and footer["y"]+footer["height"]==h
        assert page.locator("#content").bounding_box()["y"]+page.locator("#content").bounding_box()["height"]<=footer["y"]
        if w>850:
            expect(page.locator("#menuToggle")).to_have_attribute("aria-expanded","true")
            page.locator("#menuToggle").click()
            expect(page.locator("#menuToggle")).to_have_attribute("aria-expanded","false")
            page.locator("#menuToggle").click()
        expect(page.locator("#chatLog")).to_contain_text("Posso separar")
        expect(page.locator("#chatInput")).to_have_attribute("placeholder","Fale comigo")
        expect(page.locator(".neural-activity")).to_have_count(0)
        assert page.locator(".neural-center").bounding_box()["y"]<page.locator("#chatLog").bounding_box()["y"]<page.locator("#chatInput").bounding_box()["y"]
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth && document.documentElement.scrollHeight<=innerHeight")
        for action in ("companion-local-conversation","companion-vision","companion-pilot","chat-send"):expect(page.locator(f'.chat-compose-actions [data-action="{action}"]')).to_be_visible()
        expect(page.locator(".neural-center h2")).to_have_count(0)
        expect(page.locator("#assistantSettings")).to_be_visible()
        if w>850:
            expect(page.locator("#nativeWindowMenu")).to_be_visible()
            bar=page.locator("#nativeWindowMenu").bounding_box()
            assert bar["y"]==0 and bar["x"]==0 and bar["width"]==w
            expect(page.locator("#brandName")).to_have_text("PatyHub")
            expect(page.locator("#sidebarDeviceName")).to_have_text("Computador QA")
            side=page.locator("#sidebar").bounding_box()
            assert side["y"]>=bar["height"] and side["y"]+side["height"]<=footer["y"]
            assert page.locator("#nativeWindowMenu").evaluate("(e)=>getComputedStyle(e).borderBottomWidth")=="1px"
            page.evaluate('window.PatyCompanion.nativeWindowState("maximized")')
            expect(page.locator('[data-window="maximize"]')).to_have_attribute("aria-label","Restaurar tamanho da janela")
            page.evaluate('window.PatyCompanion.nativeWindowState("normal")')
            expect(page.locator('[data-window="maximize"]')).to_have_attribute("aria-label","Maximizar janela")
            for action in ("minimize","maximize","close"):
                page.locator(f'[data-window="{action}"]').click()
            assert page.evaluate("window.__nativeRoutes")[-3:]==["/?paty_companion=minimize","/?paty_companion=maximize","/?paty_companion=close"]
        page.locator("#refreshButton").click()
        expect(page.locator("#modal.update-screen")).to_be_visible()
        expect(page.locator("#githubUpdateStatus")).to_have_text("Sistema atualizado")
        expect(page.locator("#githubUpdateDismiss")).not_to_be_visible()
        expect(page.locator("#shell .neural-orb-wrap")).not_to_be_visible()
        expect(page.locator("#modal .presence-particles")).to_have_count(1)
        expect(page.locator("#modal")).not_to_be_visible(timeout=5000)
        gear=page.locator("#assistantSettings")
        expect(gear).to_have_attribute("aria-expanded","false")
        gear.click()
        menu=page.get_by_role("menu",name="Áreas da Central")
        expect(menu).to_be_visible()
        expect(menu.get_by_role("menuitem")).to_have_count(4)
        assert [i.inner_text().strip() for i in menu.get_by_role("menuitem").all()]==["Configurações","Trabalho","Conhecimento","Controle"]
        expect(menu.get_by_role("menuitem",name="Configurações")).to_be_focused()
        page.keyboard.press("ArrowDown");expect(menu.get_by_role("menuitem",name="Trabalho")).to_be_focused()
        page.keyboard.press("End");expect(menu.get_by_role("menuitem",name="Controle")).to_be_focused()
        page.keyboard.press("Escape");expect(menu).not_to_be_visible();expect(gear).to_be_focused()
        expect(page.locator("#chatInput")).to_be_visible()
        gear.click();page.keyboard.press("Tab");expect(menu).not_to_be_visible()
        gear.click();page.locator("#chatInput").click();expect(menu).not_to_be_visible()
        gear.focus();page.keyboard.press("ArrowDown");expect(menu).to_be_visible()
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"menu-{w}.png"),animations="disabled")
        page.keyboard.press("Enter")
        expect(menu).not_to_be_visible()
        expect(page.locator("#content .settings-tabs")).to_be_visible()
        expect(page.locator("#assistantDrawer")).not_to_be_visible()
        assert page.locator("#centralConfigMount [data-action=nav]").count()==0
        for label in ("Instruções","Provedores","Recursos","Memória","Permissões","Segurança","Desinstalar"):
            expect(page.locator(".settings-tabs").get_by_role("button",name=label,exact=True)).to_be_visible()
        expect(page.locator("#breadcrumb")).to_have_text("Configurações")
        assert page.locator(".settings-tabs").evaluate("(el)=>getComputedStyle(el).flexWrap")=="nowrap"
        assert page.locator(".settings-tabs button .icon").count()==10
        page.get_by_role("button",name="Instruções",exact=True).click()
        expect(page.locator("#instructionsInput")).to_be_visible()
        page.locator("#instructionsInput").fill("Preferência de exemplo")
        expect(page.locator("#instructionsInput")).to_have_value("Preferência de exemplo")
        assert not page.locator("#modal").is_visible()
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"settings-{w}.png"),animations="disabled")
        for label,selector in (("Provedores",".provider-compact"),("Memória","#centralConfigMount"),("Recursos","#centralConfigMount"),("Permissões","#centralConfigMount .panel"),("Segurança","#patyConfigPage"),("Desinstalar","#patyConfigPage")):
            page.locator(".settings-tabs").get_by_role("button",name=label,exact=True).click()
            expect(page.locator(".settings-tabs [aria-current=page]")).to_have_text(label)
            expect(page.locator(selector).first).to_be_visible()
            if label=="Provedores":
                expect(page.locator(".provider-compact")).to_have_count(2)
                expect(page.locator(".provider-compact").nth(0)).to_contain_text("llama3.2:1b")
                expect(page.locator(".provider-compact").nth(1)).to_contain_text("qwen3.5:2b")
            if label=="Permissões":
                expect(page.get_by_role("switch",name="Conversas e histórico")).to_be_visible()
                expect(page.get_by_role("switch",name="Configurações",exact=True)).to_have_attribute("aria-checked","true")
                update=page.get_by_role("switch",name="Atualizações")
                expect(update).to_have_attribute("aria-checked","true")
                before=len(portal_writes)
                update.click();expect(update).to_have_attribute("aria-checked","false")
                update.click();expect(page.locator("#modal")).to_be_visible()
                assert len(portal_writes)==before+1
                page.locator("#modal").get_by_role("button",name="Autorizar",exact=True).click()
                expect(update).to_have_attribute("aria-checked","true")
                assert [x["enabled"] for x in portal_writes[before:]]==[False,True]
                # No automatic task control grant; explicitly authorize its narrow scope.
                control=page.get_by_role("switch",name="Controle de tarefas")
                expect(control).to_have_attribute("aria-checked","false")
                before=len(portal_writes)
                control.click()
                expect(page.locator("#modal")).to_contain_text("Não permite controlar tarefas locais nem de outros computadores.")
                assert len(portal_writes)==before
                page.locator("#modal").get_by_role("button",name="Cancelar",exact=True).click()
                expect(control).to_have_attribute("aria-checked","false")
                assert len(portal_writes)==before
                # A refused mutation leaves the permission off and shows an actual error.
                portal_control_refused=True
                control.click()
                page.locator("#modal").get_by_role("button",name="Autorizar",exact=True).click()
                expect(control).to_have_attribute("aria-checked","false")
                expect(page.locator("#portalPermissionMount .form-error")).to_be_visible()
                portal_control_refused=False
                # The local grant is pending until the server acknowledges the generation.
                control.click()
                page.locator("#modal").get_by_role("button",name="Autorizar",exact=True).click()
                expect(control).to_have_attribute("aria-checked","true")
                expect(control).to_have_text("Pendente")
                portal_control_ack=True
                expect(control).to_have_text("Ativo",timeout=10000)
                control.click()
                expect(control).to_have_attribute("aria-checked","false")
                expect(control).to_have_text("Desativado")
                assert portal_writes[before:]==[
                    {"action":"remote_task_control","enabled":True,"confirmed":True},
                    {"action":"remote_task_control","enabled":True,"confirmed":True},
                    {"action":"remote_task_control","enabled":False,"confirmed":True}]
                # Work metadata and mutating controls have separate opt-ins, neither automatic.
                sync=page.get_by_role("switch",name="Sincronização do trabalho")
                work_control=page.get_by_role("switch",name="Comandos do trabalho")
                expect(sync).to_have_attribute("aria-checked","false")
                expect(work_control).to_be_disabled()
                before=len(portal_writes)
                sync.click()
                expect(page.locator("#modal")).to_contain_text("não recebe conteúdo, caminhos privados")
                assert len(portal_writes)==before
                page.locator("#modal").get_by_role("button",name="Autorizar",exact=True).click()
                expect(sync).to_have_text("Pendente")
                expect(work_control).to_have_attribute("aria-checked","false")
                portal_work_ack=True;expect(sync).to_have_text("Ativo",timeout=10000)
                work_control.click()
                expect(page.locator("#modal")).to_contain_text("Não transfere novas autorizações")
                assert len(portal_writes)==before+1
                page.locator("#modal").get_by_role("button",name="Autorizar",exact=True).click()
                expect(work_control).to_have_text("Pendente")
                portal_work_control_ack=True;expect(work_control).to_have_text("Ativo",timeout=10000)
                work_control.click()
                expect(work_control).to_have_attribute("aria-checked","false")
                expect(sync).to_have_attribute("aria-checked","true")
                work_control.click();page.locator("#modal").get_by_role("button",name="Autorizar",exact=True).click()
                expect(work_control).to_have_attribute("aria-checked","true")
                sync.click()
                expect(sync).to_have_text("Desativado")
                expect(work_control).to_have_text("Desativado")
                expect(work_control).to_be_disabled()
                assert portal_writes[before:]==[
                    {"action":"remote_work","enabled":True,"allow_control":False,"confirmed":True},
                    {"action":"remote_work","enabled":True,"allow_control":True,"confirmed":True},
                    {"action":"remote_work","enabled":True,"allow_control":False,"confirmed":True},
                    {"action":"remote_work","enabled":True,"allow_control":True,"confirmed":True},
                    {"action":"remote_work","enabled":False,"allow_control":False,"confirmed":True}]
                expect(page.get_by_role("switch",name="Excluir conversas sincronizadas pelo portal")).to_have_count(0)
                if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"permissoes-{w}.png"),animations="disabled")
        page.get_by_role("button",name="Aparência").click()
        expect(page.locator("#content")).to_contain_text("Nuvem neural")
        for label in ("Portal","Windows","Conversas"):
            expect(page.locator(".settings-tabs").get_by_role("button",name=label,exact=True)).to_have_count(0)
        page.locator(".settings-tabs").get_by_role("button",name="Segurança",exact=True).click()
        expect(page.get_by_role("switch",name="Conversas e histórico")).to_have_count(0)
        page.keyboard.press("Escape")
        expect(page.locator("#chatInput")).to_be_visible()
        # A catalog item is preserved as a real selectable chat; no API action
        # occurs merely from hovering/seeing the remote activity controls.
        if w<=850:page.locator("#menuToggle").click()
        expect(page.locator(".chat-history-sidebar")).to_be_visible()
        page.locator("#chatHistorySearch").fill("Posso separar")
        expect(page.locator(".chat-history-list .chat-history-row")).to_have_count(1)
        expect(page.locator(".chat-history-list")).to_contain_text("Revisão de projetos")
        page.locator("#chatHistorySearch").fill("")
        expect(page.locator(".chat-history-list .chat-history-row")).to_have_count(2)
        expect(page.get_by_role("button",name="Painel",exact=True)).to_be_visible()
        page.get_by_role("button",name="Painel",exact=True).click()
        expect(page.locator("#content #neuralCpu")).to_be_visible()
        expect(page.locator("#content #neuralRam")).to_be_visible()
        assert page.locator("#content button, #content a").count()==0
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"painel-{w}.png"),animations="disabled")
        page.keyboard.press("Escape")
        if w<=850:page.locator("#menuToggle").click()
        expect(page.locator(".chat-history-sidebar")).to_contain_text("Revisão de projetos")
        expect(page.locator("#sidebarAccountPlan")).to_have_text("Profissional")
        for title in ("Trabalho","Conhecimento","Controle"):
            expect(page.locator("#navigation").get_by_role("button",name=title,exact=True)).to_have_count(0)
        if w<=850:page.locator("#scrim").click(position={"x":w-12,"y":h//2})
        for label,tabs in (("Trabalho",("Agentes","Metas","Monitoramento","Entrada")),("Conhecimento",("Pesquisa","Espaços","Estúdio","Armazenamento")),("Controle",("Aprovações","Auditoria"))):
            gear.click()
            menu.get_by_role("menuitem",name=label,exact=True).click()
            expect(menu).not_to_be_visible()
            expect(page.locator("#breadcrumb")).to_have_text(label)
            expect(page.locator(".area-tabs [aria-current=page]")).to_have_text(tabs[0])
            assert page.locator(".area-tabs").evaluate("(e)=>getComputedStyle(e).flexWrap")=="nowrap"
            assert page.locator(".area-tabs button .icon").count()==len(tabs)
            for tab in tabs:
                page.locator(".area-tabs").get_by_role("button",name=tab,exact=True).click()
                expect(page.locator(".area-tabs [aria-current=page]")).to_have_text(tab)
                expect(page.locator("#centralConfigMount")).to_be_visible()
                assert page.locator("#navigation").get_by_role("button",name=tab,exact=True).count()==0
                if tab=="Agentes":
                    expect(page.locator(".agents-grid .card")).to_have_count(6)
                    assert page.locator(".hero p").evaluate("(e)=>getComputedStyle(e).color")!="rgb(36, 61, 80)"
                    assert len(set(round(card.bounding_box()["y"]) for card in page.locator(".agents-grid .card").all()))>1
                    if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"agentes-{w}.png"),animations="disabled")
            gear.click()
            expect(menu.get_by_role("menuitem",name=label,exact=True)).to_have_attribute("aria-current","page")
            page.keyboard.press("Escape")
            expect(page.locator(".area-tabs")).to_be_visible()
            page.keyboard.press("Escape")
        if w<=850:page.locator("#menuToggle").click()
        page.get_by_role("button",name="Tarefas",exact=True).click()
        expect(page.locator("#content")).to_contain_text("Tarefas")
        expect(page.locator("#assistantDrawer")).not_to_be_visible()
        expect(page.locator("#missionFilter option[value=falhou]")).to_have_text("Falhas")
        page.locator("#missionSearch").fill("sem correspondência")
        expect(page.get_by_role("button",name="Nova tarefa",exact=True)).to_have_count(1)
        expect(page.get_by_role("button",name="Limpar filtros",exact=True)).to_be_visible()
        page.get_by_role("button",name="Limpar filtros",exact=True).click()
        expect(page.locator("#missionSearch")).to_have_value("")
        page.get_by_role("button",name="Abrir",exact=True).click()
        expect(page.locator("#missionTabMount")).to_be_visible()
        expect(page.locator(".page-tabs button .icon")).to_have_count(5)
        toolbar=page.get_by_role("toolbar",name="Ações da tarefa")
        def check_actions(labels):
            expect(toolbar.locator("button")).to_have_count(len(labels))
            boxes=[]
            for label in labels:
                b=toolbar.get_by_role("button",name=label,exact=True)
                expect(b).to_have_attribute("title",label)
                assert b.inner_text().strip()==""
                boxes.append(b.bounding_box())
            assert max(b["y"] for b in boxes)-min(b["y"] for b in boxes)<2
            assert all(b["width"]<=42 and b["height"]<=42 for b in boxes)
        check_actions(("Executar","Abrir pasta","Baixar evidências","Configurações"))
        expect(toolbar.get_by_role("button",name="Abrir pasta")).to_be_disabled()
        toolbar.get_by_role("button",name="Executar",exact=True).click()
        modal=page.locator("#modal")
        expect(modal).to_be_visible()
        expect(modal).to_contain_text("Pronto para começar?")
        for sel in (".quick-info",".notice.warn",".wizard-advanced","#closeModal","textarea"):
            target=modal.locator(sel).first
            expect(target).to_be_visible()
            colors=target.evaluate("(e)=>{const c=getComputedStyle(e);return [c.backgroundColor,c.color]}")
            assert colors[0] not in ("rgb(255, 255, 255)","rgb(244, 246, 248)","rgb(255, 242, 216)"),colors
            assert colors[1] not in ("rgb(36, 61, 80)","rgb(21, 54, 79)","rgb(139, 85, 21)"),colors
        expect(modal.get_by_role("button",name="Autorizar e iniciar")).to_be_visible()
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"modal-tarefa-{w}.png"),animations="disabled")
        modal.get_by_role("button",name="Fechar").click()
        expect(modal).not_to_be_visible()
        mission_fixture.update(status="executando",events=[{"kind":"user","text":"Execução anterior"},{"kind":"answer","text":"Resultado antigo que não deve ser reapresentado"},{"kind":"user","text":"Nova execução"}])
        page.evaluate("refresh(true)")
        check_actions(("Abrir pasta","Baixar evidências","Pausar","Cancelar","Configurações"))
        expect(toolbar.get_by_role("button",name="Configurações")).to_be_disabled()
        expect(page.locator(".manager-result")).to_have_count(0)
        toolbar.get_by_role("button",name="Cancelar",exact=True).click()
        expect(modal).to_contain_text("A execução será interrompida")
        modal.get_by_role("button",name="Fechar").click()
        mission_fixture["status"]="pausada";page.evaluate("refresh(true)")
        check_actions(("Abrir pasta","Baixar evidências","Retomar","Cancelar","Configurações"))
        mission_fixture.update(status="falhou",events=[{"kind":"error","text":"Provedor excedeu o tempo limite."}])
        page.evaluate("refresh(true)")
        expect(page.locator(".failure-summary")).to_contain_text("A tarefa não foi concluída.")
        expect(page.locator(".failure-summary")).to_contain_text("Provedor excedeu o tempo limite.")
        check_actions(("Executar","Abrir pasta","Baixar evidências","Configurações"))
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"tarefa-falha-{w}.png"),animations="disabled")
        mission_fixture.update(status="aguardando_acoes",delivery_incomplete=True,actions=[
          {"id":"create","tipo":"criar","status":"concluida","resultado":"Criado","caminho":"out.txt","evidence":{"path":"out.txt","validated":True,"format":"txt","bytes":1,"sha256":"ab"*32}},
          {"id":"read","tipo":"ler","status":"concluida","resultado":"Conteúdo","caminho":"in.txt"},
          {"id":"uncertain","tipo":"editar","status":"incerta","resultado":"Incerta","caminho":"out.txt"},
          {"id":"pending","tipo":"criar","status":"pendente","caminho":"next.txt"}],changed=["out.txt","old.txt"])
        page.evaluate("refresh(true)")
        check_actions(("Revisar ações","Abrir pasta","Baixar evidências","Configurações"))
        expect(page.locator("#missionTabMount")).to_contain_text("A entrega registrada está incompleta")
        toolbar.get_by_role("button",name="Revisar ações").click()
        expect(page.locator(".page-tabs [aria-selected=true]")).to_contain_text("Ações")
        expect(page.locator('.action-card [data-action=action-context]')).to_have_count(1)
        expect(page.locator('.action-card [data-action=action-context]')).to_have_attribute("data-id","read")
        page.get_by_role("tab",name="Arquivos").click()
        expect(page.locator(".file-row").first).to_contain_text("validação não confirmada")
        expect(page.locator(".file-row").first).not_to_contain_text("abababab")
        mission_fixture.update(status="cancelando")
        page.evaluate("refresh(true)")
        expect(toolbar.get_by_role("button",name="Cancelar")).to_have_count(0)
        mission_fixture.update(status="interrompida",events=[{"kind":"user","text":"Execução anterior"},{"kind":"error","text":"Erro de outra execução"},{"kind":"user","text":"Execução atual"}])
        page.evaluate("refresh(true)")
        expect(page.locator(".failure-summary")).to_contain_text("A execução foi interrompida")
        expect(page.locator(".failure-summary")).not_to_contain_text("Erro de outra execução")
        page.get_by_role("tab",name="Contexto").click()
        expect(page.locator(".page-tabs [aria-selected=true]")).to_contain_text("Contexto")
        page.keyboard.press("Escape")
        if w<=850:page.locator("#menuToggle").click()
        page.get_by_role("button",name="Fila",exact=True).click()
        expect(page.locator("#breadcrumb")).to_have_text("Fila")
        expect(page.locator(".workflow-tabs button .icon")).to_have_count(2)
        job=page.locator(".workflow-job").first
        expect(job).to_contain_text("Trabalho de teste")
        job.locator("summary").click()
        expect(job).to_contain_text("Nenhum resultado ou evento confirmado ainda.")
        before=calls.count(("POST","/api/autonomy/control"))
        job.get_by_role("button",name="Cancelar",exact=True).click()
        expect(page.locator("#modal")).to_contain_text("Efeitos já realizados não serão desfeitos.")
        assert calls.count(("POST","/api/autonomy/control"))==before
        page.locator("#modal").get_by_role("button",name="Cancelar tarefa",exact=True).click()
        expect(job).to_contain_text("Cancelada")
        assert calls.count(("POST","/api/autonomy/control"))==before+1
        page.get_by_role("tab",name="Modelos",exact=True).click()
        expect(page.locator(".workflow-tabs [aria-selected=true]")).to_have_text("Modelos")
        expect(page.get_by_role("tab",name="Permissões",exact=True)).to_have_count(0)
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"fila-{w}.png"),animations="disabled")
        page.keyboard.press("Escape")
        if w<=850:page.locator("#menuToggle").click()
        page.locator("#accountChip").click()
        expect(page.locator("#accountMenu")).to_be_visible()
        page.get_by_role("button",name="Perfil",exact=True).click()
        expect(page.locator("#accountProfileName")).to_have_value("Cliente QA")
        # Real inputs with the production CSP. Force fallback for the second
        # decode path; tests do not weaken img-src or imitate invalid images.
        for i,format in enumerate(("png","jpeg","webp","gif","bmp")):
            if i==1:page.evaluate("()=>{window.createImageBitmap=()=>Promise.reject(Error('forced fallback'))}")
            if format in ("gif","bmp"):
                out=io.BytesIO();Image.new("RGB",(32,32),(80,210,194)).save(out,format=format.upper());image=base64.b64encode(out.getvalue()).decode()
            else:image=page.evaluate("""format=>{const c=document.createElement('canvas');c.width=c.height=32;const ctx=c.getContext('2d');ctx.fillStyle='#59dbce';ctx.fillRect(0,0,32,32);return c.toDataURL('image/'+format).split(',')[1]}""",format)
            before=len(avatar_writes)
            with page.expect_file_chooser() as file_pick:
                page.get_by_role("button",name="Adicionar foto" if i==0 else "Alterar foto").click()
            file_pick.value.set_files({"name":"foto."+format,"mimeType":("application/octet-stream" if i==2 else "image/"+format),"buffer":base64.b64decode(image)})
            expect(page.get_by_role("button",name="Alterar foto")).to_be_enabled()
            expect(page.locator(".account-profile-avatar")).to_be_visible()
            assert len(avatar_writes)==before+1
        # Corrupt JPEG signature is detected by actual decoders, never sent.
        before=len(avatar_writes)
        with page.expect_file_chooser() as file_pick:
            page.get_by_role("button",name="Alterar foto").click()
        file_pick.value.set_files({"name":"invalida.jpg","mimeType":"image/jpeg","buffer":b"\xff\xd8\xff"+b"bad-image-body"})
        expect(page.locator(".form-error")).to_contain_text("Não foi possível abrir")
        assert len(avatar_writes)==before
        expect(page.locator(".account-profile-avatar")).to_be_visible()
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"perfil-{w}.png"),animations="disabled")
        page.get_by_role("button",name="Remover foto").click()
        page.locator("#modal").get_by_role("button",name="Remover",exact=True).click()
        expect(page.get_by_role("button",name="Adicionar foto")).to_be_visible()
        page.locator("#accountProfileName").fill("Cliente Renomeado")
        page.get_by_role("button",name="Salvar",exact=True).click()
        expect(page.get_by_text("Perfil salvo no portal.")).to_be_visible()
        expect(page.locator("#accountProfileName")).to_have_value("Cliente Renomeado")
        page.keyboard.press("Escape")
        if w<=850:page.locator("#menuToggle").click()
        page.locator("#accountChip").click()
        page.get_by_role("button",name="Plano",exact=True).click()
        expect(page.locator("#content")).to_contain_text("Profissional")
        expect(page.locator("#content")).to_contain_text("Licença ativa")
        expect(page.locator(".account-plan-price strong")).to_have_text("R$ 100,00")
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"plano-{w}.png"),animations="disabled")
        page.keyboard.press("Escape")
        if w<=850:page.locator("#menuToggle").click()
        page.locator("#accountChip").click()
        page.keyboard.press("Escape")
        expect(page.locator("#accountMenu")).not_to_be_visible()
        if w<=850:page.locator("#scrim").click(position={"x": w-10, "y": 100})
        if os.getenv("QA_SCREENSHOT_DIR"):
            page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"desktop-neural-{w}.png"),animations="disabled")
        page.locator("#chatInput").fill("Meu rascunho")
        expect(page.locator("#chatInput")).to_have_value("Meu rascunho")
        assert not errors, errors
        assert not any(m=="POST" and ("operator" in p or "vision" in p or "voice" in p) for m,p in calls)
        print(f"PASS actual native entry point at {w}x{h}")
        page.close()
    browser.close()
