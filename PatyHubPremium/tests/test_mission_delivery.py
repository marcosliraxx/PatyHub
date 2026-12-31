"""Exercise real generated deliveries through mission prepare/start/approval."""
import hashlib,json,tempfile,threading,time,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from patyhub.engine import Engine,EngineError
from patyhub.store import Store
from patyhub.actions import ActionError,preview_action
from patyhub.providers import ProviderError

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.calls=[]
        def caller(p,key,system,prompt,cancel):
            self.calls.append(prompt);return "Conteúdo sintético e verificável para este exemplo."
        self.e=Engine(Store(Path(self.tmp.name)/"data"),caller=caller)
        self.p=self.e.provider_save({"name":"Fixture","url":"https://example.invalid/v1","adapter":"openai","model":"mock","model_mode":"manual","secret":"synthetic"})
    def tearDown(self):
        self.e.shutdown();self.tmp.cleanup()
    def prepare(self,objective,workspace=None):
        p=self.e.mission_quick_prepare(objective,workspace_override=str(workspace) if workspace else None)
        return p["id"],[{k:r[k] for k in ("id","url","model","adapter")} for r in p["providers"]]
    def start(self,id,objective,providers):
        self.e.start(id,objective,True,providers)
        deadline=time.monotonic()+6
        while id in self.e.active and time.monotonic()<deadline:time.sleep(.01)
        self.assertNotIn(id,self.e.active)
        return self.e.mission_detail(id)
    def test_real_finance_workbook_and_verified_digest_without_llm(self):
        objective="Crie uma planilha de controle financeiro"
        mid,providers=self.prepare(objective);m=self.start(mid,objective,providers)
        self.assertEqual(m["status"],"concluida",m["events"])
        self.assertFalse(self.calls)
        action=m["actions"][-1];evidence=action["evidence"]
        path=Path(m["workspace"])/action["caminho"]
        self.assertTrue(evidence["validated"])
        self.assertEqual(evidence["sha256"],hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(evidence["bytes"],path.stat().st_size)
        self.assertEqual(evidence["format"],"XLSX")
        self.assertEqual(m["changed"],[path.name])
        from openpyxl import load_workbook
        wb=load_workbook(path,data_only=False)
        self.assertIn("Resumo",wb.sheetnames);self.assertIn("Lançamentos",wb.sheetnames)
        self.assertEqual(wb["Resumo"]["B4"].value,"=B2-B3")
        wb.close()
    def test_explicit_macro_free_version_is_real_xlsx_not_vba(self):
        obj="Crie uma planilha de controle financeiro sem macros"
        mid,providers=self.prepare(obj);m=self.start(mid,obj,providers)
        self.assertEqual(m["status"],"concluida",m["events"])
        self.assertEqual(m["actions"][-1]["evidence"]["format"],"XLSX")
        self.assertTrue((Path(m["workspace"])/m["changed"][0]).is_file())
        self.assertFalse(self.calls)
        obj="Crie uma planilha de controle financeiro com VBA"
        mid,providers=self.prepare(obj);m=self.start(mid,obj,providers)
        self.assertEqual(m["status"],"falhou")
        self.assertFalse(list(Path(m["workspace"]).iterdir()))

    def test_invalid_syntax_never_marks_task_complete(self):
        def caller(p,key,system,prompt,cancel):
            if "diretor/coordenador" in system:return json.dumps({"mensagem":"Plano","tarefas":[]})
            if "especialista" in system:return "Relatório de teste"
            return json.dumps({"mensagem":"Propostas","acoes":[
                {"tipo":"criar","caminho":"sample.py","conteudo":"def bad(:"},
                {"tipo":"validar","caminho":"sample.py"}]})
        self.e.caller=caller
        obj="Crie um arquivo Python e valide"
        mid,providers=self.prepare(obj);m=self.start(mid,obj,providers)
        self.assertEqual(m["status"],"falhou",m["events"])
        self.assertEqual(m["actions"][0]["status"],"concluida")
        self.assertTrue(m["actions"][0]["evidence"]["validated"])
        self.assertEqual(m["actions"][1]["status"],"bloqueada")
        self.assertIn("Sintaxe inválida",m["actions"][1]["resultado"])

    def test_word_sections_are_real_docx(self):
        objective="Crie um documento Word sobre gestão de projetos"
        mid,providers=self.prepare(objective);m=self.start(mid,objective,providers)
        self.assertEqual(m["status"],"concluida",m["events"])
        self.assertEqual(len(self.calls),3)
        a=m["actions"][-1];path=Path(m["workspace"])/a["caminho"]
        self.assertEqual(a["evidence"]["format"],"DOCX")
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            xml=z.read("word/document.xml").decode()
            self.assertIn("Conteúdo sintético",xml)
            self.assertIn("Conclusão",xml)
    def test_manual_workspace_requires_approval_and_rejection_is_not_success(self):
        workspace=Path(self.tmp.name)/"project";workspace.mkdir()
        obj="Crie uma planilha de controle financeiro"
        mid,prov=self.prepare(obj,workspace);m=self.start(mid,obj,prov)
        self.assertEqual(m["status"],"aguardando_acoes")
        self.assertFalse(list(workspace.iterdir()))
        aid=m["actions"][-1]["id"]
        self.e.reject(mid,aid)
        self.assertEqual(self.e.mission_detail(mid)["status"],"falhou")
        self.assertFalse(list(workspace.iterdir()))
        mid,prov=self.prepare(obj,workspace);m=self.start(mid,obj,prov)
        aid=m["actions"][-1]["id"];preview=self.e.preview(mid,aid)
        self.e.execute(mid,aid,True,preview["hash"])
        self.assertEqual(self.e.mission_detail(mid)["status"],"concluida")
    def test_external_destination_stays_unfulfilled(self):
        obj="Crie uma planilha de controle financeiro na minha área de trabalho"
        mid,prov=self.prepare(obj);m=self.start(mid,obj,prov)
        self.assertTrue(m["delivery_incomplete"])
        self.assertEqual(m["status"],"falhou")
        self.assertTrue((Path(m["workspace"])/m["changed"][0]).exists())
        self.assertTrue(m["actions"][-1]["evidence"]["validated"])
    def test_invalid_generator_fails_without_file_and_new_run_can_recover(self):
        obj="Crie uma planilha de controle financeiro"
        mid,prov=self.prepare(obj)
        with patch("patyhub.spreadsheets.financial_workbook",return_value=b"not office"):
            m=self.start(mid,obj,prov)
        self.assertEqual(m["status"],"falhou",m["events"])
        self.assertFalse(list(Path(m["workspace"]).iterdir()))
        self.assertEqual(m["actions"][-1]["status"],"bloqueada")
        prepared=self.e.mission_prepare(mid)
        prov=[{k:r[k] for k in ("id","url","model","adapter")} for r in prepared["providers"]]
        m=self.start(mid,obj,prov)
        self.assertEqual(m["status"],"concluida",m["events"])
        self.assertEqual(len(m["changed"]),1)
        self.assertEqual(m["actions"][0]["status"],"bloqueada")
    def test_binary_impostor_rejected_and_cannot_escape_path(self):
        workspace=Path(self.tmp.name)/"project";workspace.mkdir()
        with self.assertRaises(ActionError):preview_action(str(workspace),{"tipo":"criar","caminho":"fake.xlsx","conteudo":"texto"})
        with self.assertRaises(ActionError):preview_action(str(workspace),{"tipo":"criar","caminho":"../escaped.xlsx","conteudo":"descrição","artifact_spec":{"kind":"finance_xlsx"}})
    def test_manual_artifact_injection_cannot_activate_generator(self):
        objective="Crie um arquivo"
        mid,_=self.prepare(objective)
        with self.assertRaises(EngineError):
            self.e.add_manual(mid,{"tipo":"criar","caminho":"fake.xlsx","conteudo":"texto","artifact_spec":{"kind":"finance_xlsx"}})
        aid=self.e.add_manual(mid,{"tipo":"criar","caminho":"plain.txt","conteudo":"texto","artifact_spec":{"kind":"finance_xlsx"}})
        _,action=self.e._get_action(mid,aid)
        self.assertNotIn("artifact_spec",action)
        self.assertFalse(list(Path(self.e.mission_detail(mid)["workspace"]).iterdir()))
    def test_external_destination_not_complete_after_manual_approval_or_rejection(self):
        root=Path(self.tmp.name)/"project";root.mkdir()
        obj="Crie uma planilha de controle financeiro na minha área de trabalho"
        for approve in (True,False):
            mid,prov=self.prepare(obj,root);m=self.start(mid,obj,prov)
            self.assertEqual(m["status"],"aguardando_acoes")
            self.assertTrue(m["delivery_incomplete"])
            aid=m["actions"][-1]["id"]
            if approve:
                preview=self.e.preview(mid,aid);self.e.execute(mid,aid,True,preview["hash"])
            else:self.e.reject(mid,aid)
            self.assertEqual(self.e.mission_detail(mid)["status"],"falhou")
        self.assertEqual(len(list(root.iterdir())),1)
    def test_revoke_unattended_grant_during_generation(self):
        from patyhub.autonomy import AutonomyService,KIND
        entered=threading.Event();release=threading.Event()
        def caller(p,key,system,prompt,cancel):
            entered.set();release.wait(2);return "Texto que não será entregue."
        self.e.caller=caller
        queue=AutonomyService(self.e,autostart=False)
        self.e.autonomy=queue
        try:
            config=queue.configuration()
            self.e.consent.save({"enabled":True,"approved_providers":config["route_confirmation"]})
            config=queue.configuration()
            queue.configure({"approve":True,"enabled":True,"approved_providers":config["route_confirmation"]})
            j=queue.enqueue({"objective":"Crie um documento Word sobre gestão de projetos","kind":"mission"})
            queue.tick();self.assertTrue(entered.wait(2))
            queue.configure({"approve":True,"enabled":False});release.set()
            deadline=time.monotonic()+3
            while self.e.active and time.monotonic()<deadline:time.sleep(.01)
            self.assertFalse(self.e.active);queue.tick()
            job=self.e.store.get(KIND,j["id"]);m=self.e.mission_detail(job["mission_id"])
            self.assertEqual(m["status"],"cancelada")
            self.assertFalse(m["actions"]);self.assertFalse(list(Path(m["workspace"]).iterdir()))
        finally:release.set();queue.shutdown()
    def test_document_failure_no_partial_success_file(self):
        def caller(p,key,system,prompt,cancel):
            if "Conclusão" in prompt:raise ProviderError("Falha sintética")
            return "Seção pronta."
        self.e.caller=caller
        mid,prov=self.prepare("Crie um documento Word sobre gestão de projetos")
        m=self.start(mid,"Crie um documento Word sobre gestão de projetos",prov)
        self.assertEqual(m["status"],"falhou")
        self.assertFalse(list(Path(m["workspace"]).iterdir()))

if __name__=="__main__":unittest.main()
