"""Install the fixed local conversation resources under explicit installer consent.

This CLI has no server, account credentials, provider or capture capability. It
uses the same verified package/model preparation as the authenticated Central.
"""
from __future__ import annotations
import argparse
import time
from types import SimpleNamespace
from pathlib import Path
from .resource_manager import ResourceManager, SPECS, ResourceError, _safe_chain
from .store import default_dir

CORE = ("faster-whisper", "kokoro", "vision")


def prepare(directory: Path, emit=print, manager_factory=ResourceManager, wait=time.sleep):
    # Installation is separate from the authenticated application. This object
    # has no database, provider, worker engine, or access to user conversations.
    root=_safe_chain(directory,existing=False)
    root.mkdir(parents=True,exist_ok=True)
    manager=manager_factory(SimpleNamespace(store=SimpleNamespace(directory=root)))
    failed=[]
    for id in CORE:
        title=SPECS[id]["title"]
        emit(f"Recursos: {title} - verificando instalação existente.")
        try:
            job=manager.start({"id":id,"approve":True})
            job_id=job["job_id"]
            last=None
            while True:
                status=manager.job_status(job_id)
                msg=status.get("message") or ""
                pct=status.get("progress")
                scope=status.get('progress_scope')
                measured=isinstance(pct,int) and not isinstance(pct,bool) and 0<=pct<=100 and status.get('status') in ('running','pending')
                detail=f"{msg} ({scope+' · ' if isinstance(scope,str) else ''}{pct}%)" if measured else msg
                if detail!=last:
                    emit(f"Recursos: {title} - {detail}"[:230]);last=detail
                if status.get("status") not in ("running","pending"):
                    if status.get("status")!="success":failed.append(id)
                    break
                wait(.35)
        except (ResourceError,OSError,ValueError) as exc:
            failed.append(id)
            emit(f"Recursos: {title} - {str(exc)[:150]}")
    if failed:
        emit("Recursos: preparação pendente; baixe o que faltar na própria conversa.")
        return 12
    emit("Recursos: microfone, voz neural e biblioteca de visão verificados.")
    return 0


def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("--approved-install",action="store_true")
    args=parser.parse_args(argv)
    if not args.approved_install:
        parser.error("A preparação de recursos requer autorização no instalador.")
    return prepare(default_dir(),emit=lambda s:print(s,flush=True))


if __name__=="__main__":
    raise SystemExit(main())
