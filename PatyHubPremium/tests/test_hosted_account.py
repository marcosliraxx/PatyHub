"""First-party account connection; legacy settings and local queue policy retained."""
import io, json, ssl, types, unittest
from urllib.error import HTTPError
from unittest.mock import patch
import test_hosted_mobile as fixtures
from patyhub.hosted_mobile import ACCOUNT_ENDPOINT, DEFAULT_ORIGIN, RemoteError

class AccountTests(unittest.TestCase):
    setUp=fixtures.HostedTests.setUp
    tearDown=fixtures.HostedTests.tearDown
    request=fixtures.HostedTests.request
    enable=fixtures.HostedTests.enable
    def enable_account(self, code="A"*43, **extra):
        return self.mobile.configure({"action":"enable","mode":"account","confirmed":True,"setup_key":code,"device_name":"Escritório",**extra})
    def test_account_identity_verified_only_after_authenticated_response(self):
        identity={"name":"Cliente Teste","email":"test@example.org"}
        def request(url,data):
            self.calls.append((url,data))
            return {"ok":True,"account":identity} if data["action"] in ("activate","poll") else {"ok":True}
        self.mobile.request=request
        state=self.enable_account()
        self.assertTrue(state["account_verified"])
        self.assertEqual(state["account"],identity)
        self.assertNotIn("test@example.org",{k:v for k,v in self.mobile._record().items() if k!="sealed_account"}.values())
        self.mobile.request=lambda *a: (_ for _ in ()).throw(RemoteError("HTTP 406"))
        self.mobile.tick()
        state=self.mobile.settings()
        self.assertFalse(state["account_verified"])
        self.assertFalse(state["connected"])
        self.assertEqual(state["account"],identity)
    def test_enrollment_only_does_not_claim_identity(self):
        def request(url,data):
            if data["action"]=="activate":raise RemoteError("HTTP 406")
            return {"ok":True,"account":{"name":"Fake","email":"f@example.org"}}
        self.mobile.request=request
        with self.assertRaises(RemoteError):self.enable_account()
        state=self.mobile.settings()
        self.assertFalse(state["account_verified"])
        self.assertFalse(state["connected"])
        self.assertIsNone(state["account"])
    def test_missing_identity_cannot_claim_account_login(self):
        state=self.enable_account()
        self.assertTrue(state["connected"])
        self.assertFalse(state["account_verified"])
        self.assertIsNone(state["account"])
    def test_account_identity_removed_on_disconnect(self):
        self.mobile.request=lambda *a: {"ok":True,"account":{"name":"Cliente","email":"x@example.org"}}
        self.enable_account()
        self.assertTrue(self.mobile.settings()["account_verified"])
        state=self.mobile.configure({"action":"disable"})
        self.assertIsNone(state["account"])
        self.assertFalse(state["account_verified"])
    def test_account_uses_fixed_endpoint_and_no_pair(self):
        state=self.enable_account()
        self.assertEqual(state["mode"],"account");self.assertTrue(state["connected"])
        self.assertEqual([u for u,_ in self.calls],[ACCOUNT_ENDPOINT]*2)
        enroll=self.calls[0][1]
        self.assertEqual(set(enroll),{"action","setup_key","device_token","generation","device_name"})
        self.assertEqual(enroll["device_name"],"Escritório")
        self.assertNotIn("setup_key", self.mobile._record())
        self.assertNotIn("device_token",state)
        with self.assertRaisesRegex(RemoteError,"mesma conta"):
            self.mobile.configure({"action":"pair"})
        self.assertEqual(len(self.calls),2)
    def test_account_refuses_custom_origin(self):
        for bad in ("https://example.org","https://patyhub.digital.log.br.evil.test",ACCOUNT_ENDPOINT,"http://patyhub.digital.log.br"):
            with self.assertRaises(RemoteError):self.enable_account(origin=bad)
        self.assertEqual(self.calls,[])
    def test_account_retry_same_token_same_generation(self):
        seen=[]
        def fail(url,data):
            seen.append((url,data))
            raise RemoteError("Offline")
        self.mobile.request=fail
        with self.assertRaises(RemoteError):self.enable_account()
        saved=self.mobile._record()
        self.assertNotIn("A"*43,str(saved))
        self.mobile.request=self.request
        self.enable_account()
        for k in ("device_token","generation"):
            self.assertEqual(seen[0][1][k],self.calls[0][1][k])
    def test_account_retry_new_code_does_not_reuse_pending_token(self):
        seen=[]
        def fail(url,data):
            seen.append(data)
            raise RemoteError("Offline")
        self.mobile.request=fail
        for code in ("A"*43,"B"*43):
            with self.assertRaises(RemoteError):self.enable_account(code)
        self.assertNotEqual(seen[0]["device_token"],seen[1]["device_token"])
    def test_account_retry_activation_after_enrollment(self):
        seen=[]
        def fail_activation(url,data):
            seen.append((url,data))
            if data["action"]=="activate":raise RemoteError("Offline")
            return {"ok":True}
        self.mobile.request=fail_activation
        with self.assertRaises(RemoteError):self.enable_account()
        self.assertEqual([data["action"] for _,data in seen],["enroll","activate"])
        self.mobile.request=self.request
        self.enable_account()
        self.assertEqual([data["action"] for _,data in self.calls],["activate"])
        self.assertEqual(seen[-1][1]["device_token"],self.calls[0][1]["device_token"])
    def test_account_queue_and_local_permissions(self):
        self.enable_account();gen=self.mobile._record()["generation"]
        self.command={"id":"c"*32,"kind":"computer","objective":"Abra navegador","generation":gen}
        self.mobile.tick();self.assertFalse(self.calls[-1][1]["ack"]["accepted"])
        self.command.update(kind="mission")
        self.mobile.tick();self.assertTrue(self.calls[-1][1]["ack"]["accepted"])
        self.assertTrue(self.queue.calls)
        self.assertTrue(all(u==ACCOUNT_ENDPOINT for u,_ in self.calls))
        self.mobile.configure({"action":"disable"})
        self.assertFalse(self.mobile.settings()["enabled"])
        self.assertFalse(self.mobile.settings()["configured"])
        self.assertEqual(self.calls[-1][1]["action"],"disable")
        count=len(self.calls);self.mobile.tick();self.assertEqual(len(self.calls),count)
    def test_account_disconnect_offline_fails_closed_and_explains(self):
        self.enable_account()
        self.mobile.request=lambda *args: (_ for _ in ()).throw(RemoteError("Offline"))
        result=self.mobile.configure({"action":"disable"})
        self.assertFalse(result["enabled"])
        self.assertFalse(result["configured"])
        self.assertIn("portal não confirmou",result["message"])
        self.mobile.tick()
        self.assertFalse(self.queue.calls)
    def test_account_cannot_switch_active_mode(self):
        self.enable_account()
        with self.assertRaises(RemoteError):self.enable()
        self.assertTrue(self.mobile.settings()["connected"])
        self.assertTrue(all(u==ACCOUNT_ENDPOINT for u,_ in self.calls))
    def test_new_account_generation_does_not_alias_old_local_job(self):
        self.enable_account()
        first_gen=self.mobile._record()["generation"]
        rid="e"*32
        self.command={"id":rid,"kind":"mission","objective":"Mesmo pedido","generation":first_gen}
        self.mobile.tick();self.mobile.tick()
        self.assertEqual(len(self.queue.jobs),1)
        first_id=self.queue.jobs[0]["id"]
        self.queue.jobs[0]["result"]="PRIVATE-OLD-ACCOUNT"
        self.assertEqual(self.queue.calls[0]["request_id"],"hosted_account_"+first_gen+"_"+rid)
        self.assertLessEqual(len(self.queue.calls[0]["request_id"]),96)
        self.mobile.configure({"action":"disable"})
        self.enable_account("B"*43)
        second_gen=self.mobile._record()["generation"]
        self.assertNotEqual(first_gen,second_gen)
        self.command["generation"]=second_gen
        self.mobile.tick();self.mobile.tick()
        self.assertEqual(len(self.queue.jobs),2)
        self.assertNotEqual(first_id,self.mobile._record()["jobs"][rid])
        snapshot=self.calls[-2][1]["snapshot"]
        self.assertEqual(len(snapshot["jobs"]),1)
        self.assertNotIn("PRIVATE-OLD-ACCOUNT",str(snapshot))
    def test_account_real_request_pinned_endpoint(self):
        response=types.SimpleNamespace(read=lambda n:b'{"ok":true}')
        class Context:
            def __enter__(self):return response
            def __exit__(self,*a):pass
        calls=[]
        opener=types.SimpleNamespace(open=lambda req,timeout:(calls.append(req),Context())[1])
        with patch("patyhub.hosted_mobile.build_opener",return_value=opener):
            self.mobile._request(ACCOUNT_ENDPOINT,{"action":"test"})
        self.assertEqual(calls[0].full_url,ACCOUNT_ENDPOINT)
        self.assertEqual(json.loads(calls[0].data),{"action":"test"})
