"""Owner-authorized relay of the fixed GitHub updater.

A portal request is a literal update verb, never a URL, shell instruction,
file path or version supplied by the portal. Local opt-in is scoped to the
current account generation. The existing updater verifies and rolls back
packages; receipts survive process restart but incomplete checks never replay.
"""
from __future__ import annotations
import threading,time
from .github_update import busy_engine,installed_root_ok,UpdateError,version_tuple

ACTIVE={"queued","checking","starting","installing","restarting"}
TERMINAL={"completed","up_to_date","failed","interrupted","cancelled"}
WAIT_SECONDS=300
RECENT_RESULT_SECONDS=120

class RemoteUpdates:
    def __init__(self,relay):
        self.relay=relay
        self.engine=relay.engine
        self.worker=None
        self.worker_id=None

    def updater(self):
        return getattr(self.engine,"github_update",None)

    def supported(self):
        u=self.updater()
        return bool(u and installed_root_ok(u.root,u.directory))

    def granted(self,rec):
        from .hosted_mobile import account_mode
        return bool(account_mode(rec) and rec.get("enabled") and self.relay.access_verified()
                    and rec.get("generation") and rec.get("update_generation")==rec["generation"]
                    and rec.get("remote_update_enabled") is True and self.supported())

    def allowed(self,rec):
        return self.granted(rec) and getattr(self.engine,"remote_update_ready",False) is True and not getattr(self.engine,"closing",False)

    def configure(self,rec,data):
        on=data.get("enabled")
        if type(on) is not bool:raise UpdateError("Informe se deseja permitir atualização remota.")
        if on:
            from .hosted_mobile import account_mode
            if data.get("confirmed") is not True or not account_mode(rec) or not rec.get("enabled") or not self.relay.access_verified() or not self.supported():
                raise UpdateError("Autorize na instalação oficial do Windows com a conta conectada.")
            if rec.get("update_generation")!=rec.get("generation"):
                rec["remote_updates"]={}
            rec.update(remote_update_enabled=True,update_generation=rec["generation"])
        else:
            self.revoke(rec)
        self.relay._write(rec)
        self.relay.wake.set()

    def revoke(self,rec):
        rec["remote_update_enabled"]=False
        # Already handed-off updates must finish safely or roll back; new
        # work is never accepted and the pre-handoff gate fails immediately.
        for entry in rec.get("remote_updates",{}).values():
            if isinstance(entry,dict) and entry.get("status") in {"queued","checking"}:
                entry.update(status="cancelled",progress="",error="Atualização remota desativada.",updated=time.time())

    def accept(self,rec,rid,obj):
        if obj!="update" or not self.allowed(rec):
            return {"id":rid,"accepted":False,"message":"Autorize a atualização pelo portal na Central local."}
        records=rec.setdefault("remote_updates",{})
        if rid in records:
            return {"id":rid,"accepted":True,"message":"Atualização já registrada."}
        if any(isinstance(e,dict) and e.get("status") in ACTIVE for e in records.values()):
            return {"id":rid,"accepted":False,"message":"Já existe uma atualização pendente."}
        records[rid]={"generation":rec["generation"],"status":"queued","created":time.time(),
                      "progress":"Aguardando a Central ficar livre…","result":"","error":"","updated":time.time()}
        rec["remote_updates"]=dict(list(records.items())[-30:])
        self.relay._write(rec)
        return {"id":rid,"accepted":True,"message":"Atualização registrada; a Central verificará a versão oficial."}

    def _current(self,rid,gen):
        rec=self.relay._record()
        return rec,rec.get("remote_updates",{}).get(rid) if rec.get("generation")==gen else None

    def _gate(self,rid,gen):
        # No user-specified path or credential. Check fresh ownership and
        # permission immediately before starting and before detached handoff.
        rec,entry=self._current(rid,gen)
        if not entry or entry.get("status") not in {"checking","starting","installing","restarting"} or not self.allowed(rec):
            raise UpdateError("A autorização da atualização remota foi revogada.")

    def _mutate(self,rid,gen,**values):
        with self.relay.lock:
            rec,entry=self._current(rid,gen)
            if not entry:return False
            if entry.get("status") in TERMINAL:return False
            entry.update(updated=time.time(),**values);self.relay._write(rec)
            return True

    def _run(self,rid,gen):
        u=self.updater()
        try:
            self._gate(rid,gen)
            # Hold only updater's own lock across check+install, so an
            # unrelated local update cannot replace the pinned challenge.
            with u.lock:
                if u.active or busy_engine(self.engine) or u.busy_extra():
                    self._mutate(rid,gen,status="queued",progress="Aguardando a Central ficar livre…")
                    return
                answer=u.check()
                self._gate(rid,gen)
                if answer.get("available") is not True:
                    # No manifest means the public version could not be confirmed;
                    # do not label an unavailable release as a verified no-op.
                    if answer.get("release_available") is False or "ainda não há" in str(answer.get("message","")).lower():
                        self._mutate(rid,gen,status="failed",progress="",error="Ainda não há uma versão publicada no canal oficial.")
                    else:
                        self._mutate(rid,gen,status="up_to_date",progress="",result="Sistema atualizado ("+str(answer.get("version",""))+").")
                    return
                target,commit=answer["target"],answer["commit"]
                if not self._mutate(rid,gen,status="starting",target=target,commit=commit,progress="Preparando versão "+target+"…"):return
                # Durable target is written before handing off, allowing
                # the new process to reconcile success/rollback.
                u.install({"challenge":answer["challenge"],"commit":commit,"version":target},authorize=lambda:self._gate(rid,gen))
                self._mutate(rid,gen,status="installing",progress="Baixando atualização…")
        except UpdateError as exc:
            self._mutate(rid,gen,status="failed",progress="",error=str(exc)[:500])
        except Exception:
            self._mutate(rid,gen,status="failed",progress="",error="Não foi possível consultar ou iniciar a atualização oficial.")
        finally:
            with self.relay.lock:
                self.worker_id=None;self.worker=None
            self.relay.wake.set()

    def advance(self,rec):
        """Called after successful authenticated poll and command acknowledgement."""
        if self.worker is not None or not self.allowed(rec):return
        for rid,e in rec.get("remote_updates",{}).items():
            if not isinstance(e,dict) or e.get("status")!="queued":continue
            if time.time()-float(e.get("created",0))>WAIT_SECONDS:
                e.update(status="failed",progress="",error="A Central permaneceu ocupada; tente atualizar novamente.",updated=time.time());self.relay._write(rec);continue
            u=self.updater()
            # Don't compete with an existing user-initiated install or interrupt work.
            if u.active or busy_engine(self.engine) or u.busy_extra():return
            e.update(status="checking",progress="Verificando a versão oficial…",updated=time.time());self.relay._write(rec)
            self.worker_id=rid
            self.worker=threading.Thread(target=self._run,args=(rid,rec["generation"]),name="PatyHubRemoteUpdate",daemon=True)
            try:self.worker.start()
            except RuntimeError:
                e.update(status="failed",progress="",error="Não foi possível iniciar a atualização.",updated=time.time());self.relay._write(rec);self.worker=None;self.worker_id=None
            return

    def local_state(self):
        """Read the current or recent remote update receipt for the native UI.

        Do not acquire the relay lock (which can be held during HTTPS I/O), or
        the updater lock (which can be held during the version check). Only
        expose bounded progress/result fields from the current enrollment.
        The relay continues to own reconciliation and durable receipt writes.
        """
        from .hosted_mobile import account_mode
        rec=self.relay._record()
        if (not account_mode(rec) or not rec.get("enabled") or not self.relay.access_verified()
                or not rec.get("generation") or rec.get("update_generation")!=rec["generation"]):
            return {}
        entries=[(rid,e) for rid,e in rec.get("remote_updates",{}).items()
                 if isinstance(e,dict) and e.get("generation")==rec["generation"]]
        if not entries:return {}
        # Prefer any active job, even if a newer terminal result was recorded
        # in the same clock tick. A fast no-op remains visible for two minutes.
        active=[(rid,e) for rid,e in entries if e.get("status") in ACTIVE]
        rid,e=(active or entries)[-1]
        state=e.get("status")
        if state not in ACTIVE|TERMINAL:return {}
        if state in TERMINAL and not 0<=time.time()-float(e.get("updated",e.get("created",0)))<=RECENT_RESULT_SECONDS:
            return {}
        return {"request_id":rid,"status":state,"progress":str(e.get("progress",""))[:300],
                "result":str(e.get("result",""))[:1000],"error":str(e.get("error",""))[:500],
                "target":str(e.get("target",""))[:32],"commit":str(e.get("commit",""))[:40]}

    def snapshot(self,rec):
        # Results are visible only to the currently linked, verified account;
        # revoke permission prevents new requests but retains the result of
        # work already authorized in this generation.
        if not rec.get("enabled") or not self.relay.access_verified() or rec.get("update_generation")!=rec.get("generation"):return []
        results=[];changed=False
        for rid,e in list(rec.get("remote_updates",{}).items())[-10:]:
            if not isinstance(e,dict) or e.get("generation")!=rec.get("generation"):continue
            status=e.get("status")
            before=(status,e.get("progress"),e.get("result"),e.get("error"))
            if status=="checking" and rid!=self.worker_id:
                e.update(status="interrupted",progress="",error="Verificação interrompida; solicite novamente.");changed=True
            if status in {"starting","installing","restarting"} and rid!=self.worker_id:
                u=self.updater()
                # Nonblocking read avoids a deadlock with local check/install.
                got=bool(u and u.lock.acquire(blocking=False))
                try:
                    if got:
                        state=u.state();progress=state.get("status") or {}
                        match=progress.get("version")==e.get("target") and progress.get("commit")==e.get("commit")
                        phase=progress.get("phase") if match else None
                        if phase=="success" and state.get("version")==e.get("target"):
                            e.update(status="completed",progress="",result="Atualização concluída: "+e["target"]+".");changed=True
                        elif phase=="failed":
                            e.update(status="failed",progress="",error=str(progress.get("message") or "Atualização não concluída.")[:500]);changed=True
                        elif phase in {"download","handoff","preflight","restarting"}:
                            e.update(status="restarting" if phase in {"handoff","restarting","preflight"} else "installing",
                                     progress=str(progress.get("message") or "Atualizando…")[:240]+(" ("+str(progress["progress"])+"%)" if type(progress.get("progress")) is int else ""));changed=True
                            # A crash in the old process must not wait forever.
                            if not state.get("active") and time.time()-float(e.get("created",0))>900:
                                e.update(status="interrupted",progress="",error="Atualização interrompida; confira a versão e solicite novamente.")
                        elif not state.get("active"):
                            e.update(status="interrupted",progress="",error="Atualização não iniciada; solicite novamente.");changed=True
                finally:
                    if got:u.lock.release()
            if before!=(e.get("status"),e.get("progress"),e.get("result"),e.get("error")):
                e["updated"]=time.time();changed=True
            results.append({"request_id":rid,"kind":"update","status":e.get("status","failed"),
                            "progress":str(e.get("progress",""))[:300],"result":str(e.get("result",""))[:1000],"error":str(e.get("error",""))[:500]})
        if changed:self.relay._write(rec)
        return results
