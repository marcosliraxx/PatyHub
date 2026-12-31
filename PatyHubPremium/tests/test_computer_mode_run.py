"""Actual loopback API with deterministic cross-app operator fixture."""
import tempfile,threading,unittest,json,time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from patyhub.store import Store
from patyhub.engine import Engine
from patyhub.server import HubServer
class ComputerFixture:
 def __init__(self,scope,cancel):self.scope=scope;self.cancel=cancel;self.actions=[]
 def __enter__(self):return self
 def __exit__(self,*a):pass
 def observe(self):return {"apps":[{"id":"app1","name":"Notepad"}],"windows":[]}
 def act(self,a):
  if self.cancel.is_set():raise RuntimeError("cancelled")
  self.actions.append(a)
  return {"ok":True,"observation":{"text":"confirmed","controls":[]}}
class ComputerModeTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name)
  p=self.store.create("provider",{"name":"mock","url":"http://127.0.0.1:1234/v1","adapter":"openai","model":"m","model_cost":"free","timeout":10,"max_tokens":200})
  self.pid=p["id"];self.store.set_secret(self.pid,"synthetic")
  self.calls=[];self.sessions=[];self.release=threading.Event();self.release.set()
  def caller(p,key,system,prompt,cancel):
   self.calls.append(json.loads(prompt));self.release.wait(2)
   return json.dumps({"action":"open_app","id":"app1"} if len(self.calls)==1 else {"action":"done","result":"Aplicativo aberto."})
  self.engine=Engine(self.store,caller=caller)
  def fixture(scope,cancel):
   s=ComputerFixture(scope,cancel);self.sessions.append(s);return s
  self.engine.operator.computer_factory=fixture
  self.server=HubServer(self.engine,Path(__file__).resolve().parents[1]/"web",account_verifier=lambda:True)
  threading.Thread(target=self.server.serve_forever,daemon=True).start()
  self.cid=self.req("/api/chat/create",{})["id"]
 def tearDown(self):
  self.release.set();self.engine.shutdown();self.server.shutdown();self.server.server_close()
  deadline=time.monotonic()+3
  while self.engine.operator.active and time.monotonic()<deadline:time.sleep(.01)
  self.tmp.cleanup()
 def req(self,path,data=None,code=200):
  h={"X-Paty-Token":self.server.token}
  if data is not None:h["Content-Type"]="application/json"
  try:
   with urlopen(Request(self.server.origin+path,headers=h,data=json.dumps(data).encode() if data is not None else None),timeout=5) as r:self.assertEqual(r.status,code);return json.load(r)
  except HTTPError as e:self.assertEqual(e.code,code,e.read());return {}
 def enable(self):
  state=self.req("/api/operator/computer/settings")
  scope={"mode":"computer","roots":[self.tmp.name],"allow_apps":True,"allow_browser":True}
  routes=[{k:p[k] for k in ("id","url","adapter","model","consent_token")} for p in state["providers"]]
  return self.req("/api/operator/computer/settings",{"enabled":True,"scope":scope,"approved_providers":routes})
 def prep(self,code=200):
  return self.req("/api/operator/prepare",{"chat_id":self.cid,"objective":"Abra o editor","scope":{"kind":"computer"}},code)
 def start_data(self,p):
  return {"id":p["id"],"consent_key":p["consent_key"],"standing":True,"approve_egress":False,"approved_providers":[{k:r[k] for k in ("id","url","adapter","model")} for r in p["providers"]]}
 def test_standing_scope_and_actual_loop(self):
  self.prep(400);grant=self.enable();self.assertTrue(grant["standing_approval"])
  p=self.prep();self.assertTrue(p["standing_approval"]);self.assertFalse(self.calls or self.sessions)
  self.req("/api/operator/start",self.start_data(p))
  for _ in range(100):
   d=self.req("/api/operator/"+p["id"])
   if d["status"]!="running":break
   time.sleep(.02)
  self.assertEqual(d["status"],"success",d)
  self.assertEqual(self.sessions[0].actions,[{"action":"open_app","id":"app1"}])
  self.assertEqual(self.calls[-1]["observation"]["text"],"confirmed")
  self.assertTrue(self.req("/api/operator/computer/settings")["standing_approval"])
 def test_local_calculator_uses_no_provider_inference(self):
  from unittest.mock import patch
  self.enable()
  p=self.req("/api/operator/prepare",{"chat_id":self.cid,"objective":"Abra a Calculadora, calcule 12 + 8 e diga o resultado","scope":{"kind":"computer"}})
  with patch("patyhub.local_calculator.run_calculator_task",return_value="Cálculo confirmado na janela real da Calculadora (sem chamada de IA): 20") as local:
   self.req("/api/operator/start",self.start_data(p))
   for _ in range(100):
    d=self.req("/api/operator/"+p["id"])
    if d["status"]!="running":break
    time.sleep(.02)
   self.assertEqual(d["status"],"success",d)
   self.assertTrue(local.called)
   self.assertFalse(self.calls)
 def test_financial_spreadsheet_from_exact_composer_command(self):
  from openpyxl import load_workbook
  desktop=Path(self.tmp.name)/"Desktop";desktop.mkdir()
  state=self.req("/api/operator/computer/settings")
  scope={"mode":"computer","roots":[str(desktop)],"allow_apps":True,"allow_browser":True}
  routes=[{k:p[k] for k in ("id","url","adapter","model","consent_token")} for p in state["providers"]]
  self.req("/api/operator/computer/settings",{"enabled":True,"scope":scope,"approved_providers":routes})
  objective="cria uma planilha excel de controle financeiro e poe na minha area de trabalho"
  self.assertTrue(self.req("/api/command/check",{"text":objective})["local"])
  p=self.req("/api/operator/prepare",{"chat_id":self.cid,"objective":objective,"scope":{"kind":"computer"}})
  self.req("/api/operator/start",self.start_data(p))
  for _ in range(100):
   d=self.req("/api/operator/"+p["id"])
   if d["status"]!="running":break
   time.sleep(.02)
  self.assertEqual(d["status"],"success",d)
  self.assertEqual(d["result_source"],"local_spreadsheet")
  self.assertFalse(self.calls or self.sessions)
  with (desktop/"Controle Financeiro.xlsx").open("rb") as f:
   book=load_workbook(f)
   self.assertEqual(book["Resumo"]["B4"].value,"=B2-B3")
   self.assertEqual(book["Lançamentos"].max_row,501)
   book.close()
 def test_exact_visible_search_routes_before_native_session_or_ai(self):
  from unittest.mock import patch,MagicMock
  from patyhub.local_search import run_search_task
  self.enable()
  objective="Abra o navegador na minha tela, acesse o Google e pesquise por controle financeiro empresarial"
  self.assertTrue(self.req("/api/command/check",{"text":objective})["local"])
  p=self.req("/api/operator/prepare",{"chat_id":self.cid,"objective":objective,"scope":{"kind":"computer"}})
  factory=MagicMock()
  session=factory.return_value.__enter__.return_value
  session.search_public_google.return_value="https://www.google.com/search?q=controle+financeiro+empresarial"
  with patch("patyhub.local_search.run_search_task",side_effect=lambda *args:run_search_task(*args,session_factory=factory,display_seconds=0)):
   self.req("/api/operator/start",self.start_data(p))
   for _ in range(100):
    d=self.req("/api/operator/"+p["id"])
    if d["status"]!="running":break
    time.sleep(.02)
  self.assertEqual(d["status"],"success",d)
  self.assertEqual(d["result_source"],"local_search")
  self.assertFalse(self.calls or self.sessions)
  self.assertEqual(session.search_public_google.call_args.args[0],"controle financeiro empresarial")
 def test_exact_olx_action_routes_to_actual_observed_search(self):
  from unittest.mock import patch,MagicMock
  from patyhub.local_search import run_search_task
  self.enable()
  objective="encontre na olx algum veiculo ate 30 mil"
  self.assertTrue(self.req("/api/command/check",{"text":objective})["local"])
  p=self.req("/api/operator/prepare",{"chat_id":self.cid,"objective":objective,"scope":{"kind":"computer"}})
  factory=MagicMock()
  factory.return_value.__enter__.return_value.search_public_olx.return_value={"entries":[{"title":"Fixture carro","price_text":"R$ 25.000","url":"https://pa.olx.com.br/carro-123456"}]}
  with patch("patyhub.local_search.run_search_task",side_effect=lambda *args:run_search_task(*args,session_factory=factory,display_seconds=0)):
   self.req("/api/operator/start",self.start_data(p))
   for _ in range(100):
    d=self.req("/api/operator/"+p["id"])
    if d["status"]!="running":break
    time.sleep(.02)
  self.assertEqual(d["status"],"success",d)
  self.assertEqual(d["result_source"],"local_search")
  self.assertFalse(self.calls or self.sessions)
  self.assertIn("Fixture carro",d["result"])
  self.assertIn("R$ 25.000",d["result"])
  self.assertIn("pe=30000",factory.call_args.args[0]["start_url"])
 def test_olx_google_failure_reports_partial_evidence_not_success(self):
  from unittest.mock import patch,MagicMock
  from patyhub.local_search import run_search_task
  from patyhub.operator_tools import OperatorError
  self.enable()
  objective="encontre na olx algum veiculo ate 30 mil"
  p=self.req("/api/operator/prepare",{"chat_id":self.cid,"objective":objective,"scope":{"kind":"computer"}})
  olx,google,bing=MagicMock(),MagicMock(),MagicMock()
  olx.__enter__.side_effect=OperatorError("OLX indisponível")
  google.__enter__.return_value.search_public_google.side_effect=OperatorError("A página de resultados não foi confirmada.")
  bing.__enter__.return_value.search_public_bing.return_value="https://www.bing.com/search?q=site%3Aolx.com.br"
  bing.__enter__.return_value.observed_site_links.return_value=[{"title":"Anúncio não verificado","url":"https://pa.olx.com.br/autos/carro-123456"}]
  factory=MagicMock(side_effect=[olx,google,bing])
  with patch("patyhub.local_search.run_search_task",side_effect=lambda *args:run_search_task(*args,session_factory=factory,display_seconds=0)):
   self.req("/api/operator/start",self.start_data(p))
   for _ in range(100):
    d=self.req("/api/operator/"+p["id"])
    if d["status"]!="running":break
    time.sleep(.02)
  self.assertEqual(d["status"],"partial",d)
  self.assertTrue(d["result"].startswith("Pesquisa parcial:"))
  self.assertIn("https://pa.olx.com.br/autos/carro-123456",d["result"])
  self.assertIn("não verifiquei os preços",d["result"])
  self.assertFalse(self.calls or self.sessions)
 def test_key_change_requires_renewal(self):
  self.enable();p=self.prep();self.store.set_secret(self.pid,"changed")
  self.req("/api/operator/start",self.start_data(p),400)
  self.assertFalse(self.req("/api/operator/computer/settings")["standing_approval"])
 def test_revoke_cancels_and_discards_late_action(self):
  self.enable();p=self.prep();self.release.clear();self.req("/api/operator/start",self.start_data(p))
  deadline=time.monotonic()+2
  while not self.calls and time.monotonic()<deadline:time.sleep(.01)
  self.assertTrue(self.calls)
  self.req("/api/operator/computer/settings",{"enabled":False});self.release.set();time.sleep(.1)
  self.assertEqual(self.req("/api/operator/"+p["id"])["status"],"cancelled")
  self.assertFalse(self.sessions[0].actions);self.prep(400)
if __name__=="__main__":unittest.main()
