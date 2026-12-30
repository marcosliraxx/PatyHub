"""Isolated offline Kokoro voice worker (Brazilian Portuguese Dora, CPU).

The parent verifies both published asset hashes and passes fixed local paths;
this worker never retrieves assets or accepts arbitrary voice/provider choices.
"""
from __future__ import annotations
import json
from pathlib import Path
import sys
import wave


def main():
    if len(sys.argv)!=5:return 2
    model,voices,inp,out=map(Path,sys.argv[1:])
    if not model.is_file() or not voices.is_file() or inp.stat().st_size>12000:return 2
    try:
        payload=json.loads(inp.read_text(encoding='utf-8'))
        text=payload['text'];rate=payload['rate']
        if not isinstance(text,str) or not text.strip() or len(text)>1200 or type(rate) not in (int,float) or not .75<=rate<=1.5:return 2
        import numpy as np
        import onnxruntime as ort
        ort.disable_telemetry_events()
        from kokoro_onnx import Kokoro
        options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
        session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
        engine=Kokoro.from_session(session,str(voices))
        samples,sample_rate=engine.create(text,voice='pf_dora',speed=float(rate),lang='pt-br')
        samples=np.asarray(samples).ravel()
        if int(sample_rate)!=24000 or not 2400<=len(samples)<=24000*180 or not np.isfinite(samples).all():return 3
        pcm=(np.clip(samples,-1.0,1.0)*32767).astype('<i2')
        if not pcm.any():return 3
        with wave.open(str(out),'wb') as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(24000);audio.writeframes(pcm.tobytes())
        return 0
    except Exception:
        # No user text or local filesystem paths in stderr or logs.
        return 3

if __name__=='__main__':raise SystemExit(main())
