import io
import json
import threading
import unittest
from urllib.error import HTTPError
from unittest.mock import patch, Mock

from patyhub import providers


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.secret = "not-a-real-key-987654"

    def call(self, adapter, response, *, url=None, model="test-model", **extra):
        cfg = {"adapter": adapter, "model": model, **extra}
        if url is not None:
            cfg["url"] = url
        with patch.object(providers, "_read_response", return_value=response) as send:
            result = providers.call_provider(cfg, self.secret, "System guidance", "Request text")
            send.assert_called_once()
            req, timeout, cancel = send.call_args.args
        self.assertNotIn(self.secret, req.full_url)
        self.assertNotIn(self.secret, req.data.decode())
        self.assertTrue(5 <= timeout <= 90)
        return result, req, json.loads(req.data), {k.lower(): v for k, v in req.header_items()}

    def test_openai(self):
        result, req, body, headers = self.call("openai", {"choices": [{"message": {"content": "Hello"}, "finish_reason": "stop"}]})
        self.assertEqual(result, "Hello")
        self.assertEqual(req.full_url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(headers["authorization"], "Bearer " + self.secret)
        self.assertEqual(body["max_completion_tokens"], 4096)
        self.assertEqual(body["messages"], [{"role":"system","content":"System guidance"},{"role":"user","content":"Request text"}])
        self.assertFalse(body["stream"])

    def test_openai_compatible_exact_path(self):
        result, req, body, _ = self.call("openai-compatible", {"choices": [{"message": {"content": [{"type": "text", "text": "A"}, {"type": "text", "text": "B"}]}}]}, url="https://example.invalid/custom/v1/chat/completions/")
        self.assertEqual(result, "A\nB")
        self.assertEqual(req.full_url, "https://example.invalid/custom/v1/chat/completions")
        self.assertEqual(body["max_tokens"], 4096)

    def test_anthropic(self):
        result, req, body, headers = self.call("anthropic", {"content": [{"type":"thinking","thinking":"private"},{"type":"text","text":"Answer"}]})
        self.assertEqual(req.full_url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(headers["x-api-key"], self.secret)
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertNotIn("authorization", headers)
        self.assertEqual(body["system"], "System guidance")
        self.assertEqual(body["messages"], [{"role":"user", "content":"Request text"}])
        self.assertEqual(result, "Answer")

    def test_gemini(self):
        result, req, body, headers = self.call("gemini", {"candidates":[{"content":{"parts":[{"text":"internal","thought":True},{"text":"Public answer"}]}}]}, model="models/gemini-test")
        self.assertEqual(result, "Public answer")
        self.assertEqual(req.full_url,"https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent")
        self.assertEqual(headers["x-goog-api-key"], self.secret)
        self.assertEqual(body["systemInstruction"], {"parts":[{"text":"System guidance"}]})
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], 4096)

    def test_url_validation_rejects_unsafe_schemes_userinfo_query(self):
        urls = ["http://example.invalid/v1", "file:///tmp/data", "https://key@host.invalid/v1", "https://host.invalid/v1?k=secret", "https://host.invalid/#token", "https://host.invalid/../v1", "https://host.invalid/%2e%2e", "http://127.0.0.1.example.invalid/v1", "https://host.invalid:99999/v1", "https://host.invalid\\@attacker.invalid", "https://bad\n.invalid/"]
        for url in urls:
            with self.subTest(url=url), self.assertRaises(providers.ProviderError):
                providers.validate_provider({"url":url,"model":"x","adapter":"openai"})
        for url in ["http://localhost:11434/v1", "http://127.0.0.1:8000/v1", "http://[::1]:8000/v1"]:
            self.assertTrue(providers.validate_provider({"url":url,"model":"x"})["loopback"])

    def test_allow_keyless_loopback_only(self):
        with patch.object(providers,"_read_response", return_value={"choices":[{"message":{"content":"OK"}}]}) as send:
            self.assertEqual(providers.call_provider({"adapter":"openai","model":"x","url":"http://localhost:8000/v1"}, "", "", "hi"), "OK")
            self.assertNotIn("Authorization", dict(send.call_args.args[0].header_items()))
        with self.assertRaises(providers.ProviderError):
            providers.call_provider({"adapter":"openai","model":"x"}, "", "", "hi")

    def test_reject_invalid_configuration(self):
        for config in [{"adapter":"unknown","model":"x"},{"model":"x","timeout":500},{"model":"x","max_tokens":0},{"adapter":"gemini","model":"../../x"},{"adapter":"gemini","model":"x","url":"https://example.invalid/v1/models/y:generateContent"}]:
            with self.subTest(config=config), self.assertRaises(providers.ProviderError):
                providers.validate_provider(config)

    def test_cancel_before_network(self):
        cancel=threading.Event(); cancel.set()
        with patch.object(providers,"_read_response") as send, self.assertRaisesRegex(providers.ProviderError,"cancelada"):
            providers.call_provider({"model":"model"},self.secret,"","text",cancel)
        send.assert_not_called()

    def test_cancel_after_network(self):
        cancel=threading.Event()
        def reply(*args):
            cancel.set()
            return {"choices":[{"message":{"content":"result"}}]}
        with patch.object(providers,"_read_response",side_effect=reply), self.assertRaisesRegex(providers.ProviderError,"cancelada"):
            providers.call_provider({"model":"model"},self.secret,"","text",cancel)

    def test_missing_and_truncated_replies(self):
        for data in [{}, {"choices":[]}, {"choices":[{"finish_reason":"length","message":{"content":"truncated"}}]}, {"choices":[{"message":{"content":None}}]}, {"error":{"message":self.secret}}]:
            with self.subTest(data=data), patch.object(providers,"_read_response",return_value=data), self.assertRaises(providers.ProviderError) as caught:
                providers.call_provider({"model":"m"},self.secret,"","text")
            self.assertNotIn(self.secret,str(caught.exception))

    def test_secret_redaction_from_success(self):
        reply={"choices":[{"message":{"content":"API key: "+self.secret}}]}
        with patch.object(providers,"_read_response",return_value=reply):
            self.assertEqual(providers.call_provider({"model":"m"},self.secret,"","text"), "API key: [CHAVE PROTEGIDA]")

    def test_http_error_does_not_include_provider_body_or_url(self):
        fake=Mock(); fake.open.side_effect=HTTPError("https://example.invalid/"+self.secret, 401, self.secret, {}, io.BytesIO(self.secret.encode()))
        with patch.object(providers,"build_opener",return_value=fake),self.assertRaises(providers.ProviderError) as caught:
            providers.call_provider({"model":"m"},self.secret,"","text")
        self.assertIn("401",str(caught.exception))
        self.assertNotIn(self.secret,str(caught.exception))

    def test_redirect_response_blocked(self):
        fake=Mock(); fake.open.side_effect=HTTPError("https://example.invalid",302,"redirect",{"Location":"https://attacker.invalid"},io.BytesIO(b""))
        with patch.object(providers,"build_opener",return_value=fake),self.assertRaisesRegex(providers.ProviderError,"Redirecionamento"):
            providers.call_provider({"model":"m"},self.secret,"","text")
        self.assertIsNone(providers._NoRedirect().redirect_request(None,None,302,None,None,"https://attacker.invalid"))

    def test_malformed_response_does_not_leak(self):
        class Response(io.BytesIO):
            headers={}
        fake=Mock(); fake.open.return_value=Response(self.secret.encode())
        with patch.object(providers,"build_opener",return_value=fake),self.assertRaises(providers.ProviderError) as caught:
            providers.call_provider({"model":"m"},self.secret,"","text")
        self.assertIn("JSON",str(caught.exception))
        self.assertNotIn(self.secret,str(caught.exception))

    def test_real_transport_reading_with_fake_open(self):
        class Response(io.BytesIO):
            headers={}
        fake=Mock(); fake.open.return_value=Response(json.dumps({"choices":[{"message":{"content":"OK"}}]}).encode())
        with patch.object(providers,"build_opener",return_value=fake):
            self.assertEqual(providers.call_provider({"model":"m"},self.secret,"","text"), "OK")
        self.assertEqual(fake.open.call_args.kwargs, {"timeout":60})


if __name__ == "__main__":
    unittest.main()
