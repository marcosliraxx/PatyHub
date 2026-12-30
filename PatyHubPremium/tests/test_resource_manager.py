"""No network, no microphones, no screen capture. Tests local resource contracts."""
import tempfile
from pathlib import Path
import json
import hashlib
import io
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from patyhub.resource_manager import ResourceManager, ResourceError, _download_plan, _validate_requirements, _slot, _env, local_voice_runtime, local_vision_runtime, hardware


class ResourceManagerTest(unittest.TestCase):
    def manager(self,root):
        engine=SimpleNamespace(store=SimpleNamespace(directory=Path(root)),closing=False,ollama=Mock())
        import threading
        engine.ollama.lock=threading.RLock();engine.ollama.job=None
        engine.ollama.status.return_value={'configured':True,'native_ready':True,'selected_model':'qwen3.5:2b','state':'ready','installed':True,'can_install':True,'models':[{'id':'local','size':1}]}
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
            mgr.engine.ollama.start.assert_called_once_with(approve=True,approve_install=False,native_default=True)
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

    def test_lightweight_progress_survives_drawer_and_ollama_stages(self):
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root)
            mgr.engine.ollama.job={'id':'a','status':'running','phase':'downloading','message':'Baixando llama3.2:1b','progress':0,'cancel':threading.Event(),'approve_install':True}
            progress=mgr.progress()
            self.assertEqual(progress['job']['source'],'ollama')
            self.assertTrue(progress['busy']);self.assertIsNone(progress['job']['progress'])
            self.assertNotIn('approve_install',progress['job']);self.assertNotIn('cancel',progress['job'])
            mgr.engine.ollama.job.update(message='Ollama: camada do modelo 51% (51/100 MiB)',progress=51)
            progress=mgr.progress();self.assertEqual(progress['job']['progress'],51)
            self.assertEqual(progress['job']['progress_scope'],'camada do modelo')
            mgr.job={'id':'b','resource_id':'kokoro','status':'running','progress':None,'cancel':threading.Event(),'approve_install':False}
            progress=mgr.progress();self.assertEqual(progress['job']['id'],'b')
            mgr.engine.ollama.status.assert_not_called()

    def test_package_percentage_measured_from_content_length(self):
        class Response(io.BytesIO):
            status=200
            def geturl(self):return 'https://files.pythonhosted.org/packages/a/test.whl'
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root);data=b'a'*240000;digest=hashlib.sha256(data).hexdigest();job={'cancel':threading.Event()}
            response=Response(data);response.headers={'Content-Length':str(len(data))}
            opener=Mock();opener.open.return_value=response
            with patch('patyhub.resource_manager.build_opener',return_value=opener):
                mgr._fetch(response.geturl(),Path(root)/'test.whl',digest,job,time.monotonic()+10,len(data)+1)
            self.assertEqual(job['progress'],100);self.assertEqual(job['total_bytes'],len(data));self.assertEqual(job['downloaded_bytes'],len(data));self.assertEqual(job['progress_scope'],'arquivo atual')
            mgr._update(job,phase='installing',progress=None)
            self.assertNotIn('progress_scope',job);self.assertNotIn('total_bytes',job)
            response=Response(data);response.headers={};opener.open.return_value=response
            with patch('patyhub.resource_manager.build_opener',return_value=opener):
                mgr._fetch(response.geturl(),Path(root)/'no-length.whl',digest,job,time.monotonic()+10,len(data)+1)
            self.assertIsNone(job['progress'])

    def test_voice_download_percentage_cumulative(self):
        class Response(io.BytesIO):
            status=200
            def geturl(self):return self.url
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root);a=b'a'*100;b=b'b'*20
            files={'a.bin':(hashlib.sha256(a).hexdigest(),len(a)),'b.bin':(hashlib.sha256(b).hexdigest(),len(b))}
            opener=Mock();first=Response(a);second=Response(b)
            from patyhub.resource_manager import KOKORO_SOURCE
            first.url=KOKORO_SOURCE+'a.bin';second.url=KOKORO_SOURCE+'b.bin';opener.open.side_effect=[first,second]
            job={'cancel':threading.Event()}
            with patch('patyhub.resource_manager.KOKORO_FILES',files),patch('patyhub.resource_manager.build_opener',return_value=opener):
                mgr._fetch_voice_asset('a.bin',Path(root)/'a.bin',job,time.monotonic()+10)
                self.assertEqual(job['progress'],83);self.assertEqual(job['total_bytes'],120)
                mgr._fetch_voice_asset('b.bin',Path(root)/'b.bin',job,time.monotonic()+10,100)
            self.assertEqual(job['progress'],100);self.assertEqual(job['downloaded_bytes'],120);self.assertEqual(job['progress_scope'],'arquivos da voz')

    def test_repair_is_not_a_download_or_unknown_path_replacement(self):
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root)
            with self.assertRaises(ResourceError):mgr.start({'id':'vision','action':'repair','approve':True})
            with self.assertRaises(ResourceError):mgr.start({'id':'vision','action':'verify','approve':True})
            job={'cancel':threading.Event(),'action':'repair'}
            with patch.object(mgr,'_proc') as proc,patch.object(mgr,'_fetch') as fetch:
                with self.assertRaisesRegex(ResourceError,'nenhuma nova instalação'):
                    mgr._install('vision',job,time.monotonic()+10)
                proc.assert_not_called();fetch.assert_not_called()

    def test_plan_integrity_and_origin(self):
        valid={'metadata':{'name':'Pillow','version':'12.2.0'},'download_info':{'url':'https://files.pythonhosted.org/packages/abc/pillow-12.2.0-cp312-cp312-win_amd64.whl','archive_info':{'hashes':{'sha256':'a'*64}}},'is_direct':False,'is_yanked':False}
        self.assertEqual(_download_plan({'install':[valid]})[0][0:2],('Pillow','12.2.0'))
        for patch_info in ({'url':'https://example.invalid/pillow.whl'},{'url':'https://files.pythonhosted.org/packages/pillow.tar.gz'},{'archive_info':{'hashes':{'sha256':'bogus'}}}):
            bad=json.loads(json.dumps(valid));bad['download_info'].update(patch_info)
            with self.assertRaises(ResourceError):_download_plan({'install':[bad]})
        with self.assertRaises(ResourceError):_download_plan({'install':[valid,valid]})

    def test_whisper_verification_uses_actual_worker_pcm_path(self):
        import wave
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root);slot=Path(root);job={'cancel':threading.Event()}
            def run(args,where,actual_job,deadline,offline):
                self.assertEqual(Path(args[3]).name,'local_voice_worker.py')
                self.assertEqual(args[4],slot/'model')
                self.assertTrue(offline)
                with wave.open(str(args[5]),'rb') as f:
                    self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes()),(1,2,16000,16000))
                    self.assertEqual(f.readframes(16000),b'\x00'*32000)
                Path(args[6]).write_text('{"text":""}',encoding='ascii')
            with patch.object(mgr,'_proc',side_effect=run) as proc:
                mgr._verify('faster-whisper',slot,job,time.monotonic()+5)
                proc.assert_called_once()
            self.assertFalse(list(slot.glob('verify-*')))

    def test_windows_python314_official_pillow_resolution(self):
        # Actual public PyPI resolver report from pip dry-run targeted to CPython
        # 3.14 / Windows x64. PyPI emits lowercase 'pillow'; our requirement
        # intentionally keeps the official mixed-case distribution spelling.
        row={'metadata':{'name':'pillow','version':'12.2.0'},'download_info':{'url':'https://files.pythonhosted.org/packages/cd/8b/601e6566b957ca50e28725cb6c355c59c2c8609751efbecd980db44e0349/pillow-12.2.0-cp314-cp314-win_amd64.whl','archive_info':{'hashes':{'sha256':'4e6c62e9d237e9b65fac06857d511e90d8461a32adcc1b9065ea0c0fa3a28150'}}},'is_direct':False,'is_yanked':False}
        plan=_download_plan({'install':[row]})
        _validate_requirements(plan,['Pillow==12.2.0'])
        for missing_or_wrong in ('Pillow==12.1.0','unknown==12.2.0'):
            with self.assertRaisesRegex(ResourceError,'Versão fixada'):
                _validate_requirements(plan,[missing_or_wrong])

    def test_malformed_marker_does_not_break_status_or_offer_overwrite(self):
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root);slot=_slot(root,'vision');slot.mkdir(parents=True)
            marker=slot/'verified.json'
            for invalid in ([],None,42,{'schema':True}):
                marker.write_text(json.dumps(invalid))
                row=next(x for x in mgr.status()['resources'] if x['id']=='vision')
                self.assertEqual(row['state'],'needs_attention')
                self.assertFalse(row['can_install'])
                self.assertFalse(row['can_repair'])
                self.assertTrue(marker.exists())

    def test_known_repair_with_low_disk_does_not_require_download_space(self):
        with tempfile.TemporaryDirectory() as root:
            mgr=self.manager(root)
            def manifest(directory,id,full=False,allow_failed=False):
                return {'verified_at':1} if id=='vision' and allow_failed else None
            with patch('patyhub.resource_manager._manifest',side_effect=manifest),patch('patyhub.resource_manager.hardware',return_value={'disk_free_bytes':0,'ram_bytes':10**12}),patch('patyhub.resource_manager._compatible',return_value=True),patch.object(mgr,'_install') as install:
                row=next(x for x in mgr.status()['resources'] if x['id']=='vision')
                self.assertEqual(row['state'],'verification_failed')
                self.assertTrue(row['can_repair'])
                mgr.start({'id':'vision','approve':True,'action':'repair'})
                self.assertEqual(self.done(mgr)['status'],'success')
                install.assert_called_once()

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
