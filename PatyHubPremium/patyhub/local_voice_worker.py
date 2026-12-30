"""Executed only by the verified faster-whisper isolated Python runtime."""
import contextlib
import json
import os
from pathlib import Path
import sys


def main():
    if len(sys.argv)!=3:return 2
    # Model path is a fully verified local directory supplied by LocalVoice,
    # never a Hugging Face ID or an endpoint. Fail closed if files are absent.
    model_path,audio=map(Path,sys.argv[1:])
    if not model_path.is_dir() or not (model_path/"model.bin").is_file() or not audio.is_file():return 2
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["TRANSFORMERS_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from faster_whisper import WhisperModel
            model=WhisperModel(str(model_path),device="cpu",compute_type="int8",local_files_only=True)
            segments,_=model.transcribe(str(audio),language="pt",task="transcribe",beam_size=1,
                                          vad_filter=True,condition_on_previous_text=False,
                                          temperature=0.0)
            words=[];length=0
            for segment in segments:
                value=str(segment.text or "").strip()
                if not value:continue
                if length+len(value)>12000:break
                words.append(value);length+=len(value)+1
        print(json.dumps({"text":" ".join(words)},ensure_ascii=False))
        return 0
    except Exception:
        # No audio, text or third-party stack traces in the runtime diagnostics.
        return 3


if __name__=="__main__":sys.exit(main())
