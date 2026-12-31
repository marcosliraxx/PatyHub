import hashlib,json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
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
 def test_portal_confirmation_is_not_inferred_from_saved_permission(self):
  self.opt()
  self.assertTrue(self.r.settings()["remote_settings_saved"])
  self.assertFalse(self.r.settings()["portal_permissions"]["confirmed"])
  self.assertIsNone(self.r.settings()["portal_permissions"]["settings"])
  self.e.chat.profile_save({"instructions":"preferência de teste"})
  seen=[]
  def request(url,data):
   seen.append(data["action"])
   return {"ok":True,"licensed":True,"account":{"id":101,"email":"qa@example.invalid","name":"QA"},
           "policy_ack":{"chat":False,"history":False,"update":False,"settings":True},"config_ok":True}
  self.r.request=request;self.r.tick()
  a=self.r.settings()["portal_permissions"]
  self.assertTrue(a["confirmed"]);self.assertTrue(a["settings"])
  self.assertEqual(a["config_state"],"confirmed")
  self.assertEqual(a["config_sent_bytes"],len("preferência de teste".encode()))
  self.assertIn("poll",seen)
  self.r.configure({"action":"remote_settings","enabled":False})
  self.assertFalse(self.r.settings()["remote_settings_saved"])
  # Last confirmed remote state may be true until a new poll; this is not
  # a local permission. An old server cannot provide confirmation.
  self.assertTrue(self.r.settings()["portal_permissions"]["settings"])
  self.assertEqual(self.r.settings()["portal_permissions"]["config_state"],"disabled")
  self.r.request=lambda *a:{"ok":True,"licensed":True,"account":{"id":101,"email":"qa@example.invalid","name":"QA"}}
  self.r.tick()
  self.assertFalse(self.r.settings()["portal_permissions"]["confirmed"])
  self.assertIsNone(self.r.settings()["portal_permissions"]["settings"])
 def test_config_rejection_and_generation_never_claim_success(self):
  self.opt();rec=self.r._record();snapshot=self.r._snapshot(rec)
  ack={"policy_ack":{"chat":False,"history":False,"settings":True,"update":False},"config_ok":False}
  self.r._record_portal_ack(rec,ack,snapshot)
  self.assertEqual(self.r.settings()["portal_permissions"]["config_state"],"rejected")
  rec["generation"]="b"*32;self.r._write(rec)
  self.assertFalse(self.r.settings()["portal_permissions"]["confirmed"])
  self.assertFalse(self.r.settings()["remote_settings_saved"])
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
 def test_remote_appearance_race_preserves_newer_desktop_edit(self):
  self.opt();m=self.r.remote_settings
  values,revision=m.capture()
  rec=self.r._record();self.assertTrue(self.r._process(rec,self.command())["accepted"])
  old=appearance_settings.get(self.e.store)
  real_capture=m.capture
  def capture_then_desktop_edit():
   value,rev=real_capture()
   appearance_settings.save(self.e.store,dict(old["values"],theme="blue"),expected_revision=old["revision"])
   return value,rev
  with patch.object(m,"capture",side_effect=capture_then_desktop_edit):
   with self.assertRaises(StoreError):m.apply(self.rid,self.gen,"appearance",revision,dict(values["appearance"],theme="rose"))
  self.assertEqual(appearance_settings.get(self.e.store)["values"]["theme"],"blue")
 def test_resource_metadata_progress_and_exact_portal_origin(self):
  self.opt();m=self.r.remote_settings
  self.e.resources.status.return_value={"resources":[{"id":"kokoro","title":"Voz neural","state":"not_prepared","approx_mb":200,"can_install":True,"installed":False,"can_repair":False,"path":"PRIVATE_PATH"},{"id":"vision","title":"Visão local","state":"verification_failed","approx_mb":10,"can_install":True,"installed":False,"can_repair":True}]}
  values,revision=m.capture()
  self.assertEqual(values["resources"][0]["installed"],False)
  self.assertEqual(values["resources"][1]["can_repair"],True)
  self.assertFalse(values["resources"][1]["can_install"])
  self.assertIsNone(values["resource_activity"])
  self.assertNotIn("PRIVATE_PATH",json.dumps(values))
  handle="4"*32
  self.e.resources.start=Mock(return_value={"job_id":handle})
  self.e.resources.job_status=Mock(return_value={"id":handle,"resource_id":"kokoro","status":"running","phase":"downloading","progress":41,"progress_scope":"arquivo atual","downloaded_bytes":41,"total_bytes":100,"message":"PRIVATE_PROCESS_PATH"})
  # No portal receipt yet: even an active local resource cannot be mirrored.
  self.assertIsNone(m.capture()[0]["resource_activity"])
  self.receipt("resource_download",revision,{"id":"kokoro"})
  self.assertEqual(self.run_command()["status"],"running")
  self.e.resources.start.assert_called_once_with({"id":"kokoro","approve":True,"approve_install":True})
  view,new_rev=m.capture()
  self.assertEqual(revision,new_rev) # progress never invalidates unrelated edits
  self.assertEqual(view["resource_activity"],{"request_id":self.rid,"id":"kokoro","status":"running","phase":"downloading","progress":41,"scope":"arquivo atual","downloaded_bytes":41,"total_bytes":100})
  self.assertNotIn(handle,json.dumps(view));self.assertNotIn("PRIVATE_PROCESS_PATH",json.dumps(view))
  snap=m.snapshot(self.r._record())
  self.assertIn("41%",snap[0]["progress"]);self.assertNotIn("PRIVATE_PROCESS_PATH",snap[0]["progress"])
  self.e.resources.job_status.return_value=dict(self.e.resources.job_status.return_value,progress=55,downloaded_bytes=55)
  self.assertEqual(m.capture()[0]["resource_activity"]["progress"],55)
  self.e.resources.job_status.return_value=dict(self.e.resources.job_status.return_value,id="5"*32)
  self.assertIsNone(m.capture()[0]["resource_activity"])
  self.e.resources.job_status.return_value=dict(self.e.resources.job_status.return_value,id=handle,resource_id="vision")
  self.assertIsNone(m.capture()[0]["resource_activity"])
  self.e.resources.job_status.return_value=dict(self.e.resources.job_status.return_value,resource_id="kokoro",progress_scope=None)
  self.assertIsNone(m.capture()[0]["resource_activity"]["progress"])
  rec=self.r._record();rec["generation"]="6"*32;self.r._write(rec)
  self.assertIsNone(m.capture()[0]["resource_activity"])
 def test_resource_receipt_terminal_and_redelivery(self):
  self.opt();m=self.r.remote_settings
  self.e.resources.status.return_value={"resources":[{"id":"kokoro","title":"Voz neural","state":"not_prepared","approx_mb":200,"can_install":True}]}
  _,rev=m.capture();handle="7"*32
  self.e.resources.start=Mock(return_value={"job_id":handle})
  self.e.resources.job_status=Mock(return_value={"id":handle,"resource_id":"kokoro","status":"running","phase":"model","progress":10})
  self.receipt("resource_download",rev,{"id":"kokoro"})
  self.run_command()
  rec=self.r._record();self.assertTrue(self.r._process(rec,self.command())["accepted"])
  m.advance(rec);self.assertEqual(self.e.resources.start.call_count,1)
  self.e.resources.job_status.return_value.update(status="cancelled",phase="done",progress=None)
  row=m.snapshot(self.r._record())[0];self.assertEqual(row["status"],"cancelled")
  self.r.configure({"action":"remote_settings","enabled":False})
  self.assertIsNone(m.capture()[0]["resource_activity"])
  self.assertNotIn("config_sync",self.r._snapshot(self.r._record()))
  self.opt();self.assertIsNone(m.capture()[0]["resource_activity"])
 def test_resource_prepare_refuses_unavailable_native_state(self):
  self.opt();m=self.r.remote_settings
  for state in ["ready","needs_attention","verification_failed"]:
   self.e.resources.status.return_value={"resources":[{"id":"kokoro","title":"Voz neural","state":state,"approx_mb":1,"can_install":True}]}
   m.inventory_at=0;self.assertFalse(m.capture()[0]["resources"][0]["can_install"])
  self.e.resources.start=Mock();self.receipt("resource_download",m.capture()[1],{"id":"kokoro"})
  self.assertEqual(self.run_command()["status"],"failed");self.e.resources.start.assert_not_called()
 def test_revoke_preserves_local_and_stops_remote(self):
  self.opt();rec=self.r._record();self.r._process(rec,self.command())
  self.r.configure({"action":"remote_settings","enabled":False})
  self.assertNotIn("config_sync",self.r._snapshot(self.r._record()))
  self.assertEqual(self.r._record()["remote_settings_jobs"][self.rid]["status"],"cancelled")
if __name__=="__main__":unittest.main()
