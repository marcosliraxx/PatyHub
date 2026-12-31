"""Optional actual Chromium regression for the application voice transport.

Run with PATY_CHROMIUM_EXECUTABLE pointing to an installed executable and
Playwright installed. No network services, downloaded models or real devices
are needed: the local Ollama HTTP fixture is real; STT/TTS are deterministic
local endpoint fixtures. Actual neural workers are verified separately.
"""
import base64
import io
import json
import os
import tempfile
import threading
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from patyhub.engine import Engine
from patyhub.server import HubServer
from patyhub.store import Store

WEB=Path(__file__).resolve().parents[1]/"web"
BROWSER=os.getenv("PATY_CHROMIUM_EXECUTABLE")
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright=None

@unittest.skipUnless(BROWSER and sync_playwright,"Optional Chromium/Playwright fixture")
class VoiceTransportBrowserTest(unittest.TestCase):
    def test_direct_voice_local_route_and_pilot_guard(self):
        seen=[];spoken=[];allowed=threading.Event();body_received=threading.Event()
        class OllamaFixture(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def reply(self,obj):
                body=json.dumps(obj).encode();self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
            def do_GET(self):
                if self.path=="/api/version":self.reply({"version":"0.6.0"})
                elif self.path=="/api/tags":self.reply({"models":[{"name":"llama3.2:1b","size":1300000000}]})
                else:self.send_error(404)
            def do_POST(self):
                d=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path!="/api/chat":self.send_error(404);return
                if d["options"]["num_predict"]==24:reply="OK"
                else:
                    seen.append((d,self.headers.get("Authorization")))
                    first={"model":d["model"],"message":{"content":"Olá! Estou pronta para conversar. "},"done":False}
                    last={"model":d["model"],"message":{"content":"Como posso ajudar?"},"done":True}
                    a=json.dumps(first).encode()+b"\n";b=json.dumps(last).encode()+b"\n"
                    self.send_response(200);self.send_header("Content-Type","application/x-ndjson")
                    self.send_header("Content-Length",str(len(a)+len(b)));self.end_headers()
                    self.wfile.write(a);self.wfile.flush();body_received.set();allowed.wait(12)
                    self.wfile.write(b);self.wfile.flush();return
                self.reply({"model":d["model"],"message":{"content":reply},"done":True})
        try:ollama=ThreadingHTTPServer(("127.0.0.1",11434),OllamaFixture)
        except OSError:self.skipTest("Local Ollama port in use")
        threading.Thread(target=ollama.serve_forever,daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                engine=Engine(Store(Path(tmp)))
                engine.local_voice.status=lambda:{"ready":True,"speech_ready":True,"language":"pt","active":False}
                engine.local_voice.transcribe=lambda data:{"text":"Explique o que é um arquivo PDF.","local":True}
                wav=io.BytesIO()
                with wave.open(wav,"wb") as audio:
                    audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(24000);audio.writeframes(b"\0\0"*12000)
                encoded=base64.b64encode(wav.getvalue()).decode("ascii")
                def synthesize(data):
                    spoken.append(data["text"]);return {"audio":encoded,"local":True,"mime":"audio/wav"}
                engine.local_voice.synthesize=synthesize
                server=HubServer(engine,WEB,account_verifier=lambda:True);threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    with sync_playwright() as p:
                        browser=p.chromium.launch(executable_path=BROWSER,args=["--no-sandbox","--disable-dev-shm-usage"])
                        page=browser.new_page(viewport={"width":1260,"height":820});requests=[];errors=[]
                        page.on("request",lambda r:requests.append((r.url,r.post_data)));page.on("pageerror",lambda e:errors.append(str(e)))
                        page.add_init_script("""
                        window.micCalls=window.micStops=window.speechCalls=0;
                        Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async()=>{window.micCalls++;return {getTracks:()=>[{stop:()=>window.micStops++}]}}});
                        const Native=window.AudioContext;
                        class FixtureContext extends Native{
                            constructor(){super({sampleRate:16000})}
                            createMediaStreamSource(){this.capturing=true;return {connect(){},disconnect(){}}}
                            createGain(){return this.capturing?{gain:{value:0},connect(){},disconnect(){}}:super.createGain()}
                            createScriptProcessor(){let i=0,t;const n={onaudioprocess:null,connect(){t=setInterval(()=>n.onaudioprocess?.({inputBuffer:{getChannelData:()=>new Float32Array(4096).fill(i++<3?.1:0)}}),100)},disconnect(){clearInterval(t)}};return n}
                            createBufferSource(){const node=super.createBufferSource(),start=node.start.bind(node);node.start=(...a)=>{window.speechCalls++;return start(...a)};return node}
                        }
                        window.AudioContext=FixtureContext;
                        """)
                        page.goto(server.origin,wait_until="domcontentloaded")
                        page.wait_for_selector(".neural-orb-wrap")
                        page.wait_for_function("()=>typeof bootstrapInfo !== 'undefined' && bootstrapInfo.state === 'ready'")
                        # One microphone, no duplicate controls, and icon-only tools.
                        for action in ("companion-local-conversation","companion-vision","companion-pilot"):
                            self.assertEqual(page.locator(f'.chat-compose-actions button[data-action={action}]').count(),1)
                        self.assertEqual(page.locator('.neural-activity').count(),0)
                        page.locator('.chat-compose-actions button[data-action=companion-local-conversation]').click()
                        page.wait_for_function("()=>window.micCalls===1")
                        mic=page.locator('.chat-compose-actions [data-action=companion-local-conversation]')
                        self.assertEqual(mic.get_attribute("aria-label"),"Encerrar conversa")
                        self.assertEqual(page.locator("#localVoiceCancel").count(),0)
                        self.assertFalse(page.locator("#chatInput").evaluate("el => el.readOnly"))
                        self.assertTrue(body_received.wait(15))
                        page.wait_for_function("()=>document.getElementById('chatInput').value===''",timeout=5000)
                        self.assertGreaterEqual(page.evaluate("micStops"),1)
                        self.assertEqual(page.locator(".chat-compose-actions [data-action=chat-cancel]:visible").count(),0)
                        # First complete sentence must be spoken before Ollama finishes.
                        page.wait_for_function("()=>window.speechCalls>0",timeout=8000)
                        self.assertFalse(allowed.is_set());self.assertEqual(spoken,["Olá! Estou pronta para conversar."])
                        page.locator("#chatInput").fill("Explique agora o formato TXT.")
                        page.locator("#chatSend").click()
                        page.wait_for_function("()=>document.getElementById('localVoiceStatus').textContent.includes('fila')")
                        self.assertEqual(page.locator("#chatInput").input_value(),"Explique agora o formato TXT.")
                        allowed.set()
                        page.wait_for_function("()=>window.speechCalls===2",timeout=15000)
                        self.assertEqual(spoken,["Olá! Estou pronta para conversar.","Como posso ajudar?"])
                        self.assertIsNone(seen[0][1]);self.assertEqual(seen[0][0]["messages"][-1]["content"],"Explique o que é um arquivo PDF.")
                        self.assertTrue(any("/api/chat/prepare" in url and json.loads(body)["brain"]=="local" for url,body in requests if body))
                        self.assertFalse(any("/api/chat/cancel" in url for url,_ in requests))
                        self.assertEqual(errors,[])
                        # For next turn, cancel after first sentence playback started;
                        # late text must not synthesize, play again, or reopen mic.
                        allowed.clear();body_received.clear()
                        self.assertEqual(page.locator("#shell").get_attribute("data-paty-look"),"orb")
                        page.evaluate("saveAppearance('look','humanoid')")
                        self.assertEqual(page.locator("#shell").get_attribute("data-paty-look"),"humanoid")
                        page.wait_for_function("()=>window.speechCalls===3",timeout=8000)
                        self.assertEqual(page.evaluate("micCalls"),1)
                        self.assertEqual(seen[1][0]["messages"][-1]["content"],"Explique agora o formato TXT.")
                        self.assertEqual(page.locator("#chatInput").input_value(),"")
                        page.wait_for_function("()=>window.speechCalls===3",timeout=8000)
                        mic.click()
                        self.assertEqual(mic.get_attribute("aria-label"),"Conversar por voz")
                        allowed.set()
                        page.wait_for_timeout(1700)
                        self.assertEqual(page.evaluate("speechCalls"),3)
                        self.assertEqual(page.evaluate("micCalls"),1)
                        self.assertEqual(spoken,["Olá! Estou pronta para conversar.","Como posso ajudar?","Olá! Estou pronta para conversar."])
                        self.assertTrue(any("/api/chat/cancel" in url for url,_ in requests))
                        self.assertEqual(errors,[]);browser.close()
                finally:
                    allowed.set();server.shutdown();server.server_close();engine.shutdown()
        finally:
            allowed.set();ollama.shutdown();ollama.server_close()

    def test_native_preview_independent_of_look(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            engine=Engine(Store(Path(tmp)))
            engine.local_voice.status=lambda:{"ready":True,"speech_ready":True,"language":"pt","active":False}
            active={"job_id":None,"playing":False};calls=[]
            def synthesize(data):
                calls.append(data);self.assertEqual(data["playback"],"native")
                active.update(job_id=data["job_id"],playing=True)
                time.sleep(1.5);active.update(job_id=None,playing=False)
                return {"played":True,"playback":"native","local":True}
            engine.local_voice.synthesize=synthesize
            engine.local_voice.playback_status=lambda:dict(active)
            server=HubServer(engine,WEB,account_verifier=lambda:True);threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(executable_path=BROWSER,args=["--no-sandbox","--disable-dev-shm-usage"])
                    page=browser.new_page(viewport={"width":1260,"height":820})
                    page.add_init_script("window.__patyNativeWindow=true; const Native=window.AudioContext; window.AudioContext=class extends Native{constructor(){throw Error('WebAudio must not play native preview')}}")
                    page.goto(server.origin,wait_until="domcontentloaded");page.wait_for_selector(".neural-orb-wrap")
                    for look in ("orb","humanoid"):
                        page.evaluate(f"saveAppearance('look','{look}')")
                        self.assertEqual(page.locator("#shell").get_attribute("data-paty-look"),look)
                        page.evaluate("void window.PatyLocalVoice.preview()")
                        if look=="orb":page.wait_for_function("()=>document.getElementById('localVoiceStatus')?.textContent==='Paty está falando com a voz neural local.'",timeout=10000)
                        page.wait_for_function("()=>document.getElementById('localVoiceStatus')?.textContent==='Amostra reproduzida.'",timeout=10000)
                    self.assertEqual(len(calls),2)
                    browser.close()
            finally:server.shutdown();server.server_close();engine.shutdown()

if __name__=="__main__":unittest.main()
