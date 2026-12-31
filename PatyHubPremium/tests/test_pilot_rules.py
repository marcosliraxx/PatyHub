"""One pilot grant, separately enforced exclusions, and no-AI local paths."""
from pathlib import Path
from tempfile import TemporaryDirectory
import threading,time,unittest
from unittest.mock import patch,Mock
from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.computer_mode import _folder,_scan_folder,OperatorError
from patyhub.chat import ChatError
from patyhub import local_commands

class PilotRulesTests(unittest.TestCase):
 def setUp(self):
  self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)/"Desktop";self.root.mkdir()
  self.block=self.root/"Personal";self.block.mkdir();(self.block/"private-target.txt").write_text("secret")
  (self.root/"public-target.txt").write_text("public")
  self.e=Engine(Store(Path(self.tmp.name)/"profile"));self.e.account_access_required=True;self.e.account_access=lambda:True
  self.scope={"mode":"computer","roots":[str(self.root)],"allow_apps":True,"allow_browser":True}
  self.cid=self.e.chat.create("test")
 def tearDown(self):
  self.e.shutdown();self.tmp.cleanup()
 def grant(self):
  current=self.e.computer_consent.current()
  return self.e.computer_consent.save({"enabled":True,"scope":self.scope,
       "rules_revision":current["rules"]["revision"],"approved_providers":[{k:p[k] for k in ("id","url","adapter","model","consent_token")} for p in current["providers"]]})
 def test_rules_are_separate_and_enforced_at_both_paths(self):
  self.assertTrue(self.grant()["local_approval"])
  changed=self.e.computer_consent.save({"rules":{"excluded_roots":[str(self.block)],"block_apps":False,"block_browser":True}})
  self.assertFalse(changed["enabled"]);self.assertFalse(changed["local_approval"])
  effective=self.grant()["scope"]
  self.assertFalse(effective["allow_browser"]);self.assertTrue(effective["allow_apps"])
  self.assertEqual(effective["excluded_roots"],[str(self.block)])
  with self.assertRaises(OperatorError):_folder(effective,str(self.block))
  self.assertNotIn("Personal",repr(_scan_folder(effective,str(self.root))))
  found=local_commands.run_command(local_commands.parse_command("localize arquivos target"),effective,threading.Event(),lambda:None)
  self.assertIn("public-target",found);self.assertNotIn("private-target",found)
  with self.assertRaises(OperatorError):local_commands.run_command(local_commands.parse_command("abra o google.com"),effective,threading.Event(),lambda:None)
  # An old confirmation after a rule edit cannot restore a broader grant.
  with self.assertRaises(ChatError):self.e.computer_consent.save({"enabled":True,"scope":self.scope,"rules_revision":"","approved_providers":[]})
 def test_block_apps_calc_without_provider_receipt(self):
  current=self.grant();self.assertTrue(current["local_approval"]);self.assertEqual(current["providers"],[])
  prep=self.e.operator.prepare({"chat_id":self.cid,"scope":{"kind":"computer"},"objective":"Abra a Calculadora, calcule 12 + 8 e diga o resultado"})
  self.assertTrue(prep["local_only"]);self.assertTrue(prep["standing_approval"]);self.assertEqual(prep["providers"],[])
  class Fixture:
   def __init__(self,scope,cancel):self.scope=scope
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def observe(self):return {}
  self.e.operator.computer_factory=Fixture
  with patch("patyhub.local_calculator.run_calculator_task",return_value="Resultado confirmado em fixture: 20") as calc,patch.object(self.e.model_pool,"call",side_effect=AssertionError("no egress")):
   self.e.operator.start({"id":prep["id"],"consent_key":prep["consent_key"],"standing":True,"approved_providers":[]})
   end=time.monotonic()+3
   while time.monotonic()<end and self.e.operator.detail(prep["id"])["status"]=="running":time.sleep(.01)
   self.assertEqual(self.e.operator.detail(prep["id"])["status"],"success")
   calc.assert_called_once()
  with self.assertRaises(ChatError):self.e.operator.prepare({"chat_id":self.cid,"scope":{"kind":"computer"},"objective":"Abra o editor e invente uma tarefa desconhecida"})
 def test_rule_change_cancels_prepared_action_and_blocks_future_folder(self):
  self.grant()
  p=self.e.operator.prepare({"chat_id":self.cid,"scope":{"kind":"computer"},"objective":"crie pasta Projetos na área de trabalho"})
  future=self.root/"Projetos"
  self.e.computer_consent.save({"rules":{"excluded_roots":[str(future)],"block_apps":False,"block_browser":False}})
  with self.assertRaises(ChatError):self.e.operator.start({"id":p["id"],"consent_key":p["consent_key"],"standing":True,"approved_providers":[]})
  scope=self.grant()["scope"]
  # The folder does not yet exist; its exclusion still blocks creation.
  with patch.object(local_commands,"os",Mock(wraps=local_commands.os)) as fake_os:
   fake_os.name="nt"
   with self.assertRaises(OperatorError):local_commands.run_command(local_commands.parse_command("crie pasta Projetos na área de trabalho"),scope,threading.Event(),lambda:None)
  self.assertFalse(future.exists())
 def test_default_basic_grant_is_narrow_revocable_and_separate(self):
  c=self.e.computer_consent.current()
  self.assertTrue(c["basic_enabled"]);self.assertFalse(c["local_approval"])
  objective="Abra a Calculadora, calcule 12 + 8 e diga o resultado"
  from patyhub.intent import command_route
  self.assertTrue(command_route(objective)["basic"])
  for unsafe in ("Abra documentos","Abra Google.com","Crie uma pasta Projetos na área de trabalho","Abra o Paint e depois abra documentos"):
   self.assertFalse(command_route(unsafe).get("basic",False))
   with self.assertRaises(ChatError):self.e.operator.prepare({"chat_id":self.cid,"scope":{"kind":"basic"},"objective":unsafe})
  with self.assertRaises(ChatError):self.e.operator.prepare({"chat_id":self.cid,"scope":{"kind":"computer"},"objective":objective})
  prep=self.e.operator.prepare({"chat_id":self.cid,"scope":{"kind":"basic"},"objective":objective})
  self.assertTrue(prep["local_only"]);self.assertTrue(prep["standing_approval"]);self.assertEqual(prep["providers"],[])
  self.assertEqual(prep["scope"],{"mode":"computer","roots":[],"allow_apps":True,"allow_browser":False})
  class Fixture:
   def __init__(self,scope,cancel):self.scope=scope
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def observe(self):return {}
  self.e.operator.computer_factory=Fixture
  with patch("patyhub.local_calculator.run_calculator_task",return_value="Resultado verificado em fixture: 20") as calc,patch.object(self.e.model_pool,"call",side_effect=AssertionError("no egress")):
   self.e.operator.start({"id":prep["id"],"consent_key":prep["consent_key"],"standing":True,"approved_providers":[]})
   end=time.monotonic()+3
   while time.monotonic()<end and self.e.operator.detail(prep["id"])["status"]=="running":time.sleep(.01)
   self.assertEqual(self.e.operator.detail(prep["id"])["status"],"success")
   calc.assert_called_once()
  prep=self.e.operator.prepare({"chat_id":self.cid,"scope":{"kind":"basic"},"objective":objective})
  self.e.computer_consent.save({"basic_enabled":False})
  with self.assertRaises(ChatError):self.e.operator.start({"id":prep["id"],"consent_key":prep["consent_key"],"standing":True,"approved_providers":[]})
  self.e.computer_consent.save({"basic_enabled":True})
  self.e.computer_consent.save({"rules":{"excluded_roots":[],"block_apps":True,"block_browser":False}})
  self.assertFalse(self.e.computer_consent.current()["basic_enabled"])
if __name__=="__main__":unittest.main()
