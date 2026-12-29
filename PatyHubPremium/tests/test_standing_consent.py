import tempfile,unittest,threading,json,time
from patyhub.store import Store
from patyhub.engine import Engine,parse_json
from patyhub.chat import ChatError
class StandingTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.store=Store(self.temp.name)
  p=self.store.create("provider",{"name":"mock","url":"http://127.0.0.1:1234/v1","adapter":"openai","model":"m","model_cost":"free","timeout":10,"max_tokens":200})
  self.store.set_secret(p["id"],"test-synthetic");self.pid=p["id"];self.engine=Engine(self.store,caller=lambda *args:'{"message":"Olá"}')
  self.exact=[{k:p[k] for k in ("id","url","adapter","model")}]
 def tearDown(self):
  self.engine.shutdown();self.temp.cleanup()
 def grants(self):
  return self.engine.consent.decorate(self.exact)
 def test_grant_revoke_persist_and_credential_change(self):
  pairs=[self.engine._provider_snapshot(self.pid)]
  self.assertFalse(self.engine.consent.allowed(pairs))
  self.engine.consent.save({"enabled":True,"approved_providers":self.grants()})
  self.assertTrue(self.engine.consent.allowed(pairs))
  second=Engine(self.store);self.assertTrue(second.consent.allowed([second._provider_snapshot(self.pid)]));second.shutdown()
  old_grant=self.grants()
  self.store.set_secret(self.pid,"new-synthetic")
  with self.assertRaises(ValueError):self.engine.consent.save({"enabled":True,"approved_providers":old_grant})
  self.assertFalse(self.engine.consent.allowed([self.engine._provider_snapshot(self.pid)]))
  self.store.set_secret(self.pid,"test-synthetic")
  self.assertFalse(self.engine.consent.allowed([self.engine._provider_snapshot(self.pid)]))
  self.engine.consent.save({"enabled":True,"approved_providers":self.grants()})
  self.engine.consent.save({"enabled":False,"approved_providers":self.exact})
  self.assertFalse(self.engine.consent.allowed([self.engine._provider_snapshot(self.pid)]))
 def test_chat_standing_still_validates_exact_roster(self):
  cid=self.engine.chat.create()
  self.engine.consent.save({"enabled":True,"approved_providers":self.grants()})
  p=self.engine.chat.prepare(cid,"hello")
  self.assertTrue(p["standing_approval"])
  d={"id":cid,"text":"hello","standing":True,"consent_key":p["consent_key"],"approved_providers":self.exact}
  self.engine.consent.save({"enabled":False,"approved_providers":self.exact})
  with self.assertRaises(ChatError):self.engine.chat.send(d)
 def test_manager_recovers_malformed_planner(self):
  calls=[]
  def caller(p,key,system,prompt,cancel):
   calls.append(system)
   if "diretor/coordenador" in system:
    if "Corrija" not in system:return "não devolveu JSON"
    return '{"mensagem":"Plano corrigido","tarefas":[{"id":[],"nome":"Especialista","papel":"Analisar","objetivo":"Organizar"}]}'
   if "coordenador final" in system:return '{"mensagem":"Síntese válida","acoes":[]}'
   return "Relatório real da chamada simulada"
  self.engine.caller=caller
  p=self.engine.mission_quick_prepare("Organizar projetos")
  self.engine.start(p["id"],"Organizar projetos",True,self.exact)
  deadline=time.monotonic()+4
  while p["id"] in self.engine.active and time.monotonic()<deadline:time.sleep(.02)
  m=self.engine.mission_detail(p["id"])
  self.assertEqual(m["status"],"concluida",m)
  self.assertEqual(len(m["runs"]),1)
  self.assertTrue(any("Corrija" in x for x in calls))
 def test_wrapped_schema_and_unhashable_id(self):
  self.assertEqual(parse_json('Resposta: {"mensagem":"ok","tarefas":[]}'),{"mensagem":"ok","tarefas":[]})
  self.assertEqual(parse_json('{"mensagem":'),{})
if __name__=="__main__":unittest.main()
