"""Real local HTTP end-to-end; no external API or payment."""
from __future__ import annotations
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import zipfile

from patyhub.store import Store,StoreError,InstanceLock
from patyhub.engine import Engine,EngineError
from patyhub.server import HubServer

class MockProvider(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self):
        super().__init__(("127.0.0.1",0),MockHandler)
        self.lock=threading.Lock()
        self.concurrent=0
        self.peak=0
        self.requests=[]
    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/v1"

class MockHandler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system,user=[m["content"] for m in body["messages"]]
        with self.server.lock:
            self.server.requests.append(user)
        if "diretor/coordenador" in system:
            roster=json.loads(user.rsplit("EQUIPE:\n",1)[-1])
            tasks=[{"id":a["id"],"objetivo":"Teste de especialidade"} for a in roster[:2]]
            tasks.append({"nome":"Migração","papel":"Revisão de dados","objetivo":"Verificar riscos"})
            result=json.dumps({"mensagem":"Plano validado","tarefas":tasks})
        elif "especialista da empresa" in system:
            with self.server.lock:
                self.server.concurrent+=1
                self.server.peak=max(self.server.peak,self.server.concurrent)
            time.sleep(.25)
            with self.server.lock:
                self.server.concurrent-=1
            result="Relatório local simulado; sem alegar execução."
        else:
            result=json.dumps({"mensagem":"Síntese do teste","acoes":[
                {"tipo":"criar","caminho":"novo.txt","conteudo":"conteúdo novo"},
                {"tipo":"listar","caminho":"."},
                {"tipo":"ler","caminho":"antigo.txt"},
                {"tipo":"editar","caminho":"antigo.txt","conteudo":"revisado"}
            ]})
        data=json.dumps({"choices":[{"message":{"content":result}}]}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)

def serve(server):
    t=threading.Thread(target=server.serve_forever,daemon=True)
    t.start()
    return t

class EngineServerTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="patytest-")
        base=Path(self.temp.name)
        self.workspace=base/"workspace";self.workspace.mkdir()
        (self.workspace/"antigo.txt").write_text("original",encoding="utf-8")
        self.store=Store(base/"db")
        self.engine=Engine(self.store)
        self.mock=MockProvider();self.mockthread=serve(self.mock)
        self.web=base/"web";self.web.mkdir()
        (self.web/"index.html").write_text('<meta name="paty-token" content="__PATY_TOKEN__">')
        (self.web/"app.js").write_text("console.log('test')")
        (self.web/"style.css").write_text("body {}")
        self.server=HubServer(self.engine,self.web,account_verifier=lambda:True);self.thread=serve(self.server)
    def tearDown(self):
        self.engine.shutdown()
        self.server.shutdown();self.server.server_close()
        self.mock.shutdown();self.mock.server_close()
        self.temp.cleanup()
    def req(self,path,data=None,token=True,headers=None,code=200):
        hdr={"X-Paty-Token":self.server.token} if token else {}
        hdr.update(headers or {})
        body=None
        if data is not None:
            hdr["Content-Type"]="application/json"
            body=json.dumps(data).encode()
        req=urllib.request.Request(self.server.origin+path,data=body,headers=hdr)
        try:
            with urllib.request.urlopen(req,timeout=5) as response:
                raw=response.read();self.assertEqual(response.status,code)
                if response.headers.get_content_type()=="application/json":return json.loads(raw)
                return raw.decode()
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code,code,exc.read().decode())
            return {}
    def test_security_token_host_origin_and_private_static(self):
        self.req("/api/state",token=False,code=403)
        self.req("/api/state",headers={"Host":"attacker.test"},code=403)
        self.req("/api/agent/delete",{"id":"nope"},headers={"Origin":"https://external.invalid"},code=403)
        self.req("/patyhub/store.py",token=False,code=404)
        html=self.req("/",token=False)
        self.assertIn(self.server.token,html)
        self.assertNotIn("__PATY_TOKEN__",html)
    def test_parallel_coordinator_permissions_action_and_zip(self):
        initial=self.req("/api/state")
        self.assertEqual(len(initial["agents"]),6)
        self.assertFalse(any("secret_enc" in p for p in initial["providers"]))
        provider=self.req("/api/provider/save",{"name":"Mock local","url":self.mock.url,"model":"test-model","adapter":"openai","timeout":5,"max_tokens":2048})["id"]
        mission=self.req("/api/mission/create",{"title":"Teste de integração","workspace":str(self.workspace),"provider_id":provider})["id"]
        self.req("/api/mission/start",{"id":mission,"objective":"Testar","approve_egress":False},code=400)
        m=self.req("/api/missions/"+mission)
        self.assertFalse(m["permissions"]["auto_create"])
        self.req("/api/mission/settings",{"id":mission,"permissions":{"auto_create":True,"auto_read":True}})
        self.req("/api/mission/start",{"id":mission,"objective":"Missão de teste","approve_egress":True})
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            m=self.req("/api/missions/"+mission)
            if m["status"] not in {"planejando","executando","sintetizando","aplicando"}:break
            time.sleep(.05)
        self.assertEqual(m["status"],"aguardando_acoes",m["events"])
        self.assertGreaterEqual(self.mock.peak,2)
        self.assertEqual(len(m["runs"]),3)
        self.assertTrue(any(x["name"].startswith("Temporário:") for x in m["runs"]))
        self.assertEqual((self.workspace/"novo.txt").read_text(encoding="utf-8"),"conteúdo novo")
        self.assertEqual((self.workspace/"antigo.txt").read_text(),"original")
        edit=next(x for x in m["actions"] if x["tipo"]=="editar")
        self.assertEqual(edit["status"],"pendente")
        self.req("/api/action/execute",{"mission_id":mission,"action_id":edit["id"],"approved":False},code=400)
        preview=self.req("/api/action/preview",{"mission_id":mission,"action_id":edit["id"]})["preview"]
        self.assertTrue(preview["hash"])
        self.req("/api/action/execute",{"mission_id":mission,"action_id":edit["id"],"approved":True,"expected_hash":preview["hash"]})
        self.assertEqual((self.workspace/"antigo.txt").read_text(),"revisado")
        m=self.req("/api/missions/"+mission)
        listed=next(x for x in m["actions"] if x["tipo"]=="listar")
        self.req("/api/action/context",{"mission_id":mission,"action_id":listed["id"],"approved":False},code=400)
        self.req("/api/action/context",{"mission_id":mission,"action_id":listed["id"],"approved":True})
        detail=self.req("/api/missions/"+mission)
        self.assertEqual(len(detail["context"]),1)
        self.assertNotIn("content",detail["context"][0])
        p=self.req("/api/mission/export",{"id":mission,"output":"atualizacao.zip","approved":True})["path"]
        with zipfile.ZipFile(p) as z:
            self.assertEqual(set(z.namelist()),{"novo.txt","antigo.txt"})
            self.assertEqual(z.read("antigo.txt").decode(),"revisado")
        self.req("/api/mission/export",{"id":mission,"output":"atualizacao.zip","approved":True},code=400)
        self.assertEqual(len(self.mock.requests),5) # plan + 3 parallel specialists + synthesis
    def test_provider_secret_not_exposed_or_reused_on_endpoint_change(self):
        p=self.req("/api/provider/save",{"name":"Secret local","url":self.mock.url,"model":"mock","adapter":"openai","secret":"not-a-real-key"})["id"]
        ps=self.req("/api/state")["providers"]
        self.assertTrue(next(x for x in ps if x["id"]==p)["has_secret"])
        self.assertNotIn("not-a-real-key",json.dumps(ps))
        self.req("/api/provider/save",{"id":p,"name":"Secret local","url":"https://example.com/v1","model":"mock","adapter":"openai"},code=400)
        self.assertEqual(self.store.get("provider",p)["url"],self.mock.url)
        self.assertNotIn(b"not-a-real-key",self.store.path.read_bytes())
    def test_default_off_pending_and_stale_hash(self):
        p=self.req("/api/provider/save",{"name":"Mock local","url":self.mock.url,"model":"mock","adapter":"openai"})["id"]
        m=self.req("/api/mission/create",{"title":"Manual","workspace":str(self.workspace),"provider_id":p})["id"]
        a=self.req("/api/action/manual",{"mission_id":m,"tipo":"editar","caminho":"antigo.txt","conteudo":"novo"})["id"]
        preview=self.req("/api/action/preview",{"mission_id":m,"action_id":a})["preview"]
        (self.workspace/"antigo.txt").write_text("alterado por fora")
        self.req("/api/action/execute",{"mission_id":m,"action_id":a,"approved":True,"expected_hash":preview["hash"]},code=400)
        self.assertEqual((self.workspace/"antigo.txt").read_text(),"alterado por fora")
        self.req("/api/mission/settings",{"id":m,"permissions":{"auto_browser":True}},code=400)
    def test_pause_resume_cancel(self):
        started=threading.Event();release=threading.Event()
        def fake(provider,secret,system,prompt,cancel):
            started.set()
            while not release.wait(.02):
                if cancel.is_set():break
            return '{"mensagem":"ok","tarefas":[]}'
        e=Engine(self.store,caller=fake)
        p=e.provider_save({"name":"Mock cancel","url":self.mock.url,"model":"mock","adapter":"openai"})
        m=e.mission_create({"title":"Pause","workspace":str(self.workspace),"provider_id":p})
        e.start(m,"Objetivo",True)
        self.assertTrue(started.wait(2))
        e.pause(m);self.assertEqual(self.store.get("mission",m)["status"],"pausada")
        e.resume(m);self.assertEqual(self.store.get("mission",m)["status"],"planejando")
        e.cancel(m);release.set()
        deadline=time.monotonic()+4
        while time.monotonic()<deadline and m in e.active:time.sleep(.03)
        self.assertEqual(self.store.get("mission",m)["status"],"cancelada")
        e.shutdown()
    def test_workspace_change_resets_permissions(self):
        p=self.req("/api/provider/save",{"name":"Mock","url":self.mock.url,"model":"mock","adapter":"openai"})["id"]
        m=self.req("/api/mission/create",{"title":"Troca","workspace":str(self.workspace),"provider_id":p})["id"]
        self.req("/api/mission/settings",{"id":m,"permissions":{"auto_read":True,"auto_create":True}})
        new_path=Path(self.temp.name)/"other";new_path.mkdir()
        self.req("/api/mission/settings",{"id":m,"workspace":str(new_path),"permissions":{"auto_read":True,"auto_create":True}})
        mission=self.req("/api/missions/"+m)
        self.assertFalse(mission["permissions"]["auto_read"])
        self.assertFalse(mission["permissions"]["auto_create"])
    def test_single_instance_lock(self):
        directory=Path(self.temp.name)/"lock_test"
        first=InstanceLock(directory)
        try:
            with self.assertRaises(StoreError):
                InstanceLock(directory)
        finally:
            first.close()
        second=InstanceLock(directory);second.close()
    def test_sqlite_reopen_marks_interrupted(self):
        m=self.store.mission_new("Interromper",str(self.workspace),None)
        self.store.modify("mission",m["id"],lambda d:d.update(status="executando"))
        s=Store(self.store.directory)
        self.assertEqual(s.get("mission",m["id"])["status"],"interrompida")

if __name__=="__main__":
    unittest.main()
