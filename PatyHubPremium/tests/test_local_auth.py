"""Actual loopback HTTP regression tests for opt-in local login."""
import http.client
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest

from patyhub.engine import Engine
from patyhub.server import HubServer
from patyhub.store import Store
from patyhub.local_auth import (
    RECORD_KIND, RECORD_ID, SESSION_TTL, ATTEMPT_WINDOW, ITERATIONS, COOKIE
)

WEB=Path(__file__).resolve().parents[1]/"web"
USER="fixture-owner"
PASSWORD="synthetic password 42"
SECOND="different fixture password"

class LocalLoginTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"db")
        self.engine=Engine(self.store)
        self.clock=1000.0
        self._start()

    def _start(self):
        self.server=HubServer(self.engine,WEB,account_verifier=lambda:True)
        self.server.local_auth.clock=lambda:self.clock
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=4)

    def tearDown(self):
        self._stop()
        self.engine.shutdown()
        self.tmp.cleanup()

    def req(self,path,body=None,*,token=False,cookie=None,headers=None):
        h={}
        if body is not None:
            h.update({"Content-Type":"application/json","Origin":self.server.origin})
        if token:
            h["X-Paty-Token"]=self.server.token
        if cookie:
            h["Cookie"]=cookie
        h.update(headers or {})
        conn=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=8)
        try:
            conn.request("GET" if body is None else "POST",path,json.dumps(body) if body is not None else None,h)
            reply=conn.getresponse()
            raw=reply.read()
            data=json.loads(raw) if "application/json" in reply.getheader("Content-Type","") else raw.decode("utf-8")
            return reply.status,data,reply.getheader("Set-Cookie")
        finally:
            conn.close()

    def setup_login(self,username=USER,password=PASSWORD):
        status,res,cookie=self.req("/api/security/configure",{"action":"setup","username":username,
            "new_password":password,"confirm_password":password},token=True)
        self.assertEqual(status,200,res)
        self.assertTrue(res["enabled"])
        self.assertIn("HttpOnly",cookie)
        self.assertIn("SameSite=Strict",cookie)
        self.assertIn("Path=/",cookie)
        self.assertNotIn("Domain=",cookie)
        self.assertTrue(cookie.startswith(COOKIE+"="))
        return cookie.split(";",1)[0]

    def login(self,user=USER,password=PASSWORD,headers=None):
        status,html,_=self.req("/login")
        self.assertEqual(status,200)
        nonce=re.search(r'name="paty-login-nonce" content="([^"]+)"',html).group(1)
        h={"X-Paty-Login":nonce}
        h.update(headers or {})
        return self.req("/api/security/login",{"username":user,"password":password},headers=h)

    def test_existing_installation_unlocked_by_default(self):
        status,html,_=self.req("/")
        self.assertEqual(status,200)
        self.assertIn(self.server.token,html)
        self.assertNotIn("paty-login-page",html)
        self.assertEqual(self.req("/login")[0],303)
        self.assertEqual(self.req("/api/state",token=True)[0],200)
        self.assertEqual(self.req("/api/state")[0],403)
        status,res,_=self.req("/api/security/settings",token=True)
        self.assertFalse(res["enabled"])
        self.assertEqual(self.req("/api/security/configure",{"action":"setup"})[0],403)
        self.assertEqual(self.req("/security")[0],200)

    def test_setup_and_no_private_asset_leak(self):
        body={"action":"setup","username":USER,"new_password":PASSWORD,"confirm_password":PASSWORD}
        self.assertEqual(self.req("/api/security/configure",body,token=True,headers={"Origin":"https://outside.invalid"})[0],403)
        self.assertEqual(self.req("/api/security/configure",{**body,"confirm_password":"different"},token=True)[0],400)
        cookie=self.setup_login()
        status,html,_=self.req("/")
        self.assertEqual(status,200)
        self.assertIn("paty-login-page",html)
        self.assertNotIn(self.server.token,html)
        self.assertNotIn('name="paty-token"',html)
        self.assertNotIn(self.server.token,self.req("/security")[1])
        for path in ("/index.html","/memory.html","/login"):
            self.assertNotIn(self.server.token,self.req(path)[1])
        for path in ("/api/state","/api/v3","/api/operator/windows","/api/remote/settings",
                     "/api/chat/profile","/api/github-update/state","/api/github-update/remote-state","/api/security/settings",
                     "/app.js","/hub.js","/remote-settings.js","/update.js","/auth-security.js","/manifest.json"):
            status,res,_=self.req(path,token=True)
            self.assertEqual(status,401,path)
            self.assertTrue(res["login_required"],path)
        for path in ("/api/chat/create","/api/operator/start","/api/github-update/install","/api/security/configure"):
            self.assertEqual(self.req(path,{},token=True)[0],401,path)
        self.assertEqual(self.req("/api/state",cookie=cookie)[0],403)
        self.assertEqual(self.req("/api/state",cookie=cookie,token=True)[0],200)
        self.assertIn(self.server.token,self.req("/",cookie=cookie)[1])
        self.assertIn(self.server.token,self.req("/security",cookie=cookie)[1])
        self.assertEqual(self.req("/auth-security.js",cookie=cookie)[0],200)
        self.assertEqual(self.req("/api/security/settings",cookie=cookie,token=True)[1]["username"],USER)
        # Existing first-party origin and Host restrictions remain.
        self.assertEqual(self.req("/api/state",token=True,cookie=cookie,headers={"Host":"outside.invalid"})[0],403)
        self.assertEqual(self.req("/api/state",token=True,cookie=cookie,headers={"Origin":"https://outside.invalid"})[0],403)
        self.assertEqual(self.req("/auth.css")[0],200)
        self.assertEqual(self.req("/auth-login.js")[0],200)
        credentials=self.store.get(RECORD_KIND,RECORD_ID)
        self.assertNotIn(PASSWORD,json.dumps(credentials))
        self.assertEqual(credentials["algorithm"],"pbkdf2-sha256")
        self.assertEqual(credentials["iterations"],ITERATIONS)
        self.assertTrue(credentials["salt"])
        self.assertTrue(credentials["digest"])

    def test_login_nonce_origin_rate_and_logout(self):
        cookie=self.setup_login()
        self.assertEqual(self.login(headers={"X-Paty-Login":"incorrect"})[0],401)
        self.assertEqual(self.login(headers={"Origin":"https://outside.invalid"})[0],403)
        for i in range(5):
            self.assertEqual(self.login(password="wrong fixture")[0],401)
        self.assertEqual(self.login()[0],429)
        self.clock+=ATTEMPT_WINDOW+1
        status,res,set_cookie=self.login()
        self.assertEqual(status,200,res)
        second=set_cookie.split(";",1)[0]
        self.assertNotEqual(cookie,second)
        self.assertEqual(self.req("/api/state",cookie=second,token=True)[0],200)
        status,res,expired=self.req("/api/security/logout",{},cookie=second,token=True)
        self.assertEqual(status,200,res)
        self.assertIn("Max-Age=0",expired)
        self.assertEqual(self.req("/api/state",cookie=second,token=True)[0],401)
        # Other logged-in clients and jobs are unaffected by a logout.
        self.assertEqual(self.req("/api/state",cookie=cookie,token=True)[0],200)

    def test_current_password_required_for_change_disable_and_revocation(self):
        cookie=self.setup_login()
        old=self.store.get(RECORD_KIND,RECORD_ID)
        change={"action":"change","username":USER+"-new","new_password":SECOND,"confirm_password":SECOND}
        self.assertEqual(self.req("/api/security/configure",{**change,"current_password":"incorrect"},token=True,cookie=cookie)[0],400)
        self.assertEqual(self.req("/api/security/configure",{"action":"disable","current_password":"incorrect"},token=True,cookie=cookie)[0],400)
        status,res,set_cookie=self.req("/api/security/configure",{**change,"current_password":PASSWORD},token=True,cookie=cookie)
        self.assertEqual(status,200,res)
        fresh=set_cookie.split(";",1)[0]
        self.assertEqual(self.req("/api/state",token=True,cookie=cookie)[0],401)
        self.assertEqual(self.req("/api/state",token=True,cookie=fresh)[0],200)
        self.assertNotEqual(self.store.get(RECORD_KIND,RECORD_ID)["salt"],old["salt"])
        self.assertEqual(self.login(password=PASSWORD)[0],401)
        self.assertEqual(self.login(user=USER+"-new",password=SECOND)[0],200)
        status,res,expired=self.req("/api/security/configure",{"action":"disable","current_password":SECOND},token=True,cookie=fresh)
        self.assertEqual(status,200,res)
        self.assertFalse(res["enabled"])
        self.assertIn("Max-Age=0",expired)
        self.assertEqual(self.store.get(RECORD_KIND,RECORD_ID)["digest"],"")
        self.assertEqual(self.req("/api/state",token=True)[0],200)

    def test_session_expires_restart_and_internal_readiness_not_bypass(self):
        cookie=self.setup_login()
        self.clock+=SESSION_TTL+1
        self.assertEqual(self.req("/api/state",token=True,cookie=cookie)[0],401)
        with self.server.local_auth.readiness_cookie() as probe_cookie:
            self.assertEqual(self.req("/api/state",token=True,cookie=probe_cookie)[0],200)
            self.assertIn(self.server.token,self.req("/",cookie=probe_cookie)[1])
        self.assertEqual(self.req("/api/state",token=True,cookie=probe_cookie)[0],401)
        status,res,set_cookie=self.login()
        self.assertEqual(status,200,res)
        cookie=set_cookie.split(";",1)[0]
        self._stop()
        self._start()
        self.assertEqual(self.req("/api/state",token=True,cookie=cookie)[0],401)
        self.assertIn("paty-login-page",self.req("/")[1])
        self.assertEqual(self.login()[0],200)

    def test_password_has_no_artificial_character_limit_or_composition_rule(self):
        empty={"action":"setup","username":USER,"new_password":"","confirm_password":""}
        self.assertEqual(self.req("/api/security/configure",empty,token=True)[0],400)
        malformed={**empty,"new_password":"\ud800","confirm_password":"\ud800"}
        self.assertEqual(self.req("/api/security/configure",malformed,token=True)[0],400)
        # A one-character Unicode password is accepted unchanged, then a
        # very long password beyond both old char and 8 KiB HTTP limits.
        cookie=self.setup_login(password="ç")
        self.assertEqual(self.login(password="ç")[0],200)
        long_password="  "+("Aa!\"&🙂é?#"*800)+"  "
        self.assertGreater(len(long_password.encode("utf-8")),8192)
        change={"action":"change","username":USER,"current_password":"ç",
                "new_password":long_password,"confirm_password":long_password}
        status,res,set_cookie=self.req("/api/security/configure",change,token=True,cookie=cookie)
        self.assertEqual(status,200,res)
        cookie=set_cookie.split(";",1)[0]
        self.assertEqual(self.login(password=long_password.strip())[0],401)
        self.assertEqual(self.login(password=long_password)[0],200)
        # The current-password field supports long values too; spaces alone
        # are deliberately valid and are not normalized or stripped.
        change={**change,"current_password":long_password,"new_password":" ","confirm_password":" "}
        status,res,set_cookie=self.req("/api/security/configure",change,token=True,cookie=cookie)
        self.assertEqual(status,200,res)
        self.assertEqual(self.login(password=" ")[0],200)
        cookie=set_cookie.split(";",1)[0]
        self.assertEqual(self.req("/api/security/configure",{"action":"disable","current_password":" "},token=True,cookie=cookie)[0],200)
        for template in ("auth-login.html","auth-security.html"):
            inputs=re.findall(r'<input type="password"[^>]*>',(WEB/template).read_text(encoding="utf-8"))
            self.assertTrue(inputs)
            self.assertTrue(all("maxlength" not in field and "minlength" not in field for field in inputs))

if __name__=="__main__":
    unittest.main()
