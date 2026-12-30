"""Executed only by the verified faster-whisper isolated Python runtime."""
import contextlib
import json
import os
from pathlib import Path
import sys
import wave


def main():
    if len(sys.argv) not in (3,4):return 2
    # Model path is a fully verified local directory supplied by LocalVoice,
    # never a Hugging Face ID or an endpoint. Fail closed if files are absent.
    model_path,audio=map(Path,sys.argv[1:3])
    output=Path(sys.argv[3]) if len(sys.argv)==4 else None
    if not model_path.is_dir() or not (model_path/"model.bin").is_file() or not audio.is_file():return 2
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["TRANSFORMERS_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    stage=10
    try:
        with contextlib.redirect_stdout(sys.stderr):
            # The request is a validated, canonical PCM16 WAV. Decode with
            # stdlib rather than invoking an extra WinDLL/PyAV media path;
            # pass the exact same ndarray form as the readiness test.
            import numpy as np
            from faster_whisper import WhisperModel
            stage=11
            with wave.open(str(audio),"rb") as wav:
                if wav.getnchannels()!=1 or wav.getsampwidth()!=2 or wav.getframerate()!=16000 or wav.getnframes()>480000 or wav.getnframes()<1600:
                    return 11
                pcm=np.frombuffer(wav.readframes(wav.getnframes()),dtype="<i2").astype(np.float32)/32768.0
            stage=12
            model=WhisperModel(str(model_path),device="cpu",compute_type="int8",local_files_only=True,cpu_threads=2)
            stage=13
            # The conversation frontend already detects speech/silence.
            # Avoid invoking a second ONNX VAD pipeline that the previous
            # readiness probe never exercised.
            segments,_=model.transcribe(pcm,language="pt",task="transcribe",beam_size=1,
                                          vad_filter=False,condition_on_previous_text=False,
                                          temperature=0.0)
            words=[];length=0
            for segment in segments:
                value=str(segment.text or "").strip()
                if not value:continue
                if length+len(value)+(1 if words else 0)>12000:return 15
                length+=len(value)+(1 if words else 0);words.append(value)
        stage=14
        encoded=json.dumps({"text":" ".join(words)},ensure_ascii=True)
        if output is not None:
            # Separate result from native library chatter on stdout.
            output.write_text(encoded,encoding="ascii")
        else:print(encoded)
        return 0
    except Exception:
        # No audio, text or third-party stack traces in the runtime diagnostics.
        return stage


if __name__=="__main__":sys.exit(main())
