"""Explicit opt-in local Portuguese transcription. Audio is never sent outside localhost."""
from __future__ import annotations
import base64
import binascii
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import threading
import time

MAX_SECONDS=30
SAMPLE_RATE=16000
MAX_AUDIO=44+MAX_SECONDS*SAMPLE_RATE*2
MAX_TEXT=12000
MAX_SPEECH_TEXT=1200
MAX_SPEECH_AUDIO=44+24000*180*2
JOB=re.compile(r"[a-f0-9]{32}\Z")


class LocalVoiceError(ValueError):
    pass


def _job_id(value):
    if not isinstance(value,str) or not JOB.fullmatch(value):
        raise LocalVoiceError("Identificador de transcrição inválido.")
    return value


def decode_audio(value):
    """Accept only the canonical 16 kHz, mono, PCM16 WAVE sent by our capture UI.

    Avoid passing arbitrary media containers, filenames or decoder arguments to
    the separate worker. Cap encoded and decoded size before any disk writing.
    """
    if not isinstance(value,str) or len(value)>4*((MAX_AUDIO+2)//3):
        raise LocalVoiceError("Gravação muito grande. Grave até 30 segundos.")
    try:
        data=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):
        raise LocalVoiceError("Gravação inválida.") from None
    if not (46<=len(data)<=MAX_AUDIO) or len(data)%2:
        raise LocalVoiceError("Gravação vazia ou muito longa.")
    try:
        riff,size,wave,fmt,fmt_size,encoding,channels,rate,bps,align,bits,chunk,number=struct.unpack_from("<4sI4s4sIHHIIHH4sI",data)
    except struct.error:
        raise LocalVoiceError("Formato de áudio inválido.") from None
    if (riff,wave,fmt,chunk)!=(b"RIFF",b"WAVE",b"fmt ",b"data") or size!=len(data)-8 or number!=len(data)-44 or (fmt_size,encoding,channels,rate,bps,align,bits)!=(16,1,1,16000,32000,2,16):
        raise LocalVoiceError("O áudio local precisa ser PCM mono de 16 kHz.")
    # Very short or digitally silent captures do not need a model invocation.
    if number<3200:
        raise LocalVoiceError("Gravação muito curta. Tente novamente.")
    return data


def validate_speech_wav(path):
    """Check canonical bounded mono PCM16 at Kokoro's 24 kHz sample rate."""
    try:
        path=Path(path);length=path.stat().st_size
        if not 4844<=length<=MAX_SPEECH_AUDIO:return False
        with path.open('rb') as f:
            header=f.read(44)
            a=struct.unpack("<4sI4s4sIHHIIHH4sI",header)
            if a!=(b'RIFF',length-8,b'WAVE',b'fmt ',16,1,1,24000,48000,2,16,b'data',length-44):return False
            return any(any(block) for block in iter(lambda:f.read(65536),b''))
    except (OSError,ValueError,struct.error):return False


class LocalVoice:
    def __init__(self,directory,runtime=None,process_factory=None,speech_runtime=None):
        self.directory=Path(directory)
        self._runtime=runtime
        self._speech_runtime=speech_runtime
        self._factory=process_factory or subprocess.Popen
        self._lock=threading.RLock()
        self._active=None
        self._closed=False
        self._cancelled={}

    def _prepared_runtime(self):
        if self._runtime is not None:return self._runtime(self.directory)
        try:
            from .resource_manager import local_voice_runtime
            return local_voice_runtime(self.directory)
        except Exception:
            return None

    def _prepared_speech_runtime(self):
        if self._speech_runtime is not None:return self._speech_runtime(self.directory)
        try:
            from .resource_manager import local_speech_runtime
            return local_speech_runtime(self.directory)
        except Exception:return None

    def status(self):
        with self._lock:
            available=bool(not self._closed and self._prepared_runtime())
            try:
                from .resource_manager import local_speech_ready
                speech=bool(not self._closed and (self._prepared_speech_runtime() if self._speech_runtime else local_speech_ready(self.directory)))
            except Exception:speech=False
            return {"ready":available,"speech_ready":speech,"speech_voice":"Dora (Kokoro, pt-BR)","active":self._active is not None,"language":"pt",
                    "max_seconds":MAX_SECONDS,"audio_external":False,
                    "message":"Transcrição local pronta." if available else
                    "Prepare o recurso Voz local (faster-whisper) em Recursos."}

    @staticmethod
    def _stop_worker(process):
        # Never terminate any process other than our own created worker.
        if process is None:return
        try:
            if process.poll() is None:process.terminate()
        except OSError:pass

    def cancel(self,data):
        if not isinstance(data,dict) or set(data)!={"job_id"}:
            raise LocalVoiceError("Pedido de cancelamento inválido.")
        jid=_job_id(data["job_id"])
        with self._lock:
            # Preserve a short cancellation tombstone for the race where the
            # browser aborts a POST before the HTTP thread registers the job.
            now=time.monotonic()
            self._cancelled={key:at for key,at in self._cancelled.items() if now-at<180}
            self._cancelled[jid]=now
            self._cancelled=dict(list(self._cancelled.items())[-128:])
            active=self._active
            if not active or active["id"]!=jid:return {"cancelled":False}
            active["cancel"].set();self._stop_worker(active.get("process"))
            return {"cancelled":True}

    def busy(self):
        with self._lock:return self._active is not None

    def cancel_all(self):
        """Cancel current transcription without disabling future local turns."""
        with self._lock:
            if self._active:
                self._active["cancel"].set()
                self._stop_worker(self._active.get("process"))

    def close(self):
        with self._lock:
            self._closed=True
            self.cancel_all()

    def _worker_env(self):
        # Explicit offline mode for model libraries. No inherited provider keys,
        # credentials or proxies; only the OS/runtime variables needed by Python.
        safe_names=("PATH","SYSTEMROOT","WINDIR","COMSPEC","TEMP","TMP","TMPDIR",
                    "HOME","USERPROFILE","LOCALAPPDATA","APPDATA","LANG","LC_ALL",
                    "SYSTEMDRIVE","ProgramFiles","ProgramFiles(x86)")
        env={name:os.environ[name] for name in safe_names if name in os.environ}
        env.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_DATASETS_OFFLINE="1",
                   HF_HUB_DISABLE_TELEMETRY="1",HF_HUB_DISABLE_IMPLICIT_TOKEN="1",DO_NOT_TRACK="1",PYTHONNOUSERSITE="1",OMP_NUM_THREADS="2",ORT_LOG_SEVERITY_LEVEL="3",
                   PYTHONIOENCODING="utf-8",TOKENIZERS_PARALLELISM="false")
        return env

    def transcribe(self,data):
        if not isinstance(data,dict) or set(data)!={"job_id","audio"}:
            raise LocalVoiceError("Pedido de transcrição inválido.")
        jid=_job_id(data["job_id"])
        audio=decode_audio(data["audio"])
        with self._lock:
            if self._closed:raise LocalVoiceError("A Central está encerrando.")
            if jid in self._cancelled and time.monotonic()-self._cancelled[jid]<180:
                raise LocalVoiceError("Transcrição cancelada.")
            if self._active:raise LocalVoiceError("Aguarde ou cancele a transcrição atual.")
            runtime=self._prepared_runtime()
            if not runtime:raise LocalVoiceError("O recurso Voz local ainda não está preparado.")
            active={"id":jid,"cancel":threading.Event(),"process":None}
            self._active=active
        try:
            python,model=map(Path,runtime)
            worker=Path(__file__).resolve().with_name("local_voice_worker.py")
            # Random private temporary directory; no audio saved in conversations,
            # system profile or logs. The worker consumes only this validated file.
            with tempfile.TemporaryDirectory(prefix="patyhub-voice-") as tmp:
                path=Path(tmp)/"audio.wav";path.write_bytes(audio)
                output=Path(tmp)/"result.json"
                args=[str(python),"-I","-u",str(worker),str(model),str(path),str(output)]
                with self._lock:
                    if active["cancel"].is_set():raise LocalVoiceError("Transcrição cancelada.")
                    process=self._factory(args,cwd=tmp,env=self._worker_env(),
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                    active["process"]=process
                try:
                    out,_=process.communicate(timeout=120)
                except subprocess.TimeoutExpired:
                    active["cancel"].set();self._stop_worker(process)
                    try:process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill();process.communicate()
                    raise LocalVoiceError("A transcrição local excedeu o tempo de espera.") from None
                if active["cancel"].is_set():raise LocalVoiceError("Transcrição cancelada.")
                if process.returncode!=0:
                    errors={2:"Arquivos do Whisper não encontrados.",10:"O ambiente do Whisper não conseguiu carregar as bibliotecas locais.",11:"O Whisper não conseguiu ler a gravação PCM.",12:"O Whisper não conseguiu carregar o modelo local.",13:"O Whisper não conseguiu interpretar a gravação.",14:"O Whisper não conseguiu gerar o texto."}
                    raise LocalVoiceError(errors.get(process.returncode,"O motor local não conseguiu transcrever.")+" (Código "+str(int(process.returncode or 0))+").")
                try:
                    if not output.is_file() or output.stat().st_size>80000:raise ValueError("bad response")
                    result=json.loads(output.read_text(encoding="ascii"))
                    text=result.get("text") if isinstance(result,dict) else None
                    if not isinstance(text,str) or len(text)>MAX_TEXT:raise ValueError("bad response")
                except (ValueError,TypeError,UnicodeError):
                    raise LocalVoiceError("Resposta inválida do motor local.") from None
                text=text.strip()
                return {"text":text,"language":"pt","local":True,"empty":not bool(text)}
        except LocalVoiceError:
            raise
        except (OSError,ValueError,subprocess.SubprocessError):
            raise LocalVoiceError("Não foi possível executar a transcrição local.") from None
        finally:
            with self._lock:
                if self._active is active:self._active=None

    def synthesize(self,data):
        """Explicit local generation, with the same cancellation/ownership as STT."""
        if not isinstance(data,dict) or set(data)!={"job_id","text","rate"}:
            raise LocalVoiceError("Pedido de voz neural inválido.")
        jid=_job_id(data["job_id"]);text=data["text"];rate=data["rate"]
        if (not isinstance(text,str) or not text.strip() or len(text)>MAX_SPEECH_TEXT or
                any(ord(c)<32 and c not in '\n\t\r' for c in text) or
                type(rate) not in (int,float) or not .75<=rate<=1.5):
            raise LocalVoiceError("Texto ou velocidade de voz inválidos.")
        with self._lock:
            if self._closed:raise LocalVoiceError("A Central está encerrando.")
            if jid in self._cancelled and time.monotonic()-self._cancelled[jid]<180:
                raise LocalVoiceError("Voz neural cancelada.")
            if self._active:raise LocalVoiceError("Aguarde ou cancele o turno de voz atual.")
            runtime=self._prepared_speech_runtime()
            if not runtime:raise LocalVoiceError("Prepare a Voz neural brasileira (Dora) em Recursos.")
            active={"id":jid,"cancel":threading.Event(),"process":None};self._active=active
        try:
            python,model,voices=map(Path,runtime)
            worker=Path(__file__).resolve().with_name('local_speech_worker.py')
            with tempfile.TemporaryDirectory(prefix='patyhub-speech-') as tmp:
                inp=Path(tmp)/'input.json';out=Path(tmp)/'output.wav'
                inp.write_text(json.dumps({'text':text,'rate':float(rate)},ensure_ascii=False),encoding='utf-8')
                args=[str(python),'-I','-u',str(worker),str(model),str(voices),str(inp),str(out)]
                with self._lock:
                    if active['cancel'].is_set():raise LocalVoiceError("Voz neural cancelada.")
                    process=self._factory(args,cwd=tmp,env=self._worker_env(),stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    active['process']=process
                try:process.communicate(timeout=120)
                except subprocess.TimeoutExpired:
                    active['cancel'].set();self._stop_worker(process)
                    try:process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.communicate()
                    raise LocalVoiceError("A geração de voz excedeu o prazo.") from None
                if active['cancel'].is_set():raise LocalVoiceError("Voz neural cancelada.")
                if process.returncode!=0 or not validate_speech_wav(out):
                    raise LocalVoiceError("Kokoro não conseguiu gerar a voz. Verifique o recurso em Recursos.")
                return {'audio':base64.b64encode(out.read_bytes()).decode('ascii'),'mime':'audio/wav','local':True,'voice':'pf_dora'}
        except LocalVoiceError:raise
        except (OSError,ValueError,subprocess.SubprocessError):
            raise LocalVoiceError("Não foi possível executar o motor de voz neural.") from None
        finally:
            with self._lock:
                if self._active is active:self._active=None
