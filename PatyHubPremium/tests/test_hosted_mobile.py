import tempfile, types, unittest, hashlib, io, ssl
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from patyhub.hosted_mobile import HostedMobile, origin, DEFAULT_ORIGIN, RemoteError
from patyhub.store import Store

class Queue:
    def __init__(self):
        self.calls=[];self.jobs=[];self.allowed=True
    def status(self):
        return {"policy":{"enabled":self.allowed,"can_dispatch":self.allowed,"allow_computer":False,"paused":False},"jobs":self.jobs}
    def enqueue(self,d):
        self.calls.append(d)
        job=next((x for x in self.jobs if x["request_id"]==d["request_id"]),None)
        if job:return job
        job={"id":"job-"+str(len(self.calls)),"status":"queued","result":"Resultado","kind":d["kind"],"request_id":d["request_id"]}
        self.jobs.append(job);return job

class HostedTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.store=Store(self.temp.name)
        self.queue=Queue();self.engine=types.SimpleNamespace(store=self.store,autonomy=self.queue,closing=False)
        self.calls=[];self.command=None
        self.mobile=HostedMobile(self.engine,request=self.request,seal=lambda s:"protected:"+s,unseal=lambda s:s.split(":",1)[1],start=False)
    def tearDown(self):
        self.mobile.close();self.temp.cleanup()
    def request(self,url,data):
        self.calls.append((url,data.copy()))
        if data["action"]=="poll":return {"ok":True,"command":self.command}
        return {"ok":True}
    def enable(self):
        return self.mobile.configure({"action":"enable","origin":DEFAULT_ORIGIN,"setup_key":"A"*43,"confirmed":True})
    def test_enrollment_pair_single_scope(self):
        self.assertFalse(self.mobile.settings()["enabled"])
        self.assertTrue(self.enable()["connected"])
        d=self.mobile.configure({"action":"pair"})
        self.assertGreaterEqual(len(d["pairing_code"]),32)
        self.assertEqual(self.calls[-1][1]["digest"],hashlib.sha256(d["pairing_code"].encode()).hexdigest())
        self.assertNotIn("pairing_code",self.mobile.settings())
        self.assertNotIn("setup_key",self.mobile._record())
        self.assertNotIn("device_token",self.mobile.settings())
    def test_queue_and_only_remote_jobs_visible(self):
        self.enable();gen=self.mobile._record()["generation"]
        self.queue.jobs.append({"id":"personal","request_id":"other","kind":"mission","status":"completed","result":"PERSONAL"})
        self.command={"id":"a"*32,"objective":"Faça relatório","kind":"mission","generation":gen}
        self.mobile.tick();self.mobile.tick()
        self.assertEqual(self.queue.calls[0]["request_id"],"hosted_"+"a"*32)
        snap=self.calls[-2][1]["snapshot"]
        self.assertEqual(len(snap["jobs"]),1)
        self.assertNotIn("PERSONAL",str(snap))
        self.assertTrue(self.calls[-1][1]["ack"]["accepted"])
    def test_policy_generation_and_no_extra_fields(self):
        self.enable();gen=self.mobile._record()["generation"]
        self.command={"id":"b"*32,"objective":"Abra navegador","kind":"computer","generation":gen}
        self.mobile.tick();self.assertFalse(self.calls[-1][1]["ack"]["accepted"]);self.assertFalse(self.queue.calls)
        self.command.update(kind="mission",generation="wrong")
        self.mobile.tick();self.assertFalse(self.queue.calls)
        self.command.update(generation=gen,providers=["override"])
        self.mobile.tick();self.assertFalse(self.queue.calls)
    def test_revoke_and_disable_fail_closed(self):
        self.enable();old=self.mobile._record()["generation"]
        self.mobile.configure({"action":"revoke"})
        self.assertNotEqual(old,self.mobile._record()["generation"])
        self.command={"id":"c"*32,"kind":"mission","objective":"Tarefa","generation":old}
        self.mobile.tick();self.assertFalse(self.queue.calls)
        self.mobile.request=lambda *a: (_ for _ in ()).throw(OSError())
        self.mobile.configure({"action":"disable"})
        self.assertFalse(self.mobile.settings()["enabled"])
        self.mobile.tick();self.assertFalse(self.queue.calls)
    def test_origin_and_confirmation(self):
        for u in ["http://patyhub.digital.log.br","https://user@patyhub.digital.log.br","https://patyhub.digital.log.br/path","https://patyhub.digital.log.br:443","https://patyhub.digital.log.br?x=1"]:
            with self.assertRaises(RemoteError):origin(u)
        with self.assertRaises(RemoteError):self.mobile.configure({"action":"enable","setup_key":"A"*43})
        self.assertFalse(self.calls)
    def test_retry_enrollment_keeps_token(self):
        seen=[]
        def fail(url,data):
            seen.append(data)
            raise RemoteError("Offline")
        self.mobile.request=fail
        with self.assertRaises(RemoteError):self.enable()
        self.mobile.request=self.request;self.enable()
        self.assertEqual(seen[0]["device_token"],self.calls[0][1]["device_token"])

    def test_real_request_diagnostics(self):
        for body,code,expected in [(br'{"ok":false,"error":"Chave de instala\u00e7\u00e3o inv\u00e1lida."}',403,"Chave de instalação inválida"),
                                   (b"<html>denied</html>",403,"HTTP 403"),
                                   (b"",302,"redirecionou")]:
            opener=types.SimpleNamespace(open=lambda *a,**k: (_ for _ in ()).throw(HTTPError(DEFAULT_ORIGIN,code,"err",{},io.BytesIO(body))))
            with patch("patyhub.hosted_mobile.build_opener",return_value=opener):
                with self.assertRaisesRegex(RemoteError,expected):self.mobile._request(DEFAULT_ORIGIN,{"action":"test"})
        opener=types.SimpleNamespace(open=lambda *a,**k: (_ for _ in ()).throw(URLError(ssl.SSLCertVerificationError("certificate"))))
        with patch("patyhub.hosted_mobile.build_opener",return_value=opener):
            with self.assertRaisesRegex(RemoteError,"Certificado HTTPS"):self.mobile._request(DEFAULT_ORIGIN,{"action":"test"})
