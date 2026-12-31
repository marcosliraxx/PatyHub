"""Optional actual browser test: visual choice cannot silently change voice or send audio."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from patyhub.server import HubServer
from patyhub.engine import Engine
from patyhub.store import Store
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright=None

BROWSER=os.getenv("PATY_CHROMIUM_EXECUTABLE")
WEB=Path(__file__).resolve().parents[1]/"web"

@unittest.skipUnless(BROWSER and sync_playwright,"Optional Chromium/Playwright fixture")
class VoiceModeBrowserTest(unittest.TestCase):
    def test_local_visuals_and_explicit_realtime_mode(self):
        with TemporaryDirectory(prefix="paty413-ui-") as d:
            engine=Engine(Store(Path(d)));server=HubServer(engine,WEB,account_verifier=lambda:True)
            Thread(target=server.serve_forever,daemon=True).start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(executable_path=BROWSER,args=["--no-sandbox","--disable-dev-shm-usage","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
                    view=browser.new_page(viewport={"width":1260,"height":820});errors=[];requests=[]
                    view.on("pageerror",lambda exc:errors.append(str(exc)));view.on("request",lambda req:requests.append(req.url))
                    view.goto(server.origin,wait_until="domcontentloaded");view.wait_for_selector(".neural-orb-wrap .particles-rendered",timeout=15000)
                    view.locator("#accountChip").click();view.locator("#assistantSettings").click();view.get_by_role("menuitem",name="Configurações").click()
                    view.locator(".settings-tabs").get_by_role("button",name="Voz",exact=True).click()
                    local=view.locator("[data-action=paty-voice-mode][data-mode=local]")
                    self.assertEqual(local.get_attribute("aria-pressed"),"true")
                    view.locator("#patyVoiceChoice").select_option("pm_alex");view.wait_for_function("()=>!appearanceWriteBusy&&appearance.localVoice==='pm_alex'");view.locator("#patyVoiceStyle").select_option("calm");view.wait_for_function("()=>!appearanceWriteBusy&&appearance.voiceStyle==='calm'");view.locator("#patyVoiceMaturity").select_option("mature_adult");view.wait_for_function("()=>!appearanceWriteBusy&&appearance.voiceMaturity==='mature_adult'")
                    self.assertEqual(view.evaluate("window.PatyVoicePrefs.localVoice()"),"pm_alex")
                    self.assertEqual(view.evaluate("window.PatyVoicePrefs.style()"),"calm")
                    self.assertEqual(view.evaluate("window.PatyVoicePrefs.maturity()"),"mature_adult")
                    for look in ("humanoid","orb"):
                        view.locator(".settings-tabs").get_by_role("button",name="Aparência",exact=True).click()
                        view.locator("[data-action=paty-look][data-look="+look+"]").click();view.wait_for_function("(look)=>!appearanceWriteBusy&&appearance.look===look",arg=look)
                        view.locator(".settings-tabs").get_by_role("button",name="Voz",exact=True).click()
                        self.assertEqual(local.get_attribute("aria-pressed"),"true")
                    view.locator("[data-action=paty-voice-mode][data-mode=realtime]").click();view.wait_for_function("()=>!appearanceWriteBusy&&appearance.voiceMode==='realtime'")
                    self.assertEqual(view.locator("[data-action=paty-voice-mode][data-mode=realtime]").get_attribute("aria-pressed"),"true")
                    view.locator("#patyVoiceChoice").select_option("cedar");view.wait_for_function("()=>!appearanceWriteBusy&&appearance.realtimeVoice==='cedar'")
                    self.assertEqual(view.evaluate("window.PatyVoicePrefs.realtimeVoice()"),"cedar")
                    self.assertEqual(view.evaluate("appearanceRemote.values.localVoice"),"pm_alex")
                    view.keyboard.press("Escape")
                    mic=view.locator(".chat-composer [data-action=companion-local-conversation]")
                    self.assertEqual(mic.get_attribute("aria-label"),"Conversar em tempo real")
                    self.assertFalse(any("api.openai.com" in u for u in requests))
                    mic.click();view.get_by_text("Ligação em tempo real",exact=True).wait_for(timeout=10000)
                    self.assertFalse(any("api.openai.com" in u for u in requests))
                    self.assertEqual(errors,[])
                    browser.close()
            finally:server.shutdown();server.server_close();engine.shutdown()

if __name__=="__main__":unittest.main()
