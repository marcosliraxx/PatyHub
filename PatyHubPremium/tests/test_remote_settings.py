import hashlib,json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import Mock
from patyhub.engine import Engine
from patyhub.store import Store,StoreError
from patyhub.hosted_mobile import HostedMobile,RemoteError
from patyhub.remote_settings import sha,raw_json,chunk,PAGE
from patyhub import appearance_settings
class RemoteSettingsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.e=Engine(Store(Path(self.tmp.name)));self.e.autonomy=Mock()
  self.e.autonomy.status.return_value={"policy":{},"jobs":[]}
  self.e.autonomy._workstation_summary.return_value={"start_at_login":False,"startup_available":True,"startup_message":"Não inicia automaticamente."}
  self.e.autonomy._policy.return_value={"enabled":False,"paused":False,"allow_computer":False}
  self.e.ollama.status=Mock(return_value={"compatible_models":[{"id":"qwen3.5:2b","size":100}]})
  self.e.resources.status=Mock(return_value={"resources":[{"id":"kokoro","title":"Voz neural","state":"ready","approx_mb":200,"can_install":True}]})
  self.r=HostedMobile(self.e,request=lambda *a:{"ok":True},seal=lambda t:t,unseal=lambda t:t,start=False)
  self.gen="f"*32;self.rid="a"*32
  self.r._write({"id":"hosted-mobile","mode":"account","enabled":True,"sealed":"a"*43,"generation":self.gen,"jobs":{}})
  self.r.connected=self.r.licensed=self.r.identity_confirmed=True;self.r.last=time.monotonic()
 def tearDown(self):
  if self.r.remote_settings.worker:self.r.remote_settings.worker.join(2)
  self.r.close();self.e.shutdown();self.tmp.cleanup()
 def opt(self):
  return self.r.configure({"action":"remote_settings","enabled":True,"confirmed":True})
 def command(self,**k):
  return {"id":self.rid,"kind":"settings","objective":"settings","generation":self.gen,**k}
 def receipt(self,section,revision,payload):
  self.raw=raw_json(payload);self.offsets=[]
  def request(url,data):
   if data["action"]=="settings_fetch":
    offset=data["offset"];self.offsets.append(offset)
    return {"ok":True,"section":section,"expected_revision":revision,"total":len(self.raw),"offset":offset,"text":chunk(self.raw,offset),"sha256":sha(self.raw)}
   return {"ok":True}
  self.r.request=request
 def run_command(self):
  rec=self.r._record();self.assertTrue(self.r._process(rec,self.command())["accepted"])
  self.r.remote_settings.advance(rec)
  worker=self.r.remote_settings.worker
  if worker:worker.join(3)
  return self.r._record()["remote_settings_jobs"][self.rid]
 def test_opt_in_and_rejection_of_arbitrary_action(self):
  rec=self.r._record()
  self.assertFalse(self.r._process(rec,self.command())["accepted"])
  self.assertNotIn("config_sync",self.r._snapshot(rec))
  self.opt();rec=self.r._record()
  self.assertFalse(self.r._process(rec,self.command(objective="https://bad.invalid"))["accepted"])
  self.assertIsNone(self.r._process(rec,self.command(extra="anything")))
 def test_instruction_pages_unicode_and_ack(self):
  self.opt();text="Conteúdo 🙂"*30000;self.e.chat.profile_save({"instructions":text})
  rec=self.r._record();m=self.r.remote_settings
  first=m.build(rec)
  self.assertEqual(first["instructions"]["offset"],0)
  self.assertEqual(m.build(rec)["instructions"],first["instructions"])
  buf=b""
  while len(buf)<len(text.encode()):
   d=m.build(rec)["instructions"]
   self.assertEqual(d["offset"],len(buf))
   buf+=d["text"].encode();m.ack(self.gen)
  self.assertEqual(buf.decode(),text)
  self.assertEqual(sha(buf),first["instructions"]["revision"])
 def test_remote_large_instructions_and_conflict(self):
  self.opt();rev=sha(b"")
  text="Escreva com emoção 🙂 "*13000
  self.receipt("instructions",rev,{"text":text})
  self.assertEqual(self.run_command()["status"],"completed")
  self.assertEqual(self.e.chat.profile()["unified_instructions"],text.strip())
  self.assertGreater(len(self.offsets),2)
  self.rid="b"*32;self.receipt("instructions",rev,{"text":"não deve substituir"})
  self.assertEqual(self.run_command()["status"],"failed")
  self.assertEqual(self.e.chat.profile()["unified_instructions"],text.strip())
 def test_remote_appearance_and_secret_redaction(self):
  self.opt();m=self.r.remote_settings
  p=self.e.store.all("provider")[0];self.e.store.modify("provider",p["id"],lambda d:d.update(secret_enc="DO_NOT_SYNC",surrogate="SECRET_REFERENCE"))
  values,rev=m.capture()
  self.assertNotIn("DO_NOT_SYNC",json.dumps(values));self.assertNotIn("SECRET_REFERENCE",json.dumps(values))
  prefs=dict(values["appearance"],theme="rose",look="humanoid")
  self.receipt("appearance",rev,prefs)
  self.assertEqual(self.run_command()["status"],"completed")
  self.assertEqual(appearance_settings.get(self.e.store)["values"],prefs)
 def test_revoke_preserves_local_and_stops_remote(self):
  self.opt();rec=self.r._record();self.r._process(rec,self.command())
  self.r.configure({"action":"remote_settings","enabled":False})
  self.assertNotIn("config_sync",self.r._snapshot(self.r._record()))
  self.assertEqual(self.r._record()["remote_settings_jobs"][self.rid]["status"],"cancelled")
if __name__=="__main__":unittest.main()
