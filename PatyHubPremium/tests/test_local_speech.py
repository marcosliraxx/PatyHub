"""Neural voice privacy/installation worker tests; no user audio or model download."""
import base64
import json
import pathlib
import struct
import tempfile
import threading
import types
import sys
import unittest
from unittest.mock import patch,Mock

from patyhub.local_voice import LocalVoice,LocalVoiceError,validate_speech_wav
from patyhub.resource_manager import KOKORO_FILES,SPECS,ResourceError,ResourceManager,_VoiceAssetRedirect,local_speech_runtime
from patyhub import local_speech_worker


def speech_wav(samples=2400):
    size=samples*2
    return struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',size+36,b'WAVE',b'fmt ',16,1,1,24000,48000,2,16,b'data',size)+b'\x01\x02'*samples


def payload(jid='a'*32):return {'job_id':jid,'text':'Olá, sou a Paty.','rate':1.0}

class MockProcess:
    def __init__(self,args,**kw):
        self.args=args;self.kw=kw;self.returncode=0;self.stopped=False
        self.inp=pathlib.Path(args[-2]);self.out=pathlib.Path(args[-1]);self.contents=json.loads(self.inp.read_text(encoding='utf-8'))
    def communicate(self,timeout=None):self.out.write_bytes(speech_wav());return None,None
    def poll(self):return self.returncode
    def terminate(self):self.stopped=True;self.returncode=-1

class SpeechTest(unittest.TestCase):
    def test_synth_requires_prepared_and_bounded_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc=LocalVoice(tmp,speech_runtime=lambda _:None,process_factory=lambda *a,**kw:self.fail('unapproved worker'))
            self.assertFalse(svc.status()['speech_ready']);self.assertIsNone(local_speech_runtime(tmp))
            for p in (payload(),{**payload(),'text':'x'*1201},{**payload(),'text':'\0abc'}, {**payload(),'rate':float('nan')},{**payload(),'rate':True},{**payload(),'rate':2},{**payload(),'voice':'unknown'}):
                with self.assertRaises(LocalVoiceError):svc.synthesize(p)
    def test_offline_temp_output_and_no_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);calls=[]
            def factory(args,**kw):
                proc=MockProcess(args,**kw);calls.append(proc);return proc
            svc=LocalVoice(root,speech_runtime=lambda _:(root/'python',root/'model.onnx',root/'voices.bin'),process_factory=factory)
            with patch.dict('os.environ',{'HF_TOKEN':'private-token','OPENAI_API_KEY':'private-key','HTTPS_PROXY':'https://example.invalid'}):result=svc.synthesize(payload())
            self.assertEqual(base64.b64decode(result['audio']),speech_wav());self.assertEqual(result['voice'],'pf_dora');self.assertTrue(result['local'])
            proc=calls[0];self.assertEqual(proc.contents,{'text':payload()['text'],'rate':1.0})
            self.assertFalse(any(payload()['text'] in x for x in proc.args))
            self.assertFalse(proc.inp.exists());self.assertFalse(proc.out.exists());self.assertFalse(svc.busy())
            self.assertEqual(proc.kw['env']['HF_HUB_OFFLINE'],'1')
            for key in ('HF_TOKEN','OPENAI_API_KEY','HTTPS_PROXY'):self.assertNotIn(key,proc.kw['env'])
    def test_cancel_before_or_during_synthesis(self):
        with tempfile.TemporaryDirectory() as tmp:
            reached=threading.Event();released=threading.Event();errors=[]
            class Blocking(MockProcess):
                def __init__(self,*a,**kw):super().__init__(*a,**kw);self.returncode=None
                def communicate(self,timeout=None):reached.set();released.wait(2);return None,None
                def terminate(self):super().terminate();released.set()
            svc=LocalVoice(tmp,speech_runtime=lambda _:('python','model','voices'),process_factory=Blocking)
            svc.cancel({'job_id':'b'*32})
            with self.assertRaisesRegex(LocalVoiceError,'cancelada'):svc.synthesize(payload('b'*32))
            def run():
                try:svc.synthesize(payload())
                except LocalVoiceError as e:errors.append(str(e))
            t=threading.Thread(target=run);t.start();self.assertTrue(reached.wait(1));self.assertTrue(svc.busy())
            self.assertTrue(svc.cancel({'job_id':'a'*32})['cancelled']);t.join(3);self.assertFalse(t.is_alive());self.assertIn('cancelada',errors[0]);self.assertFalse(svc.busy())
    def test_warm_worker_reuses_exact_model_and_stops_on_last_job_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);workers=[];requests=[]
            class Pipe:
                def write(self,data):
                    req=json.loads(data);requests.append(req)
                    pathlib.Path(req["output"]).write_bytes(speech_wav())
                    pathlib.Path(req["done"]).write_text("0",encoding="ascii")
                    return len(data)
                def flush(self):pass
                def close(self):pass
            class Process:
                def __init__(self,args,**kwargs):
                    self.stdin=Pipe();self.returncode=None;workers.append(self)
                    self.assert_args=args
                def poll(self):return self.returncode
                def terminate(self):self.returncode=-1
                def wait(self,timeout=None):return self.returncode
            svc=LocalVoice(root,speech_runtime=lambda _:(root/'python',root/'model',root/'voices'),process_factory=Process)
            svc._reuse_speech_worker=True
            first=svc.synthesize(payload('a'*32));old_cache,old_epoch=svc._speech_cache,svc._speech_idle_epoch;second=svc.synthesize(payload('b'*32))
            svc._expire_speech_worker(old_cache,old_epoch);self.assertIsNone(workers[0].poll(),'old idle timer cannot stop reused worker')
            self.assertEqual(first,second);self.assertEqual(len(workers),1);self.assertEqual(workers[0].assert_args[-2:],["--serve","--local"])
            self.assertTrue(all(not pathlib.Path(req["input"]).exists() and not pathlib.Path(req["output"]).exists() for req in requests))
            self.assertEqual(svc._speech_idle_timer.interval,45)
            svc.cancel({'job_id':'a'*32});self.assertIsNone(workers[0].poll(),"old job cannot cancel newer cached result")
            svc.cancel({'job_id':'b'*32});self.assertEqual(workers[0].poll(),-1);self.assertIsNone(svc._speech_cache)
            svc.close()

    def test_supported_portuguese_voice_selection(self):
        from patyhub.voice_catalog import LOCAL_VOICES
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);calls=[]
            def factory(args,**kw):
                proc=MockProcess(args,**kw);calls.append(proc);return proc
            svc=LocalVoice(root,speech_runtime=lambda _:(root/'python',root/'model',root/'voices'),process_factory=factory)
            for i,voice in enumerate(LOCAL_VOICES,1):
                result=svc.synthesize({**payload(str(i)*32),"voice":voice})
                self.assertEqual(result['voice'],voice)
                self.assertEqual(calls[-1].contents.get('voice','pf_dora'),voice)
            with self.assertRaisesRegex(LocalVoiceError,'voz neural brasileira'):svc.synthesize({**payload(),"voice":"af_heart"})
            self.assertEqual(len(calls),3)

    def test_native_windows_playback_wait_cancel_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);started=threading.Event();paths=[]
            def play(path,flags):
                if path is not None:
                    paths.append(pathlib.Path(path));self.assertTrue(validate_speech_wav(path));self.assertEqual(flags,7);started.set()
            audio=types.SimpleNamespace(SND_FILENAME=1,SND_ASYNC=2,SND_NODEFAULT=4,PlaySound=Mock(side_effect=play))
            svc=LocalVoice(root,speech_runtime=lambda _:(root/'python',root/'model',root/'voices'),process_factory=MockProcess)
            with patch('patyhub.local_voice._windows_audio_available',return_value=True),patch.dict(sys.modules,{'winsound':audio}):
                result=svc.synthesize({**payload(),'playback':'native'})
                self.assertEqual(result,{'played':True,'playback':'native','local':True,'voice':'pf_dora'})
                self.assertFalse(paths[0].exists());audio.PlaySound.assert_called_with(None,0)
                started.clear();errors=[]
                def run():
                    try:svc.synthesize({**payload('c'*32),'playback':'native'})
                    except LocalVoiceError as e:errors.append(str(e))
                thread=threading.Thread(target=run);thread.start();self.assertTrue(started.wait(1))
                self.assertEqual(svc.playback_status(),{'job_id':'c'*32,'playing':True})
                self.assertTrue(svc.cancel({'job_id':'c'*32})['cancelled']);thread.join(1)
                self.assertFalse(thread.is_alive());self.assertIn('cancelada',errors[0]);self.assertFalse(paths[-1].exists())
                self.assertEqual(svc.playback_status(),{'job_id':None,'playing':False});audio.PlaySound.assert_called_with(None,0)
                audio.PlaySound.side_effect=RuntimeError("fixture device missing")
                with self.assertRaisesRegex(LocalVoiceError,'Windows não conseguiu reproduzir'):svc.synthesize({**payload('d'*32),'playback':'native'})
            with patch('patyhub.local_voice._windows_audio_available',return_value=False):
                with self.assertRaisesRegex(LocalVoiceError,'somente no Windows'):svc.synthesize({**payload('e'*32),'playback':'native'})

    def test_verify_canonical_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=pathlib.Path(tmp)/'sound.wav';f.write_bytes(speech_wav());self.assertTrue(validate_speech_wav(f))
            b=bytearray(speech_wav());b[24:28]=struct.pack('<I',16000);f.write_bytes(b);self.assertFalse(validate_speech_wav(f))
            f.write_bytes(speech_wav()[:44]+bytes(4800));self.assertFalse(validate_speech_wav(f))
    def test_fixed_worker_uses_cpu_portuguese_and_pcm(self):
        try:import numpy as np
        except ImportError:self.skipTest('NumPy not installed in base runtime; optional dependency')
        with tempfile.TemporaryDirectory() as tmp:
            r=pathlib.Path(tmp);model=r/'model';voices=r/'voices';inp=r/'input';out=r/'output'
            model.write_bytes(b'test');voices.write_bytes(b'test');inp.write_text(json.dumps({'text':'Oi','rate':1.1}),encoding='utf-8')
            ort=types.SimpleNamespace(disable_telemetry_events=Mock(),SessionOptions=types.SimpleNamespace,InferenceSession=Mock(return_value='cpu'))
            engine=Mock();engine.create.return_value=(np.ones(2400,dtype=np.float32)*.15,24000)
            kokoro=types.SimpleNamespace(Kokoro=types.SimpleNamespace(from_session=Mock(return_value=engine)))
            with patch.dict(sys.modules,{'onnxruntime':ort,'kokoro_onnx':kokoro}),patch.object(sys,'argv',['worker',str(model),str(voices),str(inp),str(out)]):self.assertEqual(local_speech_worker.main(),0)
            ort.disable_telemetry_events.assert_called_once();self.assertEqual(ort.InferenceSession.call_args.kwargs['providers'],['CPUExecutionProvider'])
            engine.create.assert_called_once_with('Oi',voice='pf_dora',speed=1.1,lang='pt-br');self.assertTrue(validate_speech_wav(out))
    def test_resource_has_immutable_hashes_and_restricted_redirects(self):
        self.assertEqual(SPECS['kokoro']['requires'],['kokoro-onnx==0.7.0'])
        self.assertEqual(sum(size for _,size in KOKORO_FILES.values()),142333725)
        for sha,_ in KOKORO_FILES.values():self.assertRegex(sha,r'^[a-f0-9]{64}$')
        for url in ('http://objects.githubusercontent.com/file','https://example.invalid/file','https://foo@release-assets.githubusercontent.com/file'):
            with self.assertRaises(ResourceError):_VoiceAssetRedirect().redirect_request(None,None,302,'',{},url)

if __name__=='__main__':unittest.main()
