import http.client
import json
from pathlib import Path
import tempfile
import types
import unittest

from patyhub.remote_dashboard import (
    RemoteDashboard, RemoteError, TailscaleBridge, _read_status, COOKIE_NAME,
    HTTPS_PORT, SERVICE_PORT, _capture_browser,
)
from patyhub.store import Store

URL="https://pc-marcos.private-network.ts.net:8443"
OWNER="owner@example.test"
HOST=URL.split("//",1)[1]
TARGET="http://127.0.0.1:8765"

def conf():
    return {
        "TCP":{"8443":{"HTTPS":True}},
        "Web":{HOST:{"Handlers":{"/":{"Proxy":TARGET}}}},
        "AllowFunnel":{},
    }

class BridgeTests(unittest.TestCase):
    def test_only_private_exact_target(self):
        self.assertEqual(_read_status({},TARGET),"free")
        self.assertEqual(_read_status(conf(),TARGET),"private")
        data=conf()
        data["AllowFunnel"][HOST]=True
        self.assertEqual(_read_status(data,TARGET),"public")
        data=conf()
        data["Web"][HOST]["Handlers"]["/something"]={"Proxy":TARGET}
        self.assertEqual(_read_status(data,TARGET),"conflict")
        self.assertEqual(_read_status(conf(),"http://127.0.0.1:1234"),"conflict")

    def test_conflict_does_not_modify_config(self):
        state=conf()
        state["Web"][HOST]["Handlers"]["/"]["Proxy"]="http://127.0.0.1:9999"
        called=[]
        def runner(args,timeout):
            called.append(args)
            if args[0]=="status":
                data={"BackendState":"Running","Self":{"DNSName":HOST.split(":")[0]+".","UserID":7},"User":{"7":{"LoginName":OWNER}}}
            else:
                data=state
            return types.SimpleNamespace(returncode=0,stdout=json.dumps(data))
        bridge=TailscaleBridge(SERVICE_PORT,runner)
        self.assertEqual(bridge.inspect()["state"],"conflict")
        with self.assertRaises(RemoteError):
            bridge.activate()
        self.assertFalse(any("--bg" in a for a in called))

    def test_private_serve_call_exact_and_verified(self):
        state={}
        called=[]
        def runner(args,timeout):
            called.append(args)
            if args[0]=="status":
                data={"BackendState":"Running","Self":{"DNSName":HOST.split(":")[0]+".","UserID":7},"User":{"7":{"LoginName":OWNER}}}
            elif "--bg" in args:
                state.update(conf())
                data={}
            else:
                data=state
            return types.SimpleNamespace(returncode=0,stdout=json.dumps(data))
        bridge=TailscaleBridge(SERVICE_PORT,runner)
        actual=bridge.activate()
        self.assertTrue(actual["private"])
        self.assertIn(["serve","--bg",f"--https={HTTPS_PORT}",TARGET],called)
        self.assertEqual(actual["owner"],OWNER)

class Bridge:
    target=TARGET
    def __init__(self):
        self.private=True
    def inspect(self):
        return {"connected":True,"private":self.private,"state":"private" if self.private else "public",
                "url":URL,"owner":OWNER,"message":""}
    def activate(self):
        if not self.private:
            raise RemoteError("Não privado")
        return self.inspect()

class Queue:
    def __init__(self):
        self.calls=[]
        self.allow=True
        self.enabled=True
        self.jobs=[{"id":"job1","objective":"Relatório","status":"running","kind":"mission",
                    "events":[{"text":"token: super-secret-token-value","time":"2020"}],
                    "result":"Trabalho concluído","secret":"never","consent_token":"never"}]
    def status(self):
        return {"policy":{"enabled":self.enabled,"can_dispatch":self.enabled,"allow_computer":self.allow,"can_computer":self.allow and self.enabled,"paused":False,"consent_token":"never"},
                "jobs":self.jobs}
    def enqueue(self,data):
        self.calls.append(("enqueue",data))
        return {"id":"job2","status":"queued",**data}
    def control(self,data):
        self.calls.append(("control",data))
        return {"id":data["id"],"status":"cancelled"}

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.clock=1000
        self.store=Store(self.tmp.name)
        self.autonomy=Queue()
        self.engine=types.SimpleNamespace(store=self.store,autonomy=self.autonomy)
        self.bridge=Bridge()
        self.web=Path(__file__).resolve().parents[1]/"web"
        self.remote=RemoteDashboard(self.engine,self.web,0,bridge=self.bridge,clock=lambda:self.clock)
        self.assertEqual(self.remote.server.server_address[0],"127.0.0.1")
        self.port=self.remote.server.server_port

    def tearDown(self):
        self.remote.close()
        self.tmp.cleanup()

    def req(self,path,body=None,headers=None):
        h={"Host":HOST,"Tailscale-User-Login":OWNER}
        if body is not None:
            h.update({"Content-Type":"application/json","Origin":URL})
        h.update(headers or {})
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            conn.request("GET" if body is None else "POST",path,body=json.dumps(body) if body is not None else None,headers=h)
            reply=conn.getresponse()
            cookie=reply.getheader("Set-Cookie")
            raw=reply.read()
            data=json.loads(raw) if "application/json" in reply.getheader("Content-Type","") else raw
            return reply.status,data,cookie
        finally:
            conn.close()

    def enable(self):
        settings=self.remote.configure({"action":"enable","confirmed":True})
        self.assertTrue(settings["ready"])
        return settings["pairing_code"]

    def pair(self):
        code=self.enable()
        status,res,cookie=self.req("/api/mobile/pair",{"code":code})
        self.assertEqual(status,200)
        self.assertIn("HttpOnly",cookie)
        self.assertIn("Secure",cookie)
        self.assertIn("SameSite=Strict",cookie)
        self.assertTrue(cookie.startswith(COOKIE_NAME+"="))
        self.assertNotIn("pairing_code",self.remote.settings())
        self.assertEqual(self.req("/api/mobile/pair",{"code":code})[0],403)
        return {"Cookie":cookie.split(";",1)[0]}

    def test_static_is_private_and_api_requires_pairing(self):
        self.assertEqual(self.req("/")[0],403)
        with self.assertRaises(RemoteError):
            self.remote.configure({"action":"enable"})
        self.enable()
        self.assertEqual(self.req("/",headers={"Host":"localhost"})[0],403)
        self.assertEqual(self.req("/",headers={"Tailscale-User-Login":"other@example.test"})[0],403)
        self.assertEqual(self.req("/",headers={"Tailscale-User-Login":""})[0],403)
        self.assertEqual(self.req("/")[0],200)
        self.assertEqual(self.req("/api/mobile/status")[0],403)
        self.assertEqual(self.req("/api/state")[0],404)
        self.assertEqual(self.req("/api/remote/settings",{})[0],404)

    def test_pairing_session_and_read_only_status(self):
        headers=self.pair()
        status,data,_=self.req("/api/mobile/status",headers=headers)
        self.assertEqual(status,200)
        self.assertTrue(data["policy"]["can_dispatch"])
        self.assertEqual(data["jobs"][0]["id"],"job1")
        self.assertNotIn("never",json.dumps(data))
        self.assertNotIn("super-secret-token-value",json.dumps(data))
        self.assertEqual(self.req("/api/mobile/status",headers={**headers,"Tailscale-User-Login":"x"})[0],403)
        self.assertFalse(data["raw_screen"])

    def test_csrf_and_submit_only_standing_scope(self):
        headers=self.pair()
        status,data,_=self.req("/api/mobile/status",headers=headers)
        valid={**headers,"X-Paty-Mobile-CSRF":data["csrf"]}
        body={"objective":"Tarefa simples","kind":"mission","request_id":"req_12345"}
        self.assertEqual(self.req("/api/mobile/submit",body,headers=headers)[0],403)
        self.assertEqual(self.req("/api/mobile/submit",body,headers={**valid,"Origin":"https://attacker.test"})[0],403)
        self.assertEqual(self.req("/api/mobile/submit",{**body,"approved":True},headers=valid)[0],403)
        self.autonomy.allow=False
        self.assertEqual(self.req("/api/mobile/submit",{**body,"kind":"computer"},headers=valid)[0],403)
        self.autonomy.enabled=False
        self.assertEqual(self.req("/api/mobile/submit",body,headers=valid)[0],403)
        self.assertEqual(self.autonomy.calls,[])
        self.autonomy.enabled=True
        self.assertEqual(self.req("/api/mobile/submit",body,headers=valid)[0],200)
        self.assertEqual(self.autonomy.calls[-1],("enqueue",body))
        payload={"id":"job1","source":"queue","action":"cancel"}
        self.assertEqual(self.req("/api/mobile/control",payload,headers=headers)[0],403)
        self.assertEqual(self.req("/api/mobile/control",payload,headers=valid)[0],200)
        self.assertEqual(self.autonomy.calls[-1],("control",{"id":"job1","action":"cancel"}))
        self.assertEqual(self.req("/api/mobile/control",{**payload,"action":"configure"},headers=valid)[0],403)

    def test_expiry_revocation_and_funnel(self):
        expired=self.enable()
        self.clock+=601
        self.assertEqual(self.req("/api/mobile/pair",{"code":expired})[0],403)
        headers=self.pair()
        self.remote.configure({"action":"revoke"})
        self.assertEqual(self.req("/api/mobile/status",headers=headers)[0],403)
        headers=self.pair()
        self.bridge.private=False
        self.clock+=9
        self.assertEqual(self.req("/api/mobile/status",headers=headers)[0],403)
        self.remote.configure({"action":"disable"})
        self.assertEqual(self.req("/")[0],403)


    def test_optional_preview_revocable_and_limited_to_active_isolated_browser(self):
        headers=self.pair()
        # Native automation and default state must never transmit screenshots.
        op=self.store.create("operator",{"status":"running","objective":"Página pública"})
        native=types.SimpleNamespace(_backend=object())
        self.remote.publish_operator_preview(op["id"],native)
        self.assertFalse(self.req("/api/mobile/status",headers=headers)[1]["browser_preview_enabled"])
        with self.assertRaises(RemoteError):
            self.remote.configure({"action":"preview_on"})
        self.remote.configure({"action":"preview_on","confirmed":True})
        self.remote.publish_operator_preview(op["id"],native)
        self.assertIsNone(self.req("/api/mobile/status",headers=headers)[1]["browser_preview"])
        from patyhub.operator_tools import _Browser
        class Page:
            url="https://example.test/"
            frames=[1]
            def evaluate(self,script):
                return {"url":self.url,"title":"Museu","text":"Exposição pública de arte","suspicious":False,"count":8}
            def locator(self,selector):
                self.mask=selector
                return selector
            def screenshot(self,**kwargs):
                self.capture=kwargs
                return b"\x89PNG\r\n\x1a\n"+b"x"*100
        page=Page()
        session=types.SimpleNamespace(_gate=lambda:None)
        backend=object.__new__(_Browser)
        backend.page=page
        backend.context=types.SimpleNamespace(pages=[page])
        backend.session=session
        backend._allowed=lambda _:True
        session._backend=backend
        self.remote.publish_operator_preview(op["id"],session)
        view=self.req("/api/mobile/status",headers=headers)[1]["browser_preview"]
        self.assertEqual(view["id"],op["id"])
        self.assertIn("input",page.mask)
        self.assertFalse(page.capture["full_page"])
        frame_path="/api/mobile/preview?v="+view["version"]
        self.assertEqual(self.req(frame_path)[0],403)
        self.assertEqual(self.req("/api/mobile/preview?v=other",headers=headers)[0],403)
        self.assertEqual(self.req(frame_path,headers=headers)[1][:8],b"\x89PNG\r\n\x1a\n")
        self.remote.clear_operator_preview(op["id"])
        self.assertEqual(self.req(frame_path,headers=headers)[0],403)
        page.url="https://example.test/?token=private"
        self.remote.publish_operator_preview(op["id"],session)
        self.assertIsNone(self.req("/api/mobile/status",headers=headers)[1]["browser_preview"])
        page.url="https://example.test/"
        page.evaluate=lambda _:{"url":page.url,"title":"Login","text":"Senha","suspicious":True,"count":8}
        self.assertIsNone(_capture_browser(session))
        page.evaluate=lambda _:{"url":page.url,"title":"Museu","text":"Público","suspicious":False,"count":8}
        self.remote.publish_operator_preview(op["id"],session)
        self.assertIsNotNone(self.req("/api/mobile/status",headers=headers)[1]["browser_preview"])
        self.store.modify("operator",op["id"],lambda d:d.update(status="success"))
        self.assertIsNone(self.req("/api/mobile/status",headers=headers)[1]["browser_preview"])
        self.remote.configure({"action":"preview_off"})
        self.assertFalse(self.req("/api/mobile/status",headers=headers)[1]["browser_preview_enabled"])

    def test_session_survives_server_restart_but_revocable(self):
        headers=self.pair()
        self.remote.close()
        self.remote=RemoteDashboard(self.engine,self.web,0,bridge=self.bridge,clock=lambda:self.clock)
        self.port=self.remote.server.server_port
        self.assertEqual(self.req("/api/mobile/status",headers=headers)[0],200)
        self.clock+=31*86400
        self.assertEqual(self.req("/api/mobile/status",headers=headers)[0],403)

if __name__=="__main__":
    unittest.main()
