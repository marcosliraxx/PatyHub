import tempfile,threading,unittest,json
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from patyhub.store import Store
from patyhub.engine import Engine
from patyhub.server import HubServer
from test_realtime_voice import FakeOpener
class RealtimeHTTP(unittest.TestCase):
 def test_account_prepare_start_stop(self):
  with tempfile.TemporaryDirectory() as temp:
   s=Store(temp);p=next(p for p in s.all("provider") if p["name"]=="OpenAI")
   s.set_secret(p["id"],"sk-fixture-only")
   e=Engine(s);op=FakeOpener();e.realtime.opener=op
   server=HubServer(e,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:True)
   threading.Thread(target=server.serve_forever,daemon=True).start()
   def req(path,data=None,code=200):
    headers={"X-Paty-Token":server.token}
    if data is not None:headers["Content-Type"]="application/json"
    try:
     with urlopen(Request(server.origin+path,headers=headers,data=json.dumps(data).encode() if data is not None else None),timeout=5) as r:
      self.assertEqual(r.status,code);return json.load(r)
    except HTTPError as err:self.assertEqual(err.code,code,err.read());return {}
   try:
    a=req("/api/realtime/accounts");self.assertTrue(a["available"]);self.assertEqual([x["id"] for x in a["accounts"]],[p["id"]])
    prep=req("/api/realtime/prepare",{"provider_id":p["id"]});self.assertFalse(op.requests)
    params={"provider_id":p["id"],"consent_key":prep["consent_key"]}
    req("/api/realtime/start",{**params,"approve":False},400);self.assertFalse(op.requests)
    call=req("/api/realtime/start",{**params,"approve":True})
    self.assertEqual(call["client_secret"],"ek_fixture_secret");self.assertNotIn("sk-fixture-only",json.dumps(call))
    self.assertTrue(req("/api/realtime/stop",{"session_id":call["session_id"]})["ok"])
    self.assertEqual(len(op.requests),1)
   finally:
    e.shutdown();server.shutdown();server.server_close()
if __name__=="__main__":unittest.main()
