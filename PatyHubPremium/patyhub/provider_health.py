"""Local, privacy-preserving observations of real provider inference attempts.

No probes, background calls, raw errors, messages, keys or speculative balance
estimates. Records represent only this installation's workload since the currently
configured account/model revision. A transport that fails before billing is still
an observed attempt; the metrics must not be treated as usage/cost billing.
"""
from __future__ import annotations

import collections
import hashlib
import json
import statistics
import time
from .providers import ProviderError
from .store import StoreError, now

KIND = "provider_health"
LIMIT = 30
OUTCOMES = ("success", "failure", "cancelled")
ERRORS = frozenset({
    "authentication", "certificate", "configuration", "model_response",
    "provider", "quota", "rate_limit", "request", "timeout", "tokens",
    "transport", "unexpected",
})


def _revision(account):
    # Only non-secret identity metadata. No hashes derived from API keys.
    fields = ("consent_revision", "url", "adapter", "model", "model_mode", "model_policy")
    return hashlib.sha256(json.dumps([account.get(k, "") for k in fields],
                                     separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _empty():
    return {"attempts":0, "successes":0, "failures":0, "cancelled":0,
            "recent_attempts":0, "recent_success_rate_pct":None,
            "median_success_latency_ms":None, "last_attempt":None,
            "scope":"local_inference_observations", "recent_window":LIMIT}


class ProviderHealth:
    def __init__(self, store, clock=time.monotonic):
        self.store = store
        self.clock = clock

    def observe(self, caller, account, config, secret, system, prompt, cancel=None):
        """Observe exactly one existing inference attempt, without altering it."""
        started = self.clock()
        outcome = "failure"
        error = "unexpected"
        try:
            reply = caller(config, secret, system, prompt, cancel)
            outcome = "success" if isinstance(reply, str) and reply.strip() else "failure"
            error = None if outcome == "success" else "model_response"
            return reply
        except ProviderError as exc:
            outcome = "cancelled" if exc.kind == "cancelled" else "failure"
            error = exc.kind if exc.kind in ERRORS else "unexpected"
            raise
        finally:
            if cancel is not None and cancel.is_set():
                outcome, error = "cancelled", None
            elapsed = min(3600000, max(0, round((self.clock() - started) * 1000)))
            # Observation must never change the outcome, failover, or side effects
            # of inference when persistence is unavailable.
            try:
                self._record(account, outcome, elapsed, error)
            except Exception:
                pass

    def _record(self, account, outcome, latency_ms, error):
        pid = account.get("id")
        if not isinstance(pid, str) or not pid:
            return
        revision = _revision(account)
        with self.store.lock:
            # The account may have changed while inference ran; old results do not
            # describe the new configuration and may not overwrite its records.
            current = self.store.get("provider", pid)
            if _revision(current) != revision:
                return
            entry = {"ended_at":now(), "outcome":outcome, "latency_ms":latency_ms}
            if outcome == "failure":
                entry["error_kind"] = error if error in ERRORS else "unexpected"
            try:
                self.store.get(KIND, pid)
            except StoreError:
                self.store.create(KIND, {"id":pid, "revision":revision, "totals":{outcome:1}, "recent":[entry]})
                return
            def update(doc):
                if doc.get("revision") != revision:
                    doc.update(revision=revision,totals={},recent=[])
                totals = doc.setdefault("totals", {})
                totals[outcome] = int(totals.get(outcome, 0)) + 1
                doc["recent"] = (doc.get("recent", []) + [entry])[-LIMIT:]
            self.store.modify(KIND, pid, update)

    def public(self, account, observations=None):
        """Return only measured aggregates for the current revision."""
        summary = _empty()
        try:
            record = observations.get(account["id"]) if observations is not None else self.store.get(KIND, account["id"])
            if not record or record.get("revision") != _revision(account):
                return summary
            totals = record.get("totals", {})
            recent = record.get("recent", [])[-LIMIT:]
            counts = collections.Counter(x["outcome"] for x in recent)
            successes = [x["latency_ms"] for x in recent if x["outcome"] == "success"]
            completed = counts["success"] + counts["failure"]
            summary.update(
                attempts=sum(totals.get(k, 0) for k in OUTCOMES),
                successes=totals.get("success", 0),
                failures=totals.get("failure", 0),
                cancelled=totals.get("cancelled", 0),
                recent_attempts=len(recent),
                recent_success_rate_pct=round(counts["success"] * 100 / completed, 1) if completed else None,
                median_success_latency_ms=round(statistics.median(successes)) if successes else None,
                last_attempt=recent[-1] if recent else None,
            )
        except Exception:
            return _empty()
        return summary

    def public_providers(self):
        # Batch the read: refreshing the UI should not introduce network calls or
        # one database query per provider account.
        try:
            observations = {p["id"]:p for p in self.store.all(KIND)}
        except Exception:
            observations = {}
        return [dict(self.store.public_provider(p), health=self.public(p,observations))
                for p in self.store.all("provider")]
