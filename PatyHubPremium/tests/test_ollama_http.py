"""Exercise integrated Ollama API without any actual download."""
import tempfile,threading,time,unittest,json
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.server import HubServer
from patyhub import ollama_setup as setup
class OllamaHTTPTests(unittest.TestCase):
 def test_status_then_approved_start_cancel_no_registration(self):
  with tempfile.TemporaryDirectory() as temp:
   e=Engine(Store(temp));server=HubServer(e,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:True)
   threading.Thread(target=server.serve_forever,daemon=True).start()
   def req(path,data=None,code=200):
    h={"X-Paty-Token":server.token}
    if data is not None:h["Content-Type"]="application/json"
    try:
     with urlopen(Request(server.origin+path,headers=h,data=json.dumps(data).encode() if data is not None else None),timeout=5) as r:self.assertEqual(r.status,code);return json.load(r)
    except HTTPError as exc:self.assertEqual(exc.code,code,exc.read());return {}
   started=threading.Event()
   def fake_pull(progress,cancel,**kwargs):
    progress("Ollama: camada do modelo 50%");started.set();cancel.wait(2);raise setup.SetupError("Cancelado.")
   try:
    with patch.object(setup,"installed_models",return_value=[]),patch.object(setup,"pull_model",side_effect=fake_pull) as pull,patch.object(setup,"configure") as configure:
     self.assertEqual(req("/api/ollama/status")["state"],"needs_model")
     req("/api/ollama/start",{"approve":False},400);pull.assert_not_called()
     jid=req("/api/ollama/start",{"approve":True})["job_id"]
     self.assertTrue(started.wait(1))
     self.assertEqual(req("/api/ollama/job",{"job_id":jid})["progress"],50)
     req("/api/ollama/cancel",{"job_id":jid})
     for _ in range(100):
      job=req("/api/ollama/job",{"job_id":jid})
      if job["status"]!="running":break
      time.sleep(.02)
     self.assertEqual(job["status"],"cancelled");configure.assert_not_called()
   finally:
    e.shutdown();server.shutdown();server.server_close()
if __name__=="__main__":unittest.main()
