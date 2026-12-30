"""One-shot image consent, exact payloads and strict local/cloud boundaries."""
import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zlib

from patyhub.engine import Engine
from patyhub.providers import ProviderError
from patyhub.store import Store
from patyhub.vision import VisionService,VisionError,sanitize_png,_png_chunk

SIGNATURE=b"\x89PNG\r\n\x1a\n"

def png(width=3,height=2,metadata=True):
    raster=b"".join(b"\0"+b"\x11\x22\x33"*width for _ in range(height))
    return (SIGNATURE+_png_chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))
            +(_png_chunk(b"tEXt",b"Comment\0Private metadata") if metadata else b"")
            +_png_chunk(b"IDAT",zlib.compress(raster))+_png_chunk(b"IEND",b""))

def encode(raw):return base64.b64encode(raw).decode()

class TestVision(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=Engine(Store(Path(self.tmp.name)/"profile"))
        self.requests=[];self.ollama_caps=["completion","vision"]
        self.tags={"models":[{"name":"fixture-vision:latest","size":12345}]}
        def read(req,timeout,cancel):
            body=json.loads(req.data) if req.data else None
            self.requests.append((req.full_url,body,dict(req.header_items())))
            if req.full_url.endswith("/api/tags"):return self.tags
            if req.full_url.endswith("/api/show"):return {"capabilities":self.ollama_caps}
            if req.full_url.endswith("/api/chat"):return {"done":True,"message":{"content":"Interpretação local fixture."}}
            if req.full_url.endswith(":generateContent"):return {"candidates":[{"content":{"parts":[{"text":"Interpretação Gemini fixture."}]}}]}
            if req.full_url.endswith("/messages"):return {"content":[{"type":"text","text":"Interpretação Anthropic fixture."}]}
            return {"choices":[{"message":{"content":"Interpretação OpenAI fixture."}}]}
        self.vision=VisionService(self.engine,read)
        self.raw=png();self.image=encode(self.raw)
        self.digest=hashlib.sha256(self.raw).hexdigest()

    def tearDown(self):
        self.vision.shutdown();self.engine.shutdown();self.tmp.cleanup()

    def provider(self,adapter="openai",url="https://fixture.example/v1",model="fixture",secret="synthetic-secret"):
        p=self.engine.store.create("provider",{"name":"Fixture "+adapter,"url":url,"adapter":adapter,"model":model,
            "model_mode":"manual","model_cost":"unknown","timeout":5,"max_tokens":3000,"secret_enc":""})
        if secret:self.engine.store.set_secret(p["id"],secret)
        return p["id"]

    def route(self,id):
        return next(p for p in self.vision.routes()["providers"] if p["id"]==id)

    def prep(self,row,**overrides):
        data={"provider_id":row["id"],"route_token":row["route_token"],"question":"Questão privada de teste 987",
              "image_sha256":self.digest,"approve_capture":True,"approve_cloud":not row["local"]}
        data.update(overrides)
        return self.vision.prepare(data)

    def analyze(self,setup,**overrides):
        return self.vision.analyze({"nonce":setup["nonce"],"image":self.image,**overrides})

    def test_png_sanitizes_metadata_and_validates_limits(self):
        raw,clean,w,h=sanitize_png(self.image)
        self.assertEqual((w,h),(3,2));self.assertEqual(raw,self.raw)
        self.assertNotIn(b"Private metadata",clean)
        self.assertEqual(sanitize_png(encode(clean))[1],clean)
        variants=[self.raw+b"tail",self.raw[:-1],self.raw.replace(b"Comment",b"comment"),
                  png(1601,1),SIGNATURE+_png_chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0))
                  +_png_chunk(b"IDAT",zlib.compress(b"\0"*500000))+_png_chunk(b"IEND",b""),
                  SIGNATURE+_png_chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0))
                  +_png_chunk(b"acTL",b"abc")+_png_chunk(b"IDAT",zlib.compress(b"\0"*4))+_png_chunk(b"IEND",b"")]
        for value in variants:
            with self.subTest(length=len(value)):
                with self.assertRaises(VisionError):sanitize_png(encode(value))
        with self.assertRaises(VisionError):sanitize_png("a"*1_400_000)
        with self.assertRaises(VisionError):sanitize_png("not base64!")

    def test_explicit_cloud_approval_bindings_no_replay_and_no_persistence(self):
        pid=self.provider();row=self.route(pid)
        self.assertFalse(row["local"]);self.assertFalse(self.requests)
        with self.assertRaises(VisionError):self.prep(row,approve_capture=False)
        with self.assertRaises(VisionError):self.prep(row,approve_cloud=False)
        with self.assertRaises(VisionError):self.prep(row,route_token="wrong")
        setup=self.prep(row)
        with self.assertRaises(VisionError):self.analyze(setup,image=encode(png(4,2)))
        self.assertFalse(self.requests)
        with self.assertRaises(VisionError):self.analyze(setup)
        setup=self.prep(row);answer=self.analyze(setup)
        self.assertFalse(answer["local"]);self.assertTrue(answer["interpretation_only"])
        self.assertEqual(len(self.requests),1)
        url,body,headers=self.requests[0]
        self.assertEqual(url,"https://fixture.example/v1/chat/completions")
        image=body["messages"][-1]["content"][1]["image_url"]["url"].split(",",1)[1]
        self.assertEqual(base64.b64decode(image),sanitize_png(self.image)[1])
        self.assertIn("não confiáveis",body["messages"][0]["content"])
        self.assertEqual(body["max_tokens"],1200)
        self.assertEqual(headers["Authorization"],"Bearer synthetic-secret")
        with self.assertRaises(VisionError):self.analyze(setup)
        for file in Path(self.tmp.name).rglob("*"):
            if file.is_file():
                self.assertNotIn("Questão privada de teste 987".encode(),file.read_bytes())
                self.assertNotIn(self.image.encode(),file.read_bytes())

    def test_provider_change_after_preparation_stops_image(self):
        pid=self.provider();row=self.route(pid);setup=self.prep(row)
        self.engine.store.set_secret(pid,"changed")
        with self.assertRaises(VisionError):self.analyze(setup)
        self.assertFalse(self.requests)

    def test_anthropic_and_gemini_image_shapes(self):
        for adapter,url,model in [("anthropic","https://api.anthropic.com/v1","claude-fixture"),
                                  ("gemini","https://generativelanguage.googleapis.com/v1beta","gemini-fixture")]:
            row=self.route(self.provider(adapter,url,model));answer=self.analyze(self.prep(row))
            self.assertTrue(answer["answer"])
            address,body,headers=self.requests[-1]
            if adapter=="anthropic":
                self.assertEqual(body["messages"][0]["content"][0]["source"]["media_type"],"image/png")
                self.assertIn("X-api-key",headers)
                encoded=body["messages"][0]["content"][0]["source"]["data"]
            else:
                part=body["contents"][0]["parts"][0]["inlineData"]
                self.assertEqual(part["mimeType"],"image/png")
                self.assertIn("X-goog-api-key",headers)
                encoded=part["data"]
            self.assertEqual(base64.b64decode(encoded),sanitize_png(self.image)[1])
        self.assertEqual(len(self.requests),2)

    def test_local_ollama_verified_downloaded_model_only(self):
        pid=self.provider(url="http://localhost:11434/v1",model="fixture-vision",secret="")
        row=self.route(pid);self.assertTrue(row["local"]);self.assertEqual(row["capability"],"verified_vision");self.assertEqual(len(self.requests),2);self.requests.clear()
        answer=self.analyze(self.prep(row))
        self.assertTrue(answer["local"])
        self.assertEqual([x[0] for x in self.requests],[
            "http://127.0.0.1:11434/api/tags","http://127.0.0.1:11434/api/show","http://127.0.0.1:11434/api/chat"])
        self.assertNotIn("images",json.dumps(self.requests[1][1]))
        self.assertEqual(base64.b64decode(self.requests[2][1]["messages"][-1]["images"][0]),sanitize_png(self.image)[1])
        self.requests.clear();self.ollama_caps=["completion"]
        mismatch=self.route(pid);self.assertEqual(mismatch["capability"],"incompatible");self.assertIn("capacidade",mismatch["capability_reason"]);self.requests.clear()
        with self.assertRaisesRegex(VisionError,"capacidade de visão"):self.analyze(self.prep(row))
        self.assertEqual(len(self.requests),2)
        self.requests.clear();self.tags={"models":[{"name":"fixture-vision:latest","size":12,"remote_host":"https://remote.example"}]}
        with self.assertRaisesRegex(VisionError,"baixado"):self.analyze(self.prep(row))
        self.assertEqual(len(self.requests),1)

    def test_cloud_aliases_excluded_and_custom_loopback_requires_external_consent(self):
        alias=self.provider(url="http://127.0.0.1:11434/v1",model="fixture-cloud",secret="")
        self.assertNotIn(alias,[r["id"] for r in self.vision.routes()["providers"]])
        custom=self.route(self.provider(url="http://127.0.0.1:8000/v1",secret=""))
        self.assertFalse(custom["local"])
        with self.assertRaises(VisionError):self.prep(custom,approve_cloud=False)
        self.assertFalse(self.requests)

    def test_invalid_token_payloads_reject_without_leaking_error_and_expire(self):
        pid=self.provider();row=self.route(pid)
        for invalid in ('ç'*64,[],None):
            with self.assertRaises(VisionError):self.prep(row,route_token=invalid)
        with self.assertRaises(VisionError):self.vision.prepare([])
        setup=self.prep(row)
        for invalid in ('ç'*43,[],None):
            with self.assertRaises(VisionError):self.vision.analyze({'nonce':invalid,'image':self.image})
            self.assertFalse(self.vision.cancel({'nonce':invalid})['cancelled'])
        self.vision.pending['expires']=time.monotonic()-1
        with self.assertRaises(VisionError):self.analyze(setup)
        self.assertIsNone(self.vision.pending)
        self.assertFalse(self.requests)

    def test_pending_expiry_and_cancel_and_active_cancellation(self):
        row=self.route(self.provider())
        p=self.prep(row)
        self.assertTrue(self.vision.cancel({"nonce":p["nonce"]})["cancelled"])
        with self.assertRaises(VisionError):self.analyze(p)
        p=self.prep(row)
        self.vision.pending["expires"]=time.monotonic()-1
        with self.assertRaises(VisionError):self.analyze(p)
        p=self.prep(row)
        entered=threading.Event();release=threading.Event();failures=[]
        def reader(req,timeout,cancel):
            entered.set();release.wait(3)
            if cancel.is_set():raise ProviderError("cancelled")
            return {"choices":[{"message":{"content":"not cancelled"}}]}
        self.vision.reader=reader
        def work():
            try:self.analyze(p)
            except Exception as e:failures.append(e)
        thread=threading.Thread(target=work);thread.start()
        try:
            self.assertTrue(entered.wait(2));self.assertTrue(self.vision.busy())
            self.vision.cancel_all();release.set();thread.join(3)
            self.assertFalse(self.vision.busy());self.assertEqual(len(failures),1)
            self.assertIsInstance(failures[0],VisionError)
        finally:release.set();thread.join(3)

    def test_account_and_cloud_cell_gate_and_no_retry_on_failure(self):
        row=self.route(self.provider())
        self.engine.account_access_required=True;self.engine.account_access=lambda:False
        with self.assertRaises(VisionError):self.prep(row)
        self.engine.account_access=lambda:True
        with patch.dict(os.environ,{"PATY_EGRESS_SOCKET":"fixture"}):
            with self.assertRaises(VisionError):self.vision.routes()
        p=self.prep(row)
        def error_reader(req,timeout,cancel):
            self.requests.append(req.full_url)
            raise ProviderError("synthetic-secret")
        self.vision.reader=error_reader
        with self.assertRaises(VisionError) as err:self.analyze(p)
        self.assertNotIn("synthetic-secret",str(err.exception));self.assertEqual(len(self.requests),1)
        self.assertFalse(self.vision.busy())

    def test_privacy_gate_blocks_and_invalidates_previous_image_authorization(self):
        from patyhub.sandbox_runtime.browser_stream import gate
        row=self.route(self.provider());p=self.prep(row)
        initial=gate.blind
        try:
            gate.set(True)
            with self.assertRaisesRegex(VisionError,"pausada"):self.vision.routes()
            with self.assertRaisesRegex(VisionError,"pausada"):self.analyze(p)
            gate.set(False)
            with self.assertRaises(VisionError):self.analyze(p)
            self.assertFalse(self.requests)
        finally:gate.set(initial)

    def test_owner_loopback_http_entrypoint_requires_token_and_origin(self):
        from urllib.request import Request,build_opener,ProxyHandler
        from urllib.error import HTTPError
        from patyhub.server import HubServer
        row=self.route(self.provider())
        self.engine.vision.shutdown();self.engine.vision=self.vision
        server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        client=build_opener(ProxyHandler({}))
        def req(path,data=None,token=True,origin=True):
            body=json.dumps(data).encode() if data is not None else None
            headers={"X-Paty-Token":server.token} if token else {}
            if body is not None:
                headers["Content-Type"]="application/json"
                if origin:headers["Origin"]=server.origin
            with client.open(Request(server.origin+path,data=body,headers=headers),timeout=5) as response:return json.load(response)
        try:
            with self.assertRaises(HTTPError) as error:req("/api/vision/routes",token=False)
            self.assertEqual(error.exception.code,403)
            r=next(p for p in req("/api/vision/routes")["providers"] if p["id"]==row["id"])
            payload={"provider_id":r["id"],"route_token":r["route_token"],"question":"Descrever janela",
                     "image_sha256":self.digest,"approve_capture":True,"approve_cloud":True}
            with self.assertRaises(HTTPError) as error:req("/api/vision/prepare",data=payload,origin=False)
            self.assertEqual(error.exception.code,403)
            self.assertFalse(self.requests)
            setup=req("/api/vision/prepare",data=payload)
            result=req("/api/vision/analyze",data={"nonce":setup["nonce"],"image":self.image})
            self.assertTrue(result["interpretation_only"]);self.assertEqual(len(self.requests),1)
            with self.assertRaises(HTTPError) as error:req("/api/vision/analyze",data={"nonce":setup["nonce"],"image":self.image})
            self.assertEqual(error.exception.code,400)
            self.assertEqual(len(self.requests),1)
            with client.open(server.origin+"/vision.js",timeout=4) as response:self.assertIn(b"getDisplayMedia",response.read())
            with client.open(server.origin+"/vision.css",timeout=4) as response:self.assertIn(b"patyVisionDialog",response.read())
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)

if __name__=="__main__":unittest.main()
