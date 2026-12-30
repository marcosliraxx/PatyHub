"""Offline Realtime contract tests. No HTTP network calls."""
import copy
import io
import json
import time
import unittest
from urllib.error import HTTPError

from patyhub.realtime_voice import RealtimeVoice, RealtimeError, MODEL, MODEL_URL, TOKEN_URL


class FakeStore:
    def __init__(self):
        self.rows = {
            "direct": {"id":"direct", "name":"OpenAI", "url":MODEL_URL, "adapter":"openai"},
            "router": {"id":"router", "name":"OpenRouter", "url":"https://openrouter.ai/api/v1", "adapter":"openai"},
            "empty": {"id":"empty", "name":"Empty", "url":MODEL_URL, "adapter":"openai"},
            "evil": {"id":"evil", "name":"Wrong", "url":"https://api.openai.com.example.test/v1", "adapter":"openai"},
        }
        self.keys = {"direct":"sk-never-return", "router":"sk-router", "evil":"sk-evil", "empty":""}

    def all(self, kind):
        return list(copy.deepcopy(self.rows).values())

    def get(self, kind, id):
        return copy.deepcopy(self.rows[id])

    def secret(self, provider):
        return self.keys[provider["id"]]


class FakeOpener:
    def __init__(self, payload=None, status=None):
        self.requests = []
        self.payload = payload
        self.status = status

    def open(self, req, timeout):
        self.requests.append((req, timeout))
        if self.status:
            raise HTTPError(req.full_url, self.status, "remote details sk-never-return", {}, None)
        result = self.payload or {"value":"ek_fixture_secret", "expires_at": int(time.time())+60}
        return io.BytesIO(json.dumps(result).encode("utf-8"))


class RealtimeTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore()
        self.opener = FakeOpener()
        self.voice = RealtimeVoice(self.store, self.opener)

    def start(self):
        prepare = self.voice.prepare("direct")
        return self.voice.start("direct", prepare["consent_key"], True)

    def test_available_direct_accounts_only(self):
        accounts = self.voice.available()
        self.assertEqual([a["id"] for a in accounts], ["direct"])
        self.assertNotIn("sk-never-return", json.dumps(accounts))
        with self.assertRaises(RealtimeError):
            self.voice.prepare("router")
        with self.assertRaises(RealtimeError):
            self.voice.prepare("evil")
        self.assertFalse(self.opener.requests)

    def test_prepare_local_and_explicit_consent(self):
        prepared = self.voice.prepare("direct")
        self.assertFalse(self.opener.requests)
        self.assertNotIn("sk-never-return", json.dumps(prepared))
        with self.assertRaises(RealtimeError):
            self.voice.start("direct", prepared["consent_key"], "true")
        self.assertFalse(self.opener.requests)

    def test_reviewed_voice_preferences_bound_to_consent(self):
        prefs={"voice":"cedar","rate":1.15,"style":"calm","maturity":"mature_adult"}
        prepared=self.voice.prepare("direct",prefs)
        self.assertEqual(prepared["voice"],"cedar")
        self.assertEqual(prepared["preferences"],prefs)
        self.assertEqual(len(self.opener.requests),0)
        result=self.voice.start("direct",prepared["consent_key"],True)
        self.assertEqual(result["voice"],"cedar")
        session=json.loads(self.opener.requests[-1][0].data)["session"]
        self.assertEqual(session["audio"]["output"],{"voice":"cedar","speed":1.15})
        self.assertIn("serena",session["instructions"])
        self.assertIn("adulta madura",session["instructions"])
        self.voice.stop(result["session_id"])
        with self.assertRaises(RealtimeError):self.voice.prepare("direct",{"voice":"unknown"})
        with self.assertRaises(RealtimeError):self.voice.prepare("direct",{"style":"custom"})
        with self.assertRaises(RealtimeError):self.voice.prepare("direct",{"rate":10})
        with self.assertRaises(RealtimeError):self.voice.prepare("direct",{"prompt":"secret"})

    def test_preview_is_consent_bound_and_has_no_server_vad(self):
        prep=self.voice.prepare("direct",{"voice":"cedar","preview":True})
        self.assertTrue(prep["preferences"]["preview"])
        self.assertIn("microfone permanece desligado",prep["notice"])
        call=self.voice.start("direct",prep["consent_key"],True)
        session=json.loads(self.opener.requests[-1][0].data)["session"]
        self.assertIsNone(session["audio"]["input"]["turn_detection"])
        self.assertEqual(session["audio"]["output"]["voice"],"cedar")
        self.voice.stop(call["session_id"])
        with self.assertRaises(RealtimeError):self.voice.prepare("direct",{"preview":"true"})

    def test_ga_mint_request_and_ephemeral_only(self):
        result = self.start()
        self.assertEqual(result["client_secret"], "ek_fixture_secret")
        self.assertNotIn("sk-never-return", json.dumps(result))
        request, timeout = self.opener.requests[0]
        self.assertEqual(request.full_url, TOKEN_URL)
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-never-return")
        self.assertEqual(timeout, 20)
        data = json.loads(request.data)
        self.assertEqual(data["expires_after"]["seconds"], 60)
        session = data["session"]
        self.assertEqual(session["type"], "realtime")
        self.assertEqual(session["model"], MODEL)
        self.assertEqual(session["audio"]["output"]["voice"], "marin")
        self.assertEqual(session["tools"], [])
        self.assertEqual(session["tool_choice"], "none")
        self.assertNotIn("history", data)

    def test_stale_credentials_rejected_before_http(self):
        prepared = self.voice.prepare("direct")
        self.store.keys["direct"] = "sk-replaced"
        with self.assertRaises(RealtimeError):
            self.voice.start("direct", prepared["consent_key"], True)
        self.assertFalse(self.opener.requests)

    def test_single_active_and_stop(self):
        result = self.start()
        with self.assertRaises(RealtimeError):
            self.voice.prepare("direct")
        self.voice.stop("wrong-id")
        with self.assertRaises(RealtimeError):
            self.voice.prepare("direct")
        self.assertTrue(self.voice.stop(result["session_id"])["ok"])
        self.start()
        self.assertEqual(len(self.opener.requests), 2)

    def test_consents_single_use_and_ttl(self):
        prepared = self.voice.prepare("direct")
        self.voice._prepared["until"] = time.monotonic() - 1
        with self.assertRaises(RealtimeError):
            self.voice.start("direct", prepared["consent_key"], True)
        self.assertFalse(self.opener.requests)
        prepared = self.voice.prepare("direct")
        session = self.voice.start("direct", prepared["consent_key"], True)
        self.voice.stop(session["session_id"])
        with self.assertRaises(RealtimeError):
            self.voice.start("direct", prepared["consent_key"], True)

    def test_remote_errors_are_sanitized_and_release_session(self):
        self.opener.status = 429
        with self.assertRaises(RealtimeError) as err:
            self.start()
        self.assertNotIn("sk-never-return", str(err.exception))
        self.opener.status = None
        self.assertEqual(self.start()["client_secret"], "ek_fixture_secret")

    def test_invalid_ephemeral_never_exposed(self):
        self.opener.payload = {"value":"sk-never-return","expires_at":int(time.time())+60}
        with self.assertRaises(RealtimeError) as err:
            self.start()
        self.assertNotIn("sk-never-return", str(err.exception))
        self.opener.payload = {"value":"ek_expired","expires_at":int(time.time())-1}
        with self.assertRaises(RealtimeError):
            self.start()

    def test_active_reservation_expiry(self):
        self.start()
        self.voice._active["deadline"] = time.monotonic() - 1
        self.start()
        self.assertEqual(len(self.opener.requests), 2)


if __name__ == "__main__":
    unittest.main()

