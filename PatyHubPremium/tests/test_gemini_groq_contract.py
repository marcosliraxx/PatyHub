"""Official provider request shapes exercised against local HTTP fixtures."""
import json,threading,unittest
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit
from urllib.request import Request
from urllib.error import HTTPError
from io import BytesIO
from unittest.mock import patch
from patyhub import providers
class ContractTests(unittest.TestCase):
 def setUp(self):
  self.seen=[]; seen=self.seen
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*args):pass
   def reply(self,body):
    out=json.dumps(body).encode();self.send_response(200);self.send_header("Content-Length",str(len(out)));self.end_headers();self.wfile.write(out)
   def do_GET(self):
    if self.path.startswith("/v1beta"):
     self.reply({"models":[{"name":"models/gemini-3.1-flash-lite","supportedGenerationMethods":["generateContent"],"inputTokenLimit":1000000,"outputTokenLimit":65536},{"name":"models/gemini-3.1-flash-lite-image","supportedGenerationMethods":["generateContent"]},{"name":"models/gemini-2.5-flash-tts","supportedGenerationMethods":["generateContent"]},{"name":"models/embedding-001","supportedGenerationMethods":["embedContent"]}]})
    else:self.reply({"data":[{"id":"llama-3.1-8b-instant","active":True,"context_window":131072},{"id":"groq/compound","active":True},{"id":"whisper-large-v3","active":True},{"id":"retired","active":False}]})
   def do_POST(self):
    body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    seen.append((self.path,dict(self.headers),body))
    self.reply({"candidates":[{"content":{"parts":[{"text":"internal","thought":True},{"text":"OK"}]},"finishReason":"STOP"}]} if self.path.startswith("/v1beta") else {"choices":[{"message":{"content":"OK"},"finish_reason":"stop"}]})
  self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=self.server.serve_forever,daemon=True).start()
  self.official=[];original=providers._read_response
  def local(req,timeout,cancel):
   parsed=urlsplit(req.full_url);self.official.append(req.full_url)
   forwarded=Request(f"http://127.0.0.1:{self.server.server_port}"+parsed.path+("?" +parsed.query if parsed.query else ""),data=req.data,headers=dict(req.header_items()),method=req.get_method())
   return original(forwarded,timeout,cancel)
  self.patch=patch("patyhub.providers._read_response",side_effect=local);self.patch.start()
 def tearDown(self):
  self.patch.stop();self.server.shutdown();self.server.server_close()
 def test_gemini_generation_discovery_text_only(self):
  p={"adapter":"gemini","url":"https://generativelanguage.googleapis.com/v1beta","model":"gemini-3.1-flash-lite"}
  models=providers.list_models(p,"fake-google-key")
  self.assertEqual([m["id"] for m in models],["gemini-3.1-flash-lite"])
  self.assertEqual(models[0]["output_token_limit"],65536)
  self.assertEqual(providers.test_connection(p,"fake-google-key")["reply"],"OK")
  self.assertEqual(self.official,["https://generativelanguage.googleapis.com/v1beta/models","https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent"])
  _,headers,body=self.seen[0];self.assertEqual(next(v for k,v in headers.items() if k.lower()=="x-goog-api-key"),"fake-google-key")
  self.assertEqual(body["generationConfig"]["thinkingConfig"],{"thinkingLevel":"MINIMAL"})
  self.assertEqual(body["generationConfig"]["maxOutputTokens"],1024)
  self.assertIn("systemInstruction",body)
 def test_groq_generation_active_text_only(self):
  p={"adapter":"openai","url":"https://api.groq.com/openai/v1","model":"llama-3.1-8b-instant","token_field":"max_tokens"}
  models=providers.list_models(p,"fake-groq-key")
  self.assertEqual([m["id"] for m in models],["llama-3.1-8b-instant"])
  self.assertEqual(providers.test_connection(p,"fake-groq-key")["reply"],"OK")
  self.assertEqual(self.official,["https://api.groq.com/openai/v1/models","https://api.groq.com/openai/v1/chat/completions"])
  _,headers,body=self.seen[0];self.assertEqual(headers["Authorization"],"Bearer fake-groq-key")
  self.assertEqual(body["max_completion_tokens"],1024);self.assertNotIn("max_tokens",body)
  self.assertEqual(body["model"],"llama-3.1-8b-instant")
class StructuredErrorTests(unittest.TestCase):
 def test_current_gemini_preferred_to_legacy_when_returned(self):
  self.assertEqual(providers.recommend_model([{"id":"gemini-2.5-flash"},{"id":"gemini-3.5-flash-lite"}]),"gemini-3.5-flash-lite")
 def test_documented_model_error_sanitized(self):
  request=Request("https://api.groq.com/openai/v1/chat/completions")
  for status,code,kind in [(400,"model_decommissioned","model_response"),(400,"invalid_request_error","request"),(400,"model_permission_blocked_org","request"),(403,"model_permission_blocked_org","model_response"),(403,"permission_error","authentication")]:
   with patch("patyhub.providers.build_opener") as opener:
    opener.return_value.open.side_effect=HTTPError(request.full_url,status,"Bad request",{},BytesIO(json.dumps({"error":{"code":code,"message":"PRIVATE ERROR BODY"}}).encode()))
    with self.assertRaises(providers.ProviderError) as exc:providers._read_response(request,5,None)
    self.assertEqual(exc.exception.kind,kind);self.assertNotIn("PRIVATE",str(exc.exception))
if __name__=="__main__":unittest.main()
