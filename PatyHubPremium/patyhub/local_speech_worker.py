"""Isolated offline Kokoro voice worker (Brazilian Portuguese built-ins, CPU).

The parent verifies both published asset hashes and passes fixed local paths;
this worker never retrieves assets or accepts arbitrary voice/provider choices.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import sys
import wave


def _load(model,voices):
    import numpy as np
    import onnxruntime as ort
    ort.disable_telemetry_events()
    from kokoro_onnx import Kokoro
    options=ort.SessionOptions();options.intra_op_num_threads=min(4,max(1,(os.cpu_count() or 2)//2));options.inter_op_num_threads=1
    session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
    return np,Kokoro.from_session(session,str(voices))


def _render(np,engine,inp,out):
    try:
        if inp.stat().st_size>12000:return 2
        payload=json.loads(inp.read_text(encoding='utf-8'))
        text=payload['text'];rate=payload['rate'];voice=payload.get("voice","pf_dora")
        if voice not in ("pf_dora","pm_alex","pm_santa"):return 2
        if not isinstance(text,str) or not text.strip() or len(text)>1200 or type(rate) not in (int,float) or not .75<=rate<=1.5:return 2
        samples,sample_rate=engine.create(text,voice=voice,speed=float(rate),lang='pt-br')
        samples=np.asarray(samples).ravel()
        if int(sample_rate)!=24000 or not 2400<=len(samples)<=24000*180 or not np.isfinite(samples).all():return 3
        pcm=(np.clip(samples,-1.0,1.0)*32767).astype('<i2')
        if not pcm.any():return 3
        with wave.open(str(out),'wb') as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(24000);audio.writeframes(pcm.tobytes())
        return 0
    except Exception:
        return 3


def main():
    if len(sys.argv)!=5:return 2
    model,voices=map(Path,sys.argv[1:3])
    if not model.is_file() or not voices.is_file():return 2
    try:
        np,engine=_load(model,voices)
        if sys.argv[3:]==['--serve','--local']:
            # Only the parent's private stdin pipe supplies input/output paths.
            # A completion marker is filesystem-based; native libraries may
            # print diagnostics on stdout that would corrupt a line protocol.
            while True:
                line=sys.stdin.buffer.readline(8193)
                if not line:return 0
                if len(line)>8192:return 2
                try:
                    req=json.loads(line);inp,out,done=map(Path,(req['input'],req['output'],req['done']))
                    status=_render(np,engine,inp,out)
                    done.write_text(str(status),encoding='ascii')
                except Exception:return 3
        inp,out=map(Path,sys.argv[3:])
        return _render(np,engine,inp,out)
    except Exception:
        return 3

if __name__=='__main__':raise SystemExit(main())
