"""Actual local endpoint: boot, chat without API key, no cloud fallback."""
import tempfile,json,time,threading,unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.server import HubServer

class AssistantReadyTest(unittest.TestCase):
 def test_local_chat_after_entitlement(self):
  seen=[]
  class H(BaseHTTPRequestHandler):
   def log_message(self,*args):pass
   def reply(self,obj):
    b=json.dumps(obj).encode();self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
   def do_GET(self):
    seen.append((self.path,self.headers.get("Authorization"),{}))
    if self.path=="/api/version":self.reply({"version":"0.6.0"})
    elif self.path=="/api/tags":self.reply({"models":[{"name":"llama3.2:1b","size":1300000000}]})
    else:self.send_error(404)
   def do_POST(self):
    d=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    seen.append((self.path,self.headers.get("Authorization"),d))
    if self.path=="/api/chat":
     content="OK" if d["options"]["num_predict"]==24 else "Olá! Estou pronta para conversar em português."
     self.reply({"model":d["model"],"message":{"content":content},"done":True})
    else:self.send_error(404)
  try:g=ThreadingHTTPServer(("127.0.0.1",11434),H)
  except OSError:self.skipTest("Ollama port already in use")
  threading.Thread(target=g.serve_forever,daemon=True).start()
  try:
   with tempfile.TemporaryDirectory() as d,patch.dict("os.environ",{"PATY_EGRESS_SOCKET":""}):
    e=Engine(Store(Path(d)/"profile"));valid=False
    s=HubServer(e,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:valid)
    threading.Thread(target=s.serve_forever,daemon=True).start()
    def req(path,payload=None,code=200):
     h={"X-Paty-Token":s.token}
     b=None
     if payload is not None:h.update({"Content-Type":"application/json","Origin":s.origin});b=json.dumps(payload).encode()
     try:
      with urlopen(Request(s.origin+path,data=b,headers=h),timeout=8) as r:self.assertEqual(r.status,code);return json.loads(r.read())
     except HTTPError as err:self.assertEqual(err.code,code);return json.loads(err.read())
    try:
     req("/api/state",code=403);self.assertFalse(seen)
     valid=True
     req("/api/state")
     for _ in range(150):
      state=req("/api/state")
      if state["local_bootstrap"]["state"]!="checking":break
      time.sleep(.03)
     self.assertEqual(state["local_bootstrap"]["state"],"ready",state["local_bootstrap"])
     cid=req("/api/chat/create",{})["id"]
     instant=req("/api/chat/instant",{"id":cid,"text":"que horas são?"})
     self.assertTrue(instant["handled"]);self.assertIn("Belém",instant["message"]["text"])
     p=req("/api/chat/prepare",{"id":cid,"text":"Olá Paty","brain":"auto"});self.assertTrue(p["local_only"]);self.assertEqual(len(p["providers"]),1)
     route=[{k:r[k] for k in ("id","url","model","adapter")} for r in p["providers"]]
     jid=req("/api/chat/send",{"id":cid,"text":"Olá Paty","consent_key":p["consent_key"],"approved_providers":route,"local_only":True})["job_id"]
     for _ in range(150):
      result=req("/api/chat/status",{"id":cid,"job_id":jid})
      if result["status"]!="running":break
      time.sleep(.03)
     self.assertEqual(result["status"],"success",result)
     self.assertIn("português",result["message"]["text"]);self.assertEqual(result["message"]["model"],"llama3.2:1b")
     self.assertTrue(all(auth is None for _,auth,_ in seen))
     self.assertTrue(all(d.get("model","llama3.2:1b")=="llama3.2:1b" for _,_,d in seen))
     post=next(d for path,_,d in reversed(seen) if path=="/api/chat")
     self.assertEqual(post["messages"][-1],{"role":"user","content":"Olá Paty"})
     self.assertEqual(post["messages"][0]["role"],"system")
     self.assertNotIn("think",post)
     self.assertEqual(post["options"]["num_ctx"],2048)
     self.assertLessEqual(post["options"]["num_predict"],192)
     req("/api/chat/prepare",{"id":cid,"text":"Oi","brain":"online"},code=400)
     valid=False;req("/api/chat/instant",{"id":cid,"text":"que horas são?"},code=403)
    finally:s.shutdown();s.server_close();e.shutdown()
  finally:g.shutdown();g.server_close()
 def test_precise_instant_patterns(self):
  from patyhub.instant_answers import kind
  self.assertEqual(kind("Paty, que horas são?"),"clock")
  self.assertEqual(kind("qual a data de hoje"),"date")
  self.assertIsNone(kind("que horas são e abra o Gmail"))
  self.assertIsNone(kind("me diga o que acha de política"))
