"""No network, no microphones, no screen capture. Tests local resource contracts."""
import tempfile
from pathlib import Path
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from patyhub.resource_manager import ResourceManager, ResourceError, _download_plan, _slot, _env, local_voice_runtime, local_vision_runtime, hardware


class ResourceManagerTest(unittest.TestCase):
    def manager(self,root):
        engine=SimpleNamespace(store=SimpleNamespace(directory=Path(root)),closing=False,ollama=Mock())
        import threading
        engine.ollama.lock=threading.RLock();engine.ollama.job=None
        engine.ollama.status.return_value={'configured':True,'state':'ready','installed':True,'can_install':True,'models':[{'id':'local','size':1}]}
        return ResourceManager(engine)

    def done(self,manager):
        for _ in range(200):
            result=manager.status()['job']
            if result and result['status']!='running':return result
            time.sleep(.01)
        self.fail('job did not finish')

    def test_dry_detection_and_opt_in(self):
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root)
            rows={x['id']:x for x in mgr.status()['resources']}
            self.assertEqual(rows['ollama']['state'],'ready')
            self.assertFalse(rows['vision']['installed'])
            self.assertFalse((Path(root)/'Resources').exists())
            self.assertIsNone(local_voice_runtime(root))
            self.assertIsNone(local_vision_runtime(root))
            for data in ({'id':'vision'}, {'id':'anything','approve':True}, {'id':'ollama','approve':'true'}):
                with self.assertRaises(ResourceError):mgr.start(data)
            mgr.engine.ollama.start.assert_not_called()
            self.assertIn('disk_free_bytes',hardware(root))

    def test_ollama_reuses_setup_and_approval(self):
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root)
            mgr.engine.ollama.start.return_value='existing-job'
            mgr.engine.ollama.job_status.return_value={'status':'success','progress':100,'message':'local','phase':'done'}
            response=mgr.start({'id':'ollama','approve':True,'approve_install':False})
            self.assertEqual(response['job_id'],response['id'])
            self.assertEqual(self.done(mgr)['status'],'success')
            mgr.engine.ollama.start.assert_called_once_with(approve=True,approve_install=False)
            mgr.engine.ollama.job_status.assert_called_once_with('existing-job')

    def test_cancel_worker(self):
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root)
            def install(id,job,deadline):
                while True:
                    mgr._check(job,deadline)
                    time.sleep(.01)
            mgr._install=install
            with patch('patyhub.resource_manager._compatible',return_value=True),patch('patyhub.resource_manager.hardware',return_value={'disk_free_bytes':10**12,'ram_bytes':10**12}):
                jid=mgr.start({'id':'vision','approve':True})['job_id']
                with self.assertRaises(ResourceError):mgr.start({'id':'vision','approve':True})
                mgr.cancel({'job_id':jid})
                self.assertEqual(self.done(mgr)['status'],'cancelled')

    def test_gate_and_external_ollama_busy(self):
        with tempfile.TemporaryDirectory() as root:
            m=self.manager(root)
            m.engine.account_access_required=True;m.engine.account_access=lambda:False
            with self.assertRaises(ResourceError):m.start({'id':'ollama','approve':True})
            m.engine.account_access=lambda:True
            m.engine.ollama.job={'id':'prior','status':'running'}
            self.assertTrue(m.busy())
            with self.assertRaises(ResourceError):m.start({'id':'ollama','approve':True})
            m.cancel_all();m.engine.ollama.job_status.assert_called_with('prior',cancel=True)
            m.engine.ollama.job=None;self.assertFalse(m.busy())

    def test_plan_integrity_and_origin(self):
        valid={'metadata':{'name':'Pillow','version':'12.2.0'},'download_info':{'url':'https://files.pythonhosted.org/packages/abc/pillow-12.2.0-cp312-cp312-win_amd64.whl','archive_info':{'hashes':{'sha256':'a'*64}}},'is_direct':False,'is_yanked':False}
        self.assertEqual(_download_plan({'install':[valid]})[0][0:2],('Pillow','12.2.0'))
        for patch_info in ({'url':'https://example.invalid/pillow.whl'},{'url':'https://files.pythonhosted.org/packages/pillow.tar.gz'},{'archive_info':{'hashes':{'sha256':'bogus'}}}):
            bad=json.loads(json.dumps(valid));bad['download_info'].update(patch_info)
            with self.assertRaises(ResourceError):_download_plan({'install':[bad]})
        with self.assertRaises(ResourceError):_download_plan({'install':[valid,valid]})

    def test_path_escape_and_env(self):
        with tempfile.TemporaryDirectory() as root,tempfile.TemporaryDirectory() as other:
            r=Path(root)/'Resources'
            try:r.symlink_to(other,target_is_directory=True)
            except OSError:return
            with self.assertRaises(ResourceError):_slot(root,'vision')
        with patch.dict('os.environ',{'HF_TOKEN':'secret','PIP_INDEX_URL':'https://untrusted.invalid','PYTHONPATH':'fake'}):
            e=_env(Path('/tmp/slot'),offline=True)
            self.assertNotIn('HF_TOKEN',e);self.assertNotIn('PIP_INDEX_URL',e);self.assertNotIn('PYTHONPATH',e)
            self.assertEqual(e['HF_HUB_OFFLINE'],'1')

if __name__=='__main__':unittest.main()
