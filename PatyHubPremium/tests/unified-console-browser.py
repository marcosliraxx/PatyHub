"""Exercise the actual local entry point in Chromium with an isolated mock API.

No user credentials, local computer operations, microphone or live provider.
Run explicitly with CHROMIUM_BIN and optional QA_SCREENSHOT_DIR.
"""
import os
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"web"
A="a"*32;B="b"*32
chats=[{"id":A,"title":"Revisão de projetos","updated_at":"2026-12-30T21:59:00+00:00"},{"id":B,"title":"Outro projeto","updated_at":"2026-12-30T21:58:00+00:00"}]
messages=[{"id":"message-a","role":"user","text":"Vamos organizar esta área?","time":"2026-12-30T21:59:00+00:00"},
          {"id":"message-b","role":"assistant","text":"Claro. Posso separar as tarefas por projeto.","time":"2026-12-30T22:00:00+00:00","provider":"Ollama","model":"qwen3.5:2b"}]
calls=[]
account_fixture={"id":42,"name":"Cliente QA","email":"qa@example.invalid","plan":"Profissional"}
def route(req):
    path=urlparse(req.request.url).path
    if path.startswith("/api/"):
        calls.append((req.request.method,path))
        value={"ok":True}
        if path=="/api/state":value.update(providers=[],catalogue=[],agents=[],missions=[],chats=chats,settings={},platform={},assistant_profile={},local_bootstrap={"state":"ready","model":"qwen3.5:2b"})
        elif path.startswith("/api/chat/") and path.split("/")[-1] in (A,B):value.update(id=path.split("/")[-1],status="idle",messages=messages,operators=[])
        elif path=="/api/hosted-mobile/settings":
            body=json.loads(req.request.post_data or "{}")
            if body.get("action")=="account_profile_save":
                assert set(body)=={"action","name"}
                account_fixture["name"]=body["name"]
            value.update(mode="account",enabled=True,connected=True,licensed=True,account_verified=True,account=account_fixture,portal_permissions={"confirmed":True,"chat":True,"history":True,"update":True,"settings":True},plan_details={"name":"Profissional","description":"Plano de teste","price_cents":10000,"active":True})
        elif path=="/api/chat/profile":value.update(unified_instructions="Preferência de exemplo")
        elif path=="/api/assistant/telemetry":value.update(cpu_percent=12,ram_bytes=17179869184,ram_available_bytes=8589934592)
        req.fulfill(status=200,content_type="application/json",body=json.dumps(value));return
    file=WEB/"brand-default.png" if path=="/brand/logo.png" else WEB/path.lstrip("/") if path!="/" else WEB/"index.html"
    if file.is_file():
        if file.suffix==".html":req.fulfill(status=200,content_type="text/html",body=file.read_text().replace("__PATY_TOKEN__","qa-token"))
        else:req.fulfill(path=str(file))
    else:req.fulfill(status=404,body="")
with sync_playwright() as pw:
    opts={"headless":True,"args":["--no-sandbox"]}
    if os.getenv("CHROMIUM_BIN"):opts["executable_path"]=os.environ["CHROMIUM_BIN"]
    browser=pw.chromium.launch(**opts)
    for w,h in ((1440,900),(390,844)):
        account_fixture["name"]="Cliente QA"
        page=browser.new_page(viewport={"width":w,"height":h})
        errors=[]
        if w>850:page.add_init_script("window.__patyNativeWindow=true;window.__nativeRoutes=[];window.open=(url)=>{window.__nativeRoutes.push(url);return null}")
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.route("http://central.test/**",route)
        page.goto("http://central.test/")
        expect(page.locator("#shell")).to_have_attribute("data-companion-mode","focus")
        expect(page.locator("#chatInput")).to_be_visible(timeout=15000)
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
            assert page.locator("#nativeWindowMenu").bounding_box()["y"]==0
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
        page.locator("#assistantSettings").click()
        expect(page.locator("#content .settings-tabs")).to_be_visible()
        expect(page.locator("#assistantDrawer")).not_to_be_visible()
        assert page.locator("#centralConfigMount [data-action=nav]").count()==0
        for label in ("Instruções","Provedores","Recursos","Memória","Conversas","Permissões","Windows","Segurança","Desinstalar"):
            expect(page.locator(".settings-tabs").get_by_role("button",name=label,exact=True)).to_be_visible()
        page.get_by_role("button",name="Instruções",exact=True).click()
        expect(page.locator("#instructionsInput")).to_be_visible()
        page.locator("#instructionsInput").fill("Preferência de exemplo")
        expect(page.locator("#instructionsInput")).to_have_value("Preferência de exemplo")
        assert not page.locator("#modal").is_visible()
        if os.getenv("QA_SCREENSHOT_DIR"):page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"])/f"settings-{w}.png"),animations="disabled")
        for label,selector in (("Provedores","#content h1"),("Conversas","#centralConfigMount .chat-history"),("Memória","#centralConfigMount"),("Recursos","#centralConfigMount"),("Permissões","#centralConfigMount .panel"),("Windows","#centralConfigMount"),("Segurança","#patyConfigPage"),("Desinstalar","#patyConfigPage")):
            page.locator(".settings-tabs").get_by_role("button",name=label,exact=True).click()
            expect(page.locator(".settings-tabs [aria-current=page]")).to_have_text(label)
            expect(page.locator(selector).first).to_be_visible()
        page.get_by_role("button",name="Aparência").click()
        expect(page.locator("#content")).to_contain_text("Nuvem neural")
        page.get_by_role("button",name="Portal").click()
        expect(page.locator("#centralConfigMount")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#chatInput")).to_be_visible()
        # A catalog item is preserved as a real selectable chat; no API action
        # occurs merely from hovering/seeing the remote activity controls.
        if w<=850:page.locator("#menuToggle").click()
        expect(page.locator(".chat-history-sidebar")).to_be_visible()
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
        page.get_by_role("button",name="Tarefas",exact=True).click()
        expect(page.locator("#content")).to_contain_text("Tarefas")
        expect(page.locator("#assistantDrawer")).not_to_be_visible()
        page.keyboard.press("Escape")
        if w<=850:page.locator("#menuToggle").click()
        page.locator("#accountChip").click()
        expect(page.locator("#accountMenu")).to_be_visible()
        page.get_by_role("button",name="Perfil",exact=True).click()
        expect(page.locator("#accountProfileName")).to_have_value("Cliente QA")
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
