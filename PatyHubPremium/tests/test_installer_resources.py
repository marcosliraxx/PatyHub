import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from patyhub.installer_resources import CORE,prepare,main


class InstallerResourcesTests(unittest.TestCase):
    def test_no_consent_no_install(self):
        with patch("patyhub.installer_resources.prepare") as install:
            with self.assertRaises(SystemExit):main([])
            install.assert_not_called()

    def test_prepare_sequential_and_preserve_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            existing=root/"keep.txt";existing.write_text("dados")
            calls=[];lines=[]
            class Manager:
                def __init__(self,engine):
                    assert engine.store.directory==root
                    assert not hasattr(engine,"provider")
                    self.job=None
                def start(self,data):
                    assert self.job is None
                    assert data=={"id":data["id"],"approve":True}
                    self.job=data["id"];calls.append(self.job)
                    self.n=0
                    return {"job_id":self.job}
                def job_status(self,id):
                    assert self.job==id
                    self.n+=1
                    if self.n==1:return {"status":"pending","progress":32,"progress_scope":"arquivo atual","message":"Baixando"}
                    self.job=None
                    return {"status":"success","progress":100,"message":"Pronto"}
            self.assertEqual(prepare(root,emit=lines.append,manager_factory=Manager,wait=lambda _:None),0)
            self.assertEqual(calls,list(CORE));self.assertTrue(any("arquivo atual · 32%" in x for x in lines))
            self.assertTrue(lines[-1].endswith("verificados."))
            self.assertEqual(existing.read_text(),"dados")

    def test_failure_is_reported_not_hidden_and_other_resources_continue(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines=[];m=Mock()
            m.start.side_effect=[{"job_id":"one"},{"job_id":"two"},{"job_id":"three"}]
            m.job_status.side_effect=[{"status":"failed","message":"Sem espaço"},{"status":"success"},{"status":"success"}]
            self.assertEqual(prepare(Path(tmp),emit=lines.append,manager_factory=lambda _:m,wait=lambda _:None),12)
            self.assertEqual(m.start.call_count,3)
            self.assertTrue(any("Sem espaço" in x for x in lines));self.assertIn("pendente",lines[-1])

    def test_windows_installer_uses_same_one_consent(self):
        ps=(Path(__file__).resolve().parents[1]/"Instalador.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("IA local + voz + visão",ps)
        self.assertIn("if($ollama.Checked){",ps)
        self.assertIn("Invoke-OllamaHelper $venv '--approved-install'",ps)
        self.assertIn("patyhub.installer_resources",ps)
        self.assertIn("Alguns recursos locais ficaram pendentes",ps)

if __name__=="__main__":unittest.main()
