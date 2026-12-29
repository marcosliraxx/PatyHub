import tempfile,threading,time,unittest
from unittest.mock import patch
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.model_pool import ModelPool
from patyhub.providers import ProviderError
FREE={"prompt":"0","completion":"0"}
ROWS=[{"id":"a","name":"a","pricing":FREE},{"id":"b","name":"b","pricing":FREE},{"id":"c","name":"c","pricing":{"prompt":"0","completion":".1"}},{"id":"d","name":"d"}]
class PoolTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name)
  p=self.store.create("provider",{"name":"test","url":"http://127.0.0.1:1234/v1","adapter":"openai","model":"a","model_cost":"free","timeout":60,"max_tokens":200})
  self.id=p["id"];self.store.set_secret(self.id,"fixture")
  self.engine=Engine(self.store);self.pool=ModelPool(self.engine);self.cancel=threading.Event();self.events=[]
 def tearDown(self):
  self.engine.shutdown();self.tmp.cleanup()
 def grant(self):
  d=self.pool.discover(self.id)
  self.assertEqual([x["id"] for x in d["models"]],["b"])
  self.pool.save({"enabled":True,"provider_id":self.id,"receipt":d["receipt"],"consent_token":d["consent_token"],"model_ids":["b"],"timeout":5})
 def call(self,snapshot,pairs=None):
  return self.pool.call(pairs or [self.engine._provider_snapshot(self.id)],snapshot,"system","prompt",self.cancel,time.monotonic()+60,self.events.append,lambda:None)
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_timeout_then_verified_free_success_sticky(self,models):
  self.grant();seen=[]
  def caller(p,key,*args):
   seen.append((p["model"],key,p["timeout"]))
   if p["model"]=="a":raise ProviderError("timeout",retryable=True,kind="timeout")
   return "response"
  self.engine.caller=caller
  snap=self.pool.snapshot([self.engine._provider_snapshot(self.id)])
  self.assertEqual(self.call(snap)[0],"response")
  self.assertEqual(self.call(snap)[0],"response")
  self.assertEqual(seen,[("a","fixture",5),("b","fixture",5),("b","fixture",5)])
  self.assertEqual(models.call_count,2)
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_fallback_no_longer_free(self,models):
  self.grant();models.return_value=[dict(ROWS[1],pricing={"prompt":"1","completion":"0"})]
  seen=[]
  def caller(p,*args):
   seen.append(p["model"]);raise ProviderError("rate",retryable=True,kind="rate_limit")
  self.engine.caller=caller
  with self.assertRaises(ProviderError):self.call(self.pool.snapshot([self.engine._provider_snapshot(self.id)]))
  self.assertEqual(seen,["a"])
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_revoke_or_key_change(self,models):
  self.grant();pair=self.engine._provider_snapshot(self.id);snap=self.pool.snapshot([pair])
  self.pool.save({"enabled":False,"provider_id":self.id})
  seen=[]
  def caller(p,*args):
   seen.append(p["model"]);raise ProviderError("timeout",retryable=True,kind="timeout")
  self.engine.caller=caller
  with self.assertRaises(ProviderError):self.call(snap,[pair])
  self.assertEqual(seen,["a"])
  self.grant();self.store.set_secret(self.id,"changed")
  row=next(x for x in self.pool.public()["providers"] if x["id"]==self.id)
  self.assertFalse(row["enabled"])
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_cancel_no_second_attempt(self,models):
  self.grant();seen=[]
  def caller(p,*args):
   seen.append(p["model"]);self.cancel.set();raise ProviderError("timeout",retryable=True,kind="timeout")
  self.engine.caller=caller
  with self.assertRaises(ProviderError):self.call(self.pool.snapshot([self.engine._provider_snapshot(self.id)]))
  self.assertEqual(seen,["a"])
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_revoke_during_catalogue_refresh(self,models):
  self.grant();seen=[]
  def catalogue(*args,**kwargs):
   self.pool.save({"enabled":False,"provider_id":self.id});return ROWS
  models.side_effect=catalogue
  def caller(p,*args):
   seen.append(p["model"]);raise ProviderError("timeout",retryable=True,kind="timeout")
  self.engine.caller=caller
  with self.assertRaises(ProviderError):self.call(self.pool.snapshot([self.engine._provider_snapshot(self.id)]))
  self.assertEqual(seen,["a"])
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_no_paid_or_unknown_grant(self,models):
  d=self.pool.discover(self.id)
  for mid in ("c","d","invented"):
   with self.assertRaises(ProviderError):self.pool.save({"enabled":True,"provider_id":self.id,"receipt":d["receipt"],"consent_token":d["consent_token"],"model_ids":[mid]})
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_quota_auth_not_same_account_failover(self,models):
  self.grant();seen=[]
  def caller(p,*args):
   seen.append(p["model"]);raise ProviderError("quota",retryable=True,kind="quota",status=429)
  self.engine.caller=caller
  with self.assertRaises(ProviderError):self.call(self.pool.snapshot([self.engine._provider_snapshot(self.id)]))
  self.assertEqual(seen,["a"])
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_rotation_quota_to_ollama_with_account_cooldown(self,models):
  self.grant()
  local=self.store.create("provider",{"name":"Ollama","url":"http://127.0.0.1:11434/v1","adapter":"openai","model":"llama3.2:1b","model_cost":"free","timeout":60,"max_tokens":200})
  pairs=[self.engine._provider_snapshot(pid) for pid in (self.id,local["id"])]
  seen=[]
  def caller(p,key,system,prompt,cancel):
   seen.append(p["id"])
   if p["id"]==self.id:raise ProviderError("HTTP 429",retryable=True,kind="rate_limit",status=429)
   return "local response"
  self.engine.caller=caller
  snap=self.pool.snapshot(pairs)
  self.assertEqual(self.call(snap,pairs)[1]["id"],local["id"])
  self.assertEqual(self.call(snap,pairs)[1]["id"],local["id"])
  self.assertEqual(seen,[self.id,local["id"],local["id"]])
  self.assertTrue(any("temporariamente indisponível" in event for event in self.events))
  self.assertTrue(any("Resposta recebida de Ollama" in event for event in self.events))
  # A fresh operation also respects the same account's temporary limit.
  self.assertEqual(self.call(self.pool.snapshot(pairs),pairs)[1]["id"],local["id"])
  self.assertEqual(seen,[self.id,local["id"],local["id"],local["id"]])
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_primary_accounts_before_same_account_alternatives(self,models):
  self.grant()
  local=self.store.create("provider",{"name":"Ollama","url":"http://127.0.0.1:11434/v1","adapter":"openai","model":"llama3.2:1b","model_cost":"free","timeout":60,"max_tokens":200})
  pairs=[self.engine._provider_snapshot(pid) for pid in (self.id,local["id"])]
  seen=[]
  def caller(p,*args):
   seen.append(p["model"])
   if p["model"]=="a":raise ProviderError("timeout",retryable=True,kind="timeout")
   return "local response"
  self.engine.caller=caller
  self.assertEqual(self.call(self.pool.snapshot(pairs),pairs)[1]["id"],local["id"])
  self.assertEqual(seen,["a","llama3.2:1b"])
 @patch("patyhub.model_pool.list_models",return_value=ROWS)
 def test_local_account_not_in_payload_cannot_be_added_implicitly(self,models):
  local=self.store.create("provider",{"name":"Ollama","url":"http://127.0.0.1:11434/v1","adapter":"openai","model":"llama3.2:1b","model_cost":"free","timeout":60,"max_tokens":200})
  pair=self.engine._provider_snapshot(self.id)
  seen=[]
  def caller(p,*args):
   seen.append(p["id"]);raise ProviderError("HTTP 429",retryable=True,kind="rate_limit",status=429)
  self.engine.caller=caller
  with self.assertRaises(ProviderError):self.call(self.pool.snapshot([pair]),[pair])
  self.assertEqual(seen,[self.id])
 def test_budget_reaches_fourth_authorized_account(self):
  pairs=[self.engine._provider_snapshot(self.id)]
  for n in range(3):
   p=self.store.create("provider",{"name":f"Test {n}","url":f"http://127.0.0.1:{1235+n}/v1","adapter":"openai","model":f"m{n}","model_cost":"free","timeout":60,"max_tokens":200})
   self.store.set_secret(p["id"],"fixture")
   pairs.append(self.engine._provider_snapshot(p["id"]))
  seen=[]
  def caller(p,*args):
   seen.append(p["id"])
   if len(seen)<4:raise ProviderError("timeout",retryable=True,kind="timeout")
   return "fourth"
  self.engine.caller=caller
  self.assertEqual(self.call(self.pool.snapshot(pairs),pairs)[0],"fourth")
  self.assertEqual(seen,[pair[0]["id"] for pair in pairs])
if __name__=="__main__":unittest.main()

class RealHTTPPoolTest(unittest.TestCase):
 def test_real_http_timeout_then_same_account_success(self):
  import json
  from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
  from patyhub.providers import call_provider
  seen=[];release=threading.Event()
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*args):pass
   def do_GET(self):
    out=json.dumps({"data":ROWS+[{"id":"bad","name":"bad","pricing":{"prompt":"0","completion":"0","request":"invalid"}},{"id":"unknown-charge","name":"unknown-charge","pricing":{"prompt":"0","completion":"0","future_fee":"0.01"}}]}).encode()
    self.send_response(200);self.send_header("Content-Length",str(len(out)));self.end_headers();self.wfile.write(out)
   def do_POST(self):
    payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    seen.append((self.headers["Authorization"],payload["model"]))
    if payload["model"]=="a":release.wait(7)
    out=json.dumps({"choices":[{"message":{"content":"real local fixture result"}}]}).encode()
    try:
     self.send_response(200);self.send_header("Content-Length",str(len(out)));self.end_headers();self.wfile.write(out)
    except OSError:pass
  server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
  threading.Thread(target=server.serve_forever,daemon=True).start()
  with tempfile.TemporaryDirectory() as temp:
   store=Store(temp);p=store.create("provider",{"name":"fixture","url":f"http://127.0.0.1:{server.server_port}/v1","adapter":"openai","model":"a","model_cost":"free","timeout":60,"max_tokens":200})
   store.set_secret(p["id"],"local-test-key");engine=Engine(store,caller=call_provider);pool=ModelPool(engine)
   try:
    d=pool.discover(p["id"]);self.assertEqual([x["id"] for x in d["models"]],["b"]);pool.save({"enabled":True,"provider_id":p["id"],"receipt":d["receipt"],"consent_token":d["consent_token"],"model_ids":["b"],"timeout":5})
    pairs=[engine._provider_snapshot(p["id"])]
    reply,used,_=pool.call(pairs,pool.snapshot(pairs),"system","prompt",threading.Event(),time.monotonic()+25,lambda x:None,lambda:None)
    self.assertEqual(reply,"real local fixture result");self.assertEqual(used["model"],"b")
    self.assertEqual(seen,[("Bearer local-test-key","a"),("Bearer local-test-key","b")])
   finally:
    release.set();engine.shutdown();server.shutdown();server.server_close()
