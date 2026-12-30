"""Measured provider observations; no network or billable API calls."""
import json
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from patyhub.engine import Engine, Control
from patyhub.model_pool import ModelPool
from patyhub.provider_health import ProviderHealth, KIND, LIMIT
from patyhub.providers import ProviderError
from patyhub.store import Store


class ProviderHealthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(self.tmp.name)
        self.p = self.make_provider("Account A")
        self.t = 0.0
        self.health = ProviderHealth(self.store, lambda: self.t)
        self.cancel = threading.Event()

    def tearDown(self):
        self.tmp.cleanup()

    def make_provider(self, name):
        return self.store.create("provider", {"name":name, "url":"http://localhost:11434/v1",
            "model":"fixture-chat", "adapter":"openai", "timeout":20, "max_tokens":100,
            "consent_revision":"fixture-revision"})

    def observe(self, reply="response-private", error=None, duration=0.18, cancel=None, account=None):
        account = account or self.p
        def call(*args):
            self.t += duration
            if error:
                raise error
            return reply
        return self.health.observe(call, account, account, "key-private", "system-private",
                                   "prompt-private", cancel or self.cancel)

    def test_measures_attempts_latency_and_rate_without_sensitive_content(self):
        self.assertIsNone(self.health.public(self.p)["recent_success_rate_pct"])
        self.assertEqual(self.observe(duration=0.2),"response-private")
        self.observe(duration=0.4)
        with self.assertRaises(ProviderError):
            self.observe(error=ProviderError("private-error-body",kind="quota",status=402),duration=0.5)
        health=self.health.public(self.p)
        self.assertEqual(health["attempts"],3)
        self.assertEqual(health["successes"],2)
        self.assertEqual(health["failures"],1)
        self.assertEqual(health["recent_success_rate_pct"],66.7)
        self.assertEqual(health["median_success_latency_ms"],300)
        self.assertEqual(health["last_attempt"]["error_kind"],"quota")
        dump=json.dumps(self.store.get(KIND,self.p["id"]))
        for text in ("response-private","key-private","system-private","prompt-private","private-error-body"):
            self.assertNotIn(text,dump)
        self.assertEqual(ProviderHealth(Store(self.tmp.name)).public(self.p),health)

    def test_cancellation_separate_and_no_extra_call(self):
        self.observe()
        cancel=threading.Event()
        def call(*args):
            cancel.set()
            raise ProviderError("cancelled",kind="timeout")
        mock=Mock(side_effect=call)
        with self.assertRaises(ProviderError):
            self.health.observe(mock,self.p,self.p,"","", "run",cancel)
        mock.assert_called_once()
        health=self.health.public(self.p)
        self.assertEqual(health["cancelled"],1)
        self.assertEqual(health["failures"],0)
        self.assertEqual(health["recent_success_rate_pct"],100.0)
        self.assertEqual(health["last_attempt"]["outcome"],"cancelled")
        self.assertNotIn("error_kind",health["last_attempt"])

    def test_revision_change_and_late_old_attempt_never_pollute_new_config(self):
        self.observe()
        previous=self.p
        updated=self.store.modify("provider",previous["id"],lambda p:p.update(model="other",consent_revision="new"))
        self.assertEqual(self.health.public(updated)["attempts"],0)
        self.observe(account=updated)
        self.observe(account=previous)
        result=self.health.public(updated)
        self.assertEqual(result["attempts"],1)
        self.assertEqual(self.health.public(previous)["attempts"],0)

    def test_recent_bounded_and_accounts_distinct(self):
        other=self.make_provider("Account B")
        for _ in range(LIMIT+5):
            self.observe()
        self.observe(account=other)
        self.assertEqual(len(self.store.get(KIND,self.p["id"])["recent"]),LIMIT)
        self.assertEqual(self.health.public(self.p)["attempts"],LIMIT+5)
        self.assertEqual(self.health.public(other)["attempts"],1)

    def test_storage_failure_does_not_change_results_or_trigger_retry(self):
        caller=Mock(return_value="ok")
        with patch.object(self.health,"_record",side_effect=RuntimeError("disk unavailable")):
            self.assertEqual(self.health.observe(caller,self.p,self.p,"","", "run",self.cancel),"ok")
        caller.assert_called_once()

    def test_concurrent_observations_no_count_loss(self):
        workers=[threading.Thread(target=lambda:self.health.observe(lambda *args:"ok",self.p,self.p,"","", "run",self.cancel)) for _ in range(12)]
        for worker in workers:worker.start()
        for worker in workers:worker.join(timeout=5)
        self.assertEqual(self.health.public(self.p)["successes"],12)

    def test_model_pool_and_mission_failover_use_real_observations(self):
        second=self.make_provider("Account B")
        def caller(cfg,*args):
            if cfg["id"]==self.p["id"]:
                raise ProviderError("rate limit",retryable=True,kind="rate_limit",status=429)
            return "response"
        engine=Engine(self.store,caller=caller)
        try:
            pairs=[engine._provider_snapshot(x["id"]) for x in (self.p,second)]
            snapshot=engine.model_pool.snapshot(pairs)
            result=engine.model_pool.call(pairs,snapshot,"system","prompt",self.cancel,
                        time.monotonic()+45,lambda event:None,lambda:None)
            self.assertEqual(result[0],"response")
            # Separate mission route, still one observation per actual attempt.
            mid=self.store.mission_new("x","",self.p["id"])["id"]
            c=Control();c.route_lock=threading.RLock();c.unavailable=set()
            c.fallback_pairs=[pairs[1]];c.mission_id=mid
            self.assertEqual(engine._call(pairs[0],"system","prompt",c),"response")
            public={p["id"]:p["health"] for p in engine.public_state()["providers"]}
            self.assertEqual(public[self.p["id"]]["failures"],2)
            self.assertEqual(public[second["id"]]["successes"],2)
            self.assertEqual(public[self.p["id"]]["last_attempt"]["error_kind"],"rate_limit")
        finally:
            engine.shutdown()


if __name__=="__main__":unittest.main()
