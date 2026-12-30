"""Runtime account boundary for the supported Central, not client-side DRM.

The verifier is a nonblocking, in-process view of a short-lived, authenticated
portal entitlement. Never grant access from cached account text, local login
settings, a pairing code, or the existence of a saved device credential.
"""
from __future__ import annotations

MESSAGE = "Entre na tua conta PatyHub com acesso ativo para usar a Central."


def account_allowed(engine):
    """The normal app always sets the marker before starting worker threads.

    The low-level Engine is also used without a web server by isolated unit
    fixtures; those standalone components have no online session machinery.
    """
    if not getattr(engine, "account_access_required", False):
        return True
    try:
        return engine.account_access() is True
    except Exception:
        return False


def stop_unlicensed_work(engine):
    """Stop outstanding work without deleting the user's history or grants.

    Effects already completed and calls already in flight cannot be undone.
    Queue records are retained and reconciled by the existing scheduler.
    """
    with engine.lock:
        ids=list(engine.active)
        tests=[i for i,j in engine._test_jobs.items() if j.get("status")=="running"]
        engine._prepared_routes.clear()
        engine._test_tokens.clear()
    for i in ids:
        try:engine.cancel(i)
        except Exception:pass
    for i in tests:
        try:engine.provider_test_status(i,cancel=True)
        except Exception:pass
    with engine.chat.lock:
        chats=[(j["chat_id"],i) for i,j in engine.chat.jobs.items() if j.get("status")=="running"]
        engine.chat.prepared.clear()
    for chat,i in chats:
        try:engine.chat.status(chat,i,cancel=True)
        except Exception:pass
    with engine.operator.lock:
        operators=list(engine.operator.active)
        engine.operator.prepared.clear()
    for i in operators:
        try:engine.operator.cancel(i)
        except Exception:pass
    try:
        with engine.ollama.lock:
            job=engine.ollama.job
            if isinstance(job,dict) and job.get("status")=="running":
                engine.ollama.job_status(job["id"],cancel=True)
    except Exception:pass
    for name in ("resources","vision","local_voice"):
        try:
            service=getattr(engine,name,None)
            if service:service.cancel_all()
        except Exception:pass
    # Revoking the local session reservation cannot revoke an already-issued
    # WebRTC token at the provider; the shell's access polling closes the peer.
    try:
        with engine.realtime.lock:
            engine.realtime._prepared=None
            active=engine.realtime._active
            if active:engine.realtime.stop(active["id"])
    except Exception:pass
    try:
        if getattr(engine,"remote_dashboard",None):
            engine.remote_dashboard.clear_operator_preview()
    except Exception:pass


def monitor(engine, stop):
    """Cancel issued local work promptly on loss of a previously valid lease."""
    licensed=account_allowed(engine)
    while not stop.wait(.5):
        current=account_allowed(engine)
        if licensed and not current:
            stop_unlicensed_work(engine)
        licensed=current
