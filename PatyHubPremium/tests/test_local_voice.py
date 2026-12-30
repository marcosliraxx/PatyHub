"""Offline transcription boundaries; fixtures, not microphone or model downloads."""
import base64
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import threading
import types
from unittest.mock import patch
import unittest

from patyhub.local_voice import LocalVoice,LocalVoiceError,decode_audio,MAX_AUDIO
from patyhub import local_voice_worker

def wav(samples=1600):
    size=samples*2
    return struct.pack("<4sI4s4sIHHIIHH4sI",b"RIFF",size+36,b"WAVE",b"fmt ",16,1,1,16000,32000,2,16,b"data",size)+b"\0\0"*samples

def payload(job="a"*32):
    return {"job_id":job,"audio":base64.b64encode(wav()).decode()}

class FakeProcess:
    def __init__(self,args,**kw):
        self.args=args;self.kw=kw;self.returncode=0;self.stopped=False
        self.file=Path(args[-2]);self.audio=self.file.read_bytes();self.output=Path(args[-1])
    def communicate(self,timeout=None):self.output.write_text('{"text":"Ola, mundo!"}',encoding="ascii");return b"native diagnostic",None
    def poll(self):return self.returncode
    def terminate(self):self.stopped=True;self.returncode=-1

class VoiceTests(unittest.TestCase):
    def test_exact_audio_and_bounds(self):
        self.assertEqual(decode_audio(payload()["audio"]),wav())
        for bad in ("not-base64",base64.b64encode(b"a"*45).decode(),base64.b64encode(wav(1)).decode(),
                    base64.b64encode(wav(480001)).decode(),base64.b64encode(wav()+b"extra").decode()):
            with self.assertRaises(LocalVoiceError):decode_audio(bad)
        bad=bytearray(wav());bad[22]=2
        with self.assertRaises(LocalVoiceError):decode_audio(base64.b64encode(bad).decode())
    def test_runtime_unprepared_rejects_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=LocalVoice(tmp,runtime=lambda _:None)
            self.assertFalse(service.status()["ready"])
            with self.assertRaises(LocalVoiceError):service.transcribe(payload())
    def test_only_verified_runtime_and_temp_audio_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            def factory(args,**kw):
                proc=FakeProcess(args,**kw);calls.append(proc);return proc
            root=Path(tmp)
            service=LocalVoice(root,runtime=lambda _: (root/"python.exe",root/"model"),process_factory=factory)
            with patch.dict("os.environ",{"OPENAI_API_KEY":"example-secret","HF_TOKEN":"example-token"}):
                result=service.transcribe(payload())
            self.assertEqual(result["text"],"Ola, mundo!")
            self.assertTrue(result["local"])
            proc=calls[0]
            self.assertEqual(proc.audio,wav())
            self.assertEqual(proc.args[0],str(root/"python.exe"))
            self.assertIn("-I",proc.args)
            self.assertEqual(proc.args[-3],str(root/"model"));self.assertFalse(proc.output.exists())
            self.assertEqual(proc.kw["env"]["HF_HUB_OFFLINE"],"1")
            self.assertNotIn("OPENAI_API_KEY",proc.kw["env"])
            self.assertNotIn("HF_TOKEN",proc.kw["env"])
            self.assertFalse(proc.file.exists());self.assertFalse(service.status()["active"])
    def test_cancel_race_before_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=LocalVoice(tmp,runtime=lambda _:("python","model"),process_factory=lambda *a,**kw:self.fail("worker launched"))
            service.cancel({"job_id":"a"*32})
            with self.assertRaisesRegex(LocalVoiceError,"cancelada"):service.transcribe(payload())
    def test_cancel_active_own_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            entered=threading.Event();released=threading.Event();result=[]
            class Blocking(FakeProcess):
                def __init__(self,*a,**k):super().__init__(*a,**k);self.returncode=None
                def communicate(self,timeout=None):entered.set();released.wait(2);return b"",None
                def terminate(self):super().terminate();released.set()
            service=LocalVoice(tmp,runtime=lambda _:("python","model"),process_factory=Blocking)
            def run():
                try:service.transcribe(payload())
                except LocalVoiceError as e:result.append(str(e))
            thread=threading.Thread(target=run);thread.start();self.assertTrue(entered.wait(1))
            self.assertTrue(service.cancel({"job_id":"a"*32})["cancelled"])
            thread.join(3);self.assertFalse(thread.is_alive())
            self.assertIn("cancelada",result[0]);self.assertFalse(service.status()["active"])
    def test_worker_passes_only_local_model_portuguese(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);model=root/"model";model.mkdir();(model/"model.bin").write_bytes(b"fake")
            audio=root/"audio.wav";audio.write_bytes(wav())
            calls=[]
            class MockModel:
                def __init__(self,path,**kw):calls.append((path,kw))
                def transcribe(self,path,**kw):calls.append((path,kw));return [types.SimpleNamespace(text=" Olá ")],None
            fake=types.SimpleNamespace(WhisperModel=MockModel)
            out=io.StringIO()
            with patch.dict(sys.modules,{"faster_whisper":fake}),patch.object(sys,"argv",["worker.py",str(model),str(audio)]),redirect_stdout(out):
                status=local_voice_worker.main()
            self.assertEqual(status,0);self.assertEqual(json.loads(out.getvalue()),{"text":"Olá"})
            self.assertEqual(calls[0][0],str(model));self.assertTrue(calls[0][1]["local_files_only"])
            self.assertEqual(calls[1][1]["language"],"pt");self.assertFalse(calls[1][1]["vad_filter"]);self.assertEqual(calls[1][0].dtype.name,"float32")

    def test_worker_reports_overflow_instead_of_silent_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);model=r/"model";model.mkdir();(model/"model.bin").write_bytes(b"fake")
            audio=r/"audio.wav";audio.write_bytes(wav());out=r/"result.json"
            class MockModel:
                def __init__(self,*a,**kw):pass
                def transcribe(self,*a,**kw):return [types.SimpleNamespace(text="x"*12001)],None
            fake=types.SimpleNamespace(WhisperModel=MockModel)
            with patch.dict(sys.modules,{"faster_whisper":fake}),patch.object(sys,"argv",["worker.py",str(model),str(audio),str(out)]):
                self.assertEqual(local_voice_worker.main(),15)
            self.assertFalse(out.exists())

if __name__=="__main__":unittest.main()
