"""Browser device grant, binding, WAF denial and mandatory license tests."""
import base64,hashlib,io,json,tempfile,time,types,unittest
from unittest.mock import patch
from urllib.error import HTTPError
from pathlib import Path
from patyhub.account_enrollment import handle
from patyhub.hosted_mobile import HostedMobile,RemoteError,NATIVE_AUTHORIZATION,NATIVE_TOKEN,NATIVE_VERIFICATION,ACCOUNT_ENDPOINT,NATIVE_UA
from patyhub.store import Store

EMAIL="native@example.invalid"
ACCOUNT={"id":11,"name":"QA","email":EMAIL}
OTHER={"id":12,"name":"Outro","email":"second@example.invalid"}
PUBLIC=NATIVE_VERIFICATION+"c"*32
CODE="A"*43
BEARER="B"*43

class NativeFixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(self.tmp.name)
        self.engine=types.SimpleNamespace(store=self.store,account_access_required=True)
        self.oauth=[];self.api=[];self.approved=False;self.portal_defaults=False;self.identity=ACCOUNT
        self.mobile=self.make(self.engine)
    def tearDown(self):self.mobile.close();self.tmp.cleanup()
    def make(self,engine,start=False):
        return HostedMobile(engine,request=self.request,oauth_request=self.oauth_request,start=False,
            seal=lambda s:"sealed:"+s,unseal=lambda s:s.split(":",1)[1])
    def oauth_request(self,url,p):
        self.oauth.append((url,p.copy()))
        if url==NATIVE_AUTHORIZATION:
            return {"ok":True,"device_code":CODE,"verification_uri_complete":PUBLIC,"expires_in":600,"interval":5}
        if not self.approved:return {"ok":False,"error":"authorization_pending","interval":5}
        return {"ok":True,"device_id":7,"account":self.identity,"access_token":BEARER,"token_type":"Bearer",**({"portal_defaults":True} if self.portal_defaults else {})}
    def request(self,url,p):
        self.api.append((url,p.copy()))
        return {"ok":True,"licensed":True,"account":self.identity,"command":None}
    def start(self):
        return self.mobile.start_browser_enrollment(EMAIL,"PC Teste",confirmed=True)
    def ready_poll(self):
        rec=self.mobile._record();p=self.mobile._browser_pending(rec);p["next_poll"]=0;self.mobile._save_browser(rec,p)
        return self.mobile.poll_browser_enrollment()
    def link(self):
        self.start();self.approved=True;return self.ready_poll()
    def test_authorization_verifier_and_public_url_only(self):
        start=self.start()
        self.assertEqual(start["verification_url"],PUBLIC)
        self.assertNotIn(CODE,str(start));self.assertFalse(self.mobile.access_verified())
        self.assertEqual(self.oauth[0][0],NATIVE_AUTHORIZATION)
        self.assertNotIn("password",self.oauth[0][1])
        self.assertNotIn("device_token",self.oauth[0][1])
        self.assertEqual(self.oauth[0][1]["code_challenge_method"],"S256")
        immediate=self.mobile.poll_browser_enrollment()
        self.assertTrue(immediate["pending"]);self.assertEqual(len(self.oauth),1)
        pending=self.ready_poll();self.assertTrue(pending["pending"]);self.assertFalse(self.mobile.access_verified())
        self.assertEqual(self.api,[])
        exchanged=self.oauth[-1][1]
        computed=base64.urlsafe_b64encode(hashlib.sha256(exchanged["code_verifier"].encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(computed,self.oauth[0][1]["code_challenge"])
        for secret in ("device_code","code_verifier"):
            self.assertNotIn(exchanged[secret],str(self.mobile.settings()))
        self.approved=True;result=self.ready_poll()
        self.assertTrue(result["account_verified"] and result["licensed"] and self.mobile.access_verified())
        self.assertEqual(self.api[-1][0],ACCOUNT_ENDPOINT)
        self.assertEqual(self.api[-1][1]["action"],"activate")
        self.assertFalse(self.mobile._record()["browser_authorization"])
        self.assertEqual(self.mobile.settings()["account"],ACCOUNT)
        self.assertEqual(self.api[-1][1]["device_token"],BEARER)
        self.assertNotIn("device_token",exchanged)
        self.assertNotIn(BEARER,str(self.mobile.settings()))

    def test_informed_default_portal_scope_and_revocations(self):
        self.portal_defaults=True
        self.link();state=self.mobile.settings();rec=self.mobile._record()
        self.assertTrue(state["remote_chat"] and state["sync_history"] and state["remote_settings_saved"] and state["remote_update_saved"])
        self.assertTrue(all(rec[k]==rec["generation"] for k in ("chat_generation","settings_generation","update_generation")))
        self.assertFalse(state["raw_screen"])
        self.mobile.configure({"action":"remote_chat","enabled":False})
        self.mobile.configure({"action":"remote_settings","enabled":False})
        self.mobile.configure({"action":"remote_update","enabled":False})
        self.mobile.configure({"action":"disable"})
        self.start();self.ready_poll()
        state=self.mobile.settings()
        self.assertFalse(state["sync_history"] or state["remote_settings_saved"] or state["remote_update_saved"])
        with self.assertRaises(RemoteError):self.mobile.configure({"action":"remote_defaults"})
        self.mobile.configure({"action":"remote_defaults","confirmed":True})
        self.assertTrue(self.mobile.settings()["sync_history"])
    def test_account_profile_reads_and_name_only_save(self):
        self.link()
        def request(url,p):
            self.api.append((url,p.copy()))
            if p["action"]=="account_profile_save":self.identity={**self.identity,"name":p["name"]}
            return {"ok":True,"licensed":True,"account":self.identity,"plan_details":{"active":True,"name":"Profissional","description":"Plano QA","price_cents":10000}}
        self.mobile.request=request
        result=self.mobile.configure({"action":"account_profile"})
        self.assertEqual(result["account"]["id"],ACCOUNT["id"]);self.assertEqual(result["plan_details"]["price_cents"],10000)
        self.assertEqual(self.api[-1][1]["generation"],self.mobile._record()["generation"])
        with self.assertRaises(RemoteError):self.mobile.configure({"action":"account_profile_save","name":"Novo","email":"outro@example.invalid"})
        result=self.mobile.configure({"action":"account_profile_save","name":"Novo Nome"})
        self.assertEqual(result["account"]["name"],"Novo Nome");self.assertEqual(self.mobile.settings()["account"]["name"],"Novo Nome")
        self.identity=OTHER
        with self.assertRaises(RemoteError):self.mobile.configure({"action":"account_profile"})
        self.assertEqual(self.mobile.settings()["account"]["id"],ACCOUNT["id"])

    def test_scoped_account_avatar_change(self):
        self.link()
        avatar="data:image/jpeg;base64,/9j/2Q=="
        def request(url,p):
            self.api.append((url,p.copy()))
            extra={}
            if p["action"]=="account_avatar_upload":
                self.assertEqual(p["avatar"],avatar)
                self.identity={**self.identity,"avatar":avatar};extra={"avatar_changed":True}
            if p["action"]=="account_avatar_remove":
                self.identity={k:v for k,v in self.identity.items() if k!="avatar"};extra={"avatar_removed":True}
            return {"ok":True,"licensed":True,"account":self.identity,**extra}
        self.mobile.request=request
        for bad in ("https://evil.example/avatar","data:image/svg+xml;base64,AAAA","data:image/jpeg;base64,AAAA"):
            with self.assertRaises(RemoteError):self.mobile.configure({"action":"account_avatar_upload","avatar":bad})
        with self.assertRaises(RemoteError):self.mobile.configure({"action":"account_avatar_upload","avatar":avatar,"id":13})
        result=self.mobile.configure({"action":"account_avatar_upload","avatar":avatar})
        self.assertEqual(result["account"]["avatar"],avatar)
        self.assertEqual(self.mobile.settings()["account"]["avatar"],avatar)
        self.assertEqual(self.api[-1][1]["generation"],self.mobile._record()["generation"])
        result=self.mobile.configure({"action":"account_avatar_remove"})
        self.assertNotIn("avatar",result["account"])
        self.assertNotIn("avatar",self.mobile.settings()["account"])

    def test_bad_verification_url_never_opened_or_saved(self):
        for url in ("https://other.example.invalid/","https://patyhub.digital.log.br/?view=native_authorize&request="+CODE,
                    PUBLIC+"&token=bad"):
            self.mobile.oauth_request=lambda *_:{"ok":True,"device_code":CODE,"verification_uri_complete":url,"expires_in":600,"interval":5}
            with self.assertRaises(RemoteError):self.start()
            self.assertFalse(self.mobile.settings()["pending_authorization"])
    def test_infrastructure_406_no_other_transport(self):
        def fail(*_):raise RemoteError("Servidor retornou HTTP 406")
        self.mobile.oauth_request=fail
        with self.assertRaisesRegex(RemoteError,"406"):self.start()
        self.assertEqual(self.api,[])
        self.mobile.oauth_request=self.oauth_request;self.start()
        self.mobile.oauth_request=fail
        with self.assertRaisesRegex(RemoteError,"406"):self.ready_poll()
        self.assertFalse(self.mobile.access_verified());self.assertEqual(self.api,[])
        self.mobile.oauth_request=self.oauth_request;self.approved=True;self.mobile.request=fail
        with self.assertRaisesRegex(RemoteError,"406"):self.ready_poll()
        self.assertFalse(self.mobile.access_verified())
        self.assertTrue(self.mobile.settings()["pending_authorization"])
    def test_only_genuine_license_confirmation_unlocks(self):
        self.start();self.approved=True
        for response in ({"ok":True,"account":ACCOUNT},{"ok":True,"licensed":True,"account":{"name":"QA","email":EMAIL}}):
            self.mobile.request=lambda *_:response
            with self.assertRaisesRegex(RemoteError,"licença"):self.ready_poll()
            self.assertFalse(self.mobile.access_verified())
            self.assertFalse(self.mobile.settings()["configured"])
    def test_stable_binding_preserves_profile_after_disconnect(self):
        self.link()
        saved=self.mobile._record()["bound_account"]
        self.mobile.configure({"action":"disable"})
        self.assertFalse(self.mobile.access_verified())
        self.assertEqual(self.mobile._record()["bound_account"],saved)
        self.identity=OTHER
        self.mobile.start_browser_enrollment(OTHER["email"],"Outro PC",confirmed=True)
        self.approved=True
        before=len(self.api)
        with self.assertRaisesRegex(RemoteError,"mesma conta"):self.ready_poll()
        self.assertFalse(self.mobile.access_verified());self.assertEqual(len(self.api),before)
        self.assertEqual(self.mobile._record()["bound_account"],saved)
    def test_identity_verified_on_reopen_before_snapshot(self):
        self.link()
        # New process cannot trust cached identity without a fresh server response.
        self.mobile.close();self.mobile=self.make(self.engine)
        self.engine.autonomy=types.SimpleNamespace(status=lambda:{"policy":{},"jobs":[]})
        self.assertFalse(self.mobile.access_verified())
        self.assertIsNone(self.mobile.settings()["account"])
        self.api.clear();self.mobile.tick()
        self.assertEqual([d["action"] for _,d in self.api],["verify","poll"])
        self.assertTrue(self.mobile.access_verified())
        self.mobile.request=lambda *_: (_ for _ in ()).throw(RemoteError("Servidor 406"))
        self.mobile.tick()
        self.assertFalse(self.mobile.access_verified())
    def test_legacy_relay_never_runs_under_gate(self):
        rec=self.mobile._record();rec.update(enabled=True,mode="legacy",sealed=self.mobile.seal("L"*43),generation="f"*32)
        self.mobile._write(rec);self.mobile.tick();self.assertEqual(self.api,[])
        with self.assertRaisesRegex(RemoteError,"portal"):self.mobile.configure({"action":"enable","confirmed":True,"mode":"legacy"})
    def test_expired_or_denied_grant_does_not_unlock(self):
        self.start()
        self.mobile.oauth_request=lambda *_:{"ok":False,"error":"access_denied"}
        response=self.ready_poll()
        self.assertFalse(response["ok"]);self.assertFalse(response["pending"]);self.assertFalse(self.mobile.access_verified())
        self.assertFalse(self.mobile.settings()["pending_authorization"])
    def test_exact_https_form_transport_truthful_native_user_agent(self):
        seen=[]
        def opener(req,timeout):
            seen.append(req)
            raise HTTPError(req.full_url,406,"blocked",{},io.BytesIO(b""))
        with patch("patyhub.hosted_mobile.build_opener",return_value=types.SimpleNamespace(open=opener)):
            with self.assertRaisesRegex(RemoteError,"406"):
                self.mobile._oauth_request(NATIVE_TOKEN,{"device_code":CODE,"grant_type":"fixture"})
        req=seen[0]
        self.assertEqual(req.full_url,NATIVE_TOKEN)
        self.assertEqual(req.get_header("User-agent"),NATIVE_UA)
        self.assertEqual(req.get_header("Content-type"),"application/x-www-form-urlencoded")
        self.assertNotIn(CODE,req.full_url)
        with self.assertRaises(RemoteError):self.mobile._oauth_request("https://other.invalid/token",{})
    def test_uniform_bearer_json_transport_has_no_secret_in_body_or_url(self):
        seen=[]
        def opener(req,timeout):
            seen.append(req)
            raise HTTPError(req.full_url,406,"blocked",{},io.BytesIO(b""))
        with patch("patyhub.hosted_mobile.build_opener",return_value=types.SimpleNamespace(open=opener)):
            with self.assertRaisesRegex(RemoteError,"406"):
                self.mobile._request(ACCOUNT_ENDPOINT,{"action":"verify","device_token":BEARER,"generation":"e"*32})
        self.assertEqual(len(seen),1)
        req=seen[0]
        self.assertEqual(req.get_header("Authorization"),"Bearer "+BEARER)
        self.assertNotIn(BEARER,req.full_url)
        self.assertNotIn(BEARER.encode(),req.data)
        self.assertNotIn("device_token",json.loads(req.data))
    def test_installer_entrypoint_authorization_only(self):
        def run(mode,data):
            return handle(mode,io.BytesIO(json.dumps(data).encode()),directory=self.tmp.name,mobile_factory=self.make)
        result=run("status",{});self.assertTrue(result["ok"]);self.assertFalse(result["verified"])
        self.assertFalse(run("start",{"email":EMAIL,"device_name":"PC","confirmed":False})["ok"])
        self.assertFalse(run("start",{"email":EMAIL,"device_name":"PC","confirmed":True,"password":"no"})["ok"])
        receipt=run("start",{"email":EMAIL,"device_name":"PC","confirmed":True})
        self.assertEqual(receipt["verification_url"],PUBLIC);self.assertNotIn(CODE,str(receipt))
        self.approved=True
        rec=self.mobile._record();p=self.mobile._browser_pending(rec);p["next_poll"]=0;self.mobile._save_browser(rec,p)
        linked=run("poll",{});self.assertTrue(linked["licensed"] and linked["account_verified"])
        confirmed=run("status",{});self.assertTrue(confirmed["verified"])
    def test_existing_binding_cannot_be_bypassed_with_legacy_activation(self):
        with self.assertRaises(RemoteError):self.mobile.configure({"action":"enable","mode":"account","setup_key":"x"*43,"confirmed":True})
        self.assertFalse(self.mobile.access_verified());self.assertEqual(self.api,[])

if __name__=="__main__":unittest.main()
