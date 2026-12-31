"""Opt-in, finite, owner-bound Windows session/energy controls.

No generic shell, remote unlock, elevation, forced exits, scheduling or replay.
The OS receipt is acceptance of a request, not proof of lock/power state.
"""
from __future__ import annotations
import ctypes, json, os, re, secrets, subprocess, time
from pathlib import Path
from contextlib import contextmanager
from .github_update import busy_engine
from .remote_dashboard import RemoteError
from .storage.audit_trail import log

OPS = {"lock", "shutdown", "restart"}
RID = re.compile(r"[a-f0-9]{32}\Z")
TTL = 12
MAX_RECEIPTS = 200
_MESSAGES = {
    "lock": "Windows recebeu a solicitação de bloqueio; o bloqueio não foi verificado.",
    "shutdown": "Windows recebeu a solicitação de desligamento normal; o desligamento não foi verificado.",
    "restart": "Windows recebeu a solicitação de reinicialização normal; a reinicialização não foi verificada.",
}


class WindowsPower:
    @staticmethod
    def supported():
        return os.name == "nt"

    @staticmethod
    def run(operation):
        if operation not in OPS or not WindowsPower.supported():
            return False
        if operation == "lock":
            user = ctypes.WinDLL("user32", use_last_error=True)
            user.LockWorkStation.argtypes = []
            user.LockWorkStation.restype = ctypes.c_int
            return bool(user.LockWorkStation())
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetSystemDirectoryW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint]
        kernel.GetSystemDirectoryW.restype = ctypes.c_uint
        buf = ctypes.create_unicode_buffer(32768)
        n = kernel.GetSystemDirectoryW(buf, len(buf))
        if not 0 < n < len(buf):
            return False
        exe = Path(buf.value) / "shutdown.exe"
        # On Windows a positive timeout implies force. Zero, without /f,
        # requests an ordinary shutdown/restart respecting application vetoes.
        result = subprocess.run([str(exe), "/s" if operation == "shutdown" else "/r", "/t", "0"],
                                shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False, timeout=5,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return result.returncode == 0


class RemotePower:
    def __init__(self, relay, adapter=None, wall_clock=None):
        self.relay = relay
        self.engine = relay.engine
        self.adapter = adapter or WindowsPower()
        self.clock = wall_clock or time.time

    def saved(self, rec):
        rev = rec.get("power_revision")
        return bool(rec.get("mode") == "account" and rec.get("enabled") and rec.get("generation")
                    and rec.get("power_generation") == rec["generation"]
                    and rec.get("remote_power_enabled") is True
                    and isinstance(rev, str) and RID.fullmatch(rev))

    def allowed(self, rec):
        return bool(self.saved(rec) and self.adapter.supported() and self.relay.access_verified()
                    and not getattr(self.engine, "closing", False))

    def busy(self, rec):
        try:
            if busy_engine(self.engine):
                return True
            updater = getattr(self.engine, "github_update", None)
            if updater and (updater.active or updater.busy_extra()):
                return True
            if any(getattr(self.engine, n, None) and getattr(self.engine, n).busy()
                   for n in ("resources", "vision", "local_voice")):
                return True
            if any(isinstance(v, dict) and v.get("status") in {"queued", "checking", "starting", "installing", "restarting"}
                   for v in rec.get("remote_updates", {}).values()):
                return True
            if getattr(self.relay.remote_updates, "worker", None) is not None:
                return True
            if any(isinstance(v, dict) and v.get("status") in {"queued", "checking", "applying", "running"}
                   for v in rec.get("remote_settings_jobs", {}).values()):
                return True
            return any(j.get("status") in {"queued", "dispatching", "running", "paused", "cancelling"}
                       for j in self.engine.autonomy.status().get("jobs", []))
        except Exception:
            return True

    @contextmanager
    def _update_gate(self):
        # Never wait on an updater that may itself await the relay lock.
        lock = getattr(getattr(self.engine, "github_update", None), "lock", None)
        acquired = lock is None or lock.acquire(blocking=False)
        try:
            yield acquired
        finally:
            if lock is not None and acquired:
                lock.release()

    def configure(self, rec, data):
        on = data.get("enabled")
        if set(data) != {"action", "enabled", "confirmed"} or type(on) is not bool or data.get("confirmed") is not True:
            raise RemoteError("Confirme a permissão de energia neste computador.")
        if on and (rec.get("mode") != "account" or not rec.get("enabled") or not rec.get("generation")
                   or not self.relay.access_verified() or not self.adapter.supported()):
            raise RemoteError("Autorize este computador Windows com a conta conectada.")
        rec.update(remote_power_enabled=on, power_generation=rec.get("generation") if on else "",
                   power_revision=secrets.token_hex(16) if on else "", power_receipts={})
        self.relay._write(rec)
        if isinstance(self.relay._portal_ack, dict):
            self.relay._portal_ack.pop("power", None)
        log(self.engine.store, "local", "remote_power", "ALLOW" if on else "REVOKE")
        self.relay.wake.set()

    def snapshot(self, rec):
        if not self.allowed(rec):
            return None
        with self.engine.lock, self._update_gate() as update_free:
            return {"revision": rec["power_revision"], "busy": not update_free or self.busy(rec)}

    def accept(self, rec, rid, obj):
        def ack(accepted, message):
            return {"id": rid, "kind": "power", "accepted": accepted, "message": message}
        if not self.allowed(rec):
            return ack(False, "Energia remota não autorizada nesta Central.")
        try:
            if not isinstance(obj, str) or len(obj) > 240:
                return ack(False, "Solicitação inválida.")
            payload = json.loads(obj)
            if not isinstance(payload, dict) or set(payload) != {"operation", "revision", "expires"}:
                return ack(False, "Solicitação inválida.")
            op, rev, expiry = payload["operation"], payload["revision"], payload["expires"]
            if not isinstance(op, str) or op not in OPS or rev != rec["power_revision"] or type(expiry) is not int:
                return ack(False, "Autorização alterada ou comando inválido.")
            bound = [op, rev, expiry]
            records = rec.setdefault("power_receipts", {})
            old = records.get(rid)
            if old:
                if old.get("command") != bound:
                    return ack(False, "Identificador já utilizado.")
                return old.get("ack") or ack(False, "Solicitação anterior sem confirmação; não será repetida.")
            if not 0 < expiry - self.clock() <= TTL:
                return ack(False, "Solicitação expirada; nenhum comando executado.")
            with self.engine.lock, self._update_gate() as update_free:
                current = self.relay._record()
                if (not update_free or not self.allowed(current) or current.get("generation") != rec.get("generation")
                        or current.get("power_revision") != rev or self.busy(current)
                        or not 0 < expiry - self.clock() <= TTL):
                    return ack(False, "Central ocupada, autorização alterada ou solicitação expirada.")
                if len(records) >= MAX_RECEIPTS:
                    return ack(False, "Limite de comandos atingido. Renove a autorização local.")
                # Persist before effect, even when the OS or connection ends
                # before a receipt can be returned. Never re-run an uncertain request.
                records[rid] = {"command": bound}
                self.relay._write(rec)
                log(self.engine.store, "portal", "remote_power", "REQUESTED", request=rid, operation=op)
                if not 0 < expiry - self.clock() <= TTL:
                    result = ack(False, "Solicitação expirada antes do envio ao Windows.")
                else:
                    try:
                        accepted = self.adapter.run(op) is True
                    except Exception:
                        accepted = False
                    result = ack(accepted, _MESSAGES[op] if accepted else
                                 "Windows não confirmou a solicitação; confira a Central antes de repetir.")
                records[rid]["ack"] = result
                self.relay._write(rec)
                log(self.engine.store, "portal", "remote_power", "REQUEST_ACCEPTED" if result["accepted"] else "UNCONFIRMED",
                    request=rid, operation=op)
                return result
        except Exception:
            return ack(False, "Solicitação sem confirmação; confira a Central antes de repetir.")
