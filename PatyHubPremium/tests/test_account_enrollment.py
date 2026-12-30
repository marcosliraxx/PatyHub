"""Installer credential exchange, no live requests or real passwords."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import types
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from patyhub.account_enrollment import handle
from patyhub.hosted_mobile import ACCOUNT_ENDPOINT, DEFAULT_ORIGIN, HostedMobile, RemoteError, safe_account
from patyhub.store import InstanceLock, Store

FAKE_PASSWORD="fixture-secret-never-persist"
EMAIL="fixture@example.invalid"
IDENTITY={"name":"Cliente Fixture","email":EMAIL}
JPEG_BYTES=b"\xff\xd8\xff"+b"fixture-image"+b"\xff\xd9"
AVATAR="data:image/jpeg;base64,"+base64.b64encode(JPEG_BYTES).decode("ascii")

class InstallerAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name);self.calls=[]
        self.engine=types.SimpleNamespace(store=self.store)
        self.mobile=self.make_mobile(self.engine,start=False)
    def tearDown(self):
        self.mobile.close();self.tmp.cleanup()
    def make_mobile(self,engine,start=False):
        # Store values are deliberately visible in this deterministic fixture.
        # Windows uses real current-user DPAPI, not this test encoding.
        return HostedMobile(engine,request=self.request,start=start,seal=lambda s:"protected:"+s,unseal=lambda s:s.split(":",1)[1])
    def request(self,url,data):
        self.calls.append((url,data.copy()))
        if data["action"]=="enroll_account":
            return {"ok":True,"device_id":7}
        return {"ok":True,"account":IDENTITY}
    def enroll(self):
        return self.mobile.enroll_account(EMAIL,FAKE_PASSWORD,"Escritório")
    def assert_no_password_saved(self):
        self.assertNotIn(FAKE_PASSWORD,str(self.mobile._record()))
        self.assertNotIn(FAKE_PASSWORD,str(self.mobile.settings()))
        # SQLite DB and WAL should not contain clear password bytes either.
        for f in Path(self.tmp.name).glob("patyhub.sqlite3*"):
            self.assertNotIn(FAKE_PASSWORD.encode(),f.read_bytes())
    def test_explicit_login_binds_pc_and_never_saves_password(self):
        state=self.enroll()
        self.assertEqual(state["device_name"],"Escritório")
        self.assertTrue(state["account_verified"] and state["enabled"] and state["connected"])
        self.assertEqual(state["account"],IDENTITY)
        self.assertEqual([u for u,_ in self.calls],[ACCOUNT_ENDPOINT,ACCOUNT_ENDPOINT])
        d=self.calls[0][1];self.assertEqual(d["email"],EMAIL);self.assertEqual(d["password"],FAKE_PASSWORD)
        self.assertEqual(d["device_token"],self.calls[1][1]["device_token"])
        self.assertEqual(d["generation"],self.calls[1][1]["generation"])
        self.assertNotIn("password",self.calls[1][1]);self.assert_no_password_saved()
        self.assertEqual(self.mobile._record()["sealed_account"],"protected:"+json.dumps(IDENTITY,ensure_ascii=False))
        self.assertFalse(self.mobile._record()["pending_login_token"])
    def test_same_account_retry_after_lost_406_response_reuses_token(self):
        seen=[]
        def fail(url,data):
            seen.append(data.copy())
            raise RemoteError("Servidor retornou HTTP 406.")
        self.mobile.request=fail
        with self.assertRaisesRegex(RemoteError,"HTTP 406"):self.enroll()
        self.assertFalse(self.mobile.settings()["configured"])
        self.assertFalse(self.mobile.settings()["account_verified"])
        self.assert_no_password_saved()
        self.mobile.request=self.request
        self.enroll()
        for field in ("device_token","generation"):
            self.assertEqual(seen[0][field],self.calls[0][1][field])
    def test_lost_activation_response_is_not_reported_as_login(self):
        seen=[]
        def fail(url,data):
            seen.append(data.copy())
            if data["action"]=="activate":raise RemoteError("Offline")
            return {"ok":True,"device_id":7}
        self.mobile.request=fail
        with self.assertRaises(RemoteError):self.enroll()
        self.assertFalse(self.mobile.settings()["configured"])
        self.assertIsNone(self.mobile.settings()["account"])
        self.mobile.request=self.request
        self.enroll()
        self.assertEqual(seen[-1]["device_token"],self.calls[-1][1]["device_token"])
        self.assertEqual(seen[-1]["generation"],self.calls[-1][1]["generation"])
    def test_wrong_or_absent_authenticated_identity_never_activates_local(self):
        for bad in ({},{"name":"Other","email":"other@example.invalid"}):
            self.mobile.request=lambda _,d: {"ok":True,"device_id":7} if d["action"]=="enroll_account" else {"ok":True,"account":bad}
            with self.assertRaisesRegex(RemoteError,"identidade"):self.enroll()
            self.assertFalse(self.mobile.settings()["enabled"])
            self.assertIsNone(self.mobile.settings()["account"])
        self.assert_no_password_saved()
    def test_different_pending_account_and_nickname_rotate_retry_token(self):
        seen=[]
        def fail(_,d):seen.append(d.copy());raise RemoteError("Offline")
        self.mobile.request=fail
        for email,name in ((EMAIL,"PC 1"),(EMAIL,"PC 2"),("other@example.invalid","PC 2")):
            with self.assertRaises(RemoteError):self.mobile.enroll_account(email,FAKE_PASSWORD,name)
        self.assertEqual(len({x["device_token"] for x in seen}),3)
    def test_existing_link_preserved(self):
        self.enroll();saved=self.mobile._record()
        with self.assertRaisesRegex(RemoteError,"Já existe"):self.mobile.enroll_account("other@example.invalid",FAKE_PASSWORD,"PC 2")
        self.assertEqual(self.mobile._record(),saved)
        self.assertEqual(len(self.calls),2)
    def test_password_request_fixed_origin_no_redirect(self):
        with self.assertRaisesRegex(RemoteError,"Servidor de conta inválido"):
            self.mobile._request("https://other.example.invalid",{"action":"enroll_account","password":FAKE_PASSWORD})
        opener=types.SimpleNamespace(open=lambda *a,**k: (_ for _ in ()).throw(HTTPError(DEFAULT_ORIGIN,302,"redirection",{},io.BytesIO(b""))))
        with patch("patyhub.hosted_mobile.build_opener",return_value=opener) as mock:
            with self.assertRaisesRegex(RemoteError,"redirecionou"):
                self.mobile._request(ACCOUNT_ENDPOINT,{"action":"enroll_account","password":FAKE_PASSWORD})
            self.assertEqual(len(mock.call_args.args),2)
            self.assertEqual(mock.call_args.args[1].proxies,{})
    def test_avatar_inline_bounded_and_cached_only_if_same_digest(self):
        self.mobile.request=lambda _,d: {"ok":True,"device_id":7} if d["action"]=="enroll_account" else {"ok":True,"account":{**IDENTITY,"avatar":AVATAR}}
        self.assertEqual(self.enroll()["account"]["avatar"],AVATAR)
        rec=self.mobile._record();digest=hashlib.sha256(JPEG_BYTES).hexdigest()
        self.mobile.request=self.request
        self.mobile._call(rec,"poll",generation=rec["generation"],snapshot={})
        self.assertEqual(self.calls[-1][1]["avatar_etag"],digest)
        self.mobile._account_from_response(rec,{"ok":True,"account":{**IDENTITY,"avatar_same":digest}})
        self.assertEqual(self.mobile.settings()["account"]["avatar"],AVATAR)
        self.mobile._account_from_response(rec,{"ok":True,"account":IDENTITY})
        self.assertNotIn("avatar",self.mobile.settings()["account"])
        for bad in ("https://other.example/avatar.png","data:image/svg+xml;base64,PHN2Zz4=","data:image/jpeg;base64,invalid##","data:image/jpeg;base64,"+"A"*180000):
            self.assertNotIn("avatar",safe_account({**IDENTITY,"avatar":bad}))
    def test_anonymous_input_entrypoint_confirmed_only_and_does_not_echo(self):
        def run(data,mode="link"):
            return handle(mode,io.BytesIO(json.dumps(data).encode()),directory=self.tmp.name,mobile_factory=self.make_mobile)
        self.assertEqual(run({},"status"),{"ok":True,"existing":False})
        data={"email":EMAIL,"password":FAKE_PASSWORD,"device_name":"Casa","confirmed":False}
        self.assertFalse(run(data)["ok"]);self.assertEqual(self.calls,[])
        data["confirmed"]=True
        receipt=run(data)
        self.assertTrue(receipt["ok"]);self.assertNotIn(FAKE_PASSWORD,str(receipt))
        self.assertEqual(run({},"status"),{"ok":True,"existing":True})
        self.assert_no_password_saved()
    def test_status_respects_running_central_lock(self):
        lock=InstanceLock(self.tmp.name)
        try:
            self.assertFalse(handle("status",io.BytesIO(b""),directory=self.tmp.name,mobile_factory=self.make_mobile)["ok"])
        finally:lock.close()
    def test_installer_uses_no_password_argument_and_preserves_offline(self):
        source=(Path(__file__).resolve().parents[1]/"Instalador.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("-E -s -X utf8 -m patyhub.account_enrollment link",source)
        self.assertIn(".StandardInput.BaseStream.Write($bytes",source)
        self.assertIn("$secret.UseSystemPasswordChar=$true",source)
        self.assertIn("$secret.Clear()",source)
        self.assertIn("Continuar localmente",source)
        self.assertIn("Connect-PatyHubAccount $venv",source)
        self.assertIn("Associação PatyHub existente preservada",source)
        self.assertIn("$info.Arguments='-E -s -X utf8 -m patyhub.account_enrollment link'",source)

if __name__=="__main__":unittest.main()
