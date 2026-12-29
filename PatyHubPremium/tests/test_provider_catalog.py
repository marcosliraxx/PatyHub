"""Model discovery and failover classifications; never calls remote providers."""
import io
import json
import threading
import unittest
from urllib.error import HTTPError, URLError
from unittest.mock import Mock, patch
from patyhub import providers as p


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.key = "unreal-test-only-secret"
        self.catalogue = {x["id"]:x for x in p.get_provider_catalog()}

    def test_presets_secure_and_dynamic(self):
        self.assertEqual(len(self.catalogue),13)
        for name, item in self.catalogue.items():
            if name != "custom":
                cfg=p.validate_provider({**item,"model":"test-model"})
                self.assertTrue(cfg["url"].startswith(("https://","http://localhost:")))
            if item["requires_key"] and name!="custom":
                self.assertTrue(item["key_url"].startswith("https://"))
            self.assertNotIn("default_model",item)

    def test_openai_discovery_filters_and_auth(self):
        data={"data":[{"id":"alpha-chat"},{"id":"text-embedding"},{"id":self.key},
                      {"id":"beta-chat","name":"key "+self.key}]}
        with patch.object(p,"_read_response",return_value=data) as transport:
            result=p.list_models(self.catalogue["openai"],self.key)
        req=transport.call_args.args[0]
        self.assertEqual(req.get_method(),"GET")
        self.assertIsNone(req.data)
        self.assertNotIn(self.key,req.full_url)
        self.assertEqual(req.get_header("Authorization"),"Bearer "+self.key)
        self.assertEqual(req.full_url,"https://api.openai.com/v1/models")
        self.assertEqual([m["id"] for m in result],["alpha-chat","beta-chat"])
        self.assertNotIn(self.key,str(result))

    def test_openrouter_key_checked_before_public_listing(self):
        replies=[{"data":{"label":self.key}},{"data":[{"id":"provider/chat"}]}]
        with patch.object(p,"_read_response",side_effect=replies) as transport:
            rows=p.list_models(self.catalogue["openrouter"],self.key)
        self.assertEqual(rows,[{"id":"provider/chat","name":"provider/chat"}])
        urls=[call.args[0].full_url for call in transport.call_args_list]
        self.assertEqual(urls,["https://openrouter.ai/api/v1/key","https://openrouter.ai/api/v1/models"])
        with patch.object(p,"_read_response",return_value={"data":{"is_management_key":True}}),self.assertRaises(p.ProviderError):
            p.list_models(self.catalogue["openrouter"],self.key)

    def test_gemini_pagination_and_chat_only(self):
        pages=[{"models":[{"name":"models/gemini-test","displayName":"Gemini Test",
                         "supportedGenerationMethods":["generateContent"]},
                        {"name":"models/embedding-test","supportedGenerationMethods":["embedContent"]}],"nextPageToken":"cursor"},
               {"models":[{"name":"models/gemini-next","supportedGenerationMethods":["generateContent"]}]}]
        with patch.object(p,"_read_response",side_effect=pages) as transport:
            rows=p.list_models(self.catalogue["gemini"],self.key)
        self.assertEqual([r["id"] for r in rows],["gemini-test","gemini-next"])
        first,second=[r.args[0] for r in transport.call_args_list]
        self.assertEqual(first.get_header("X-goog-api-key"),self.key)
        self.assertEqual(second.full_url,first.full_url+"?pageToken=cursor")

    def test_anthropic_pagination(self):
        pages=[{"data":[{"id":"claude-x","display_name":"Claude X"}],"has_more":True,"last_id":"claude-x"},
               {"data":[{"id":"claude-y"}],"has_more":False}]
        with patch.object(p,"_read_response",side_effect=pages) as transport:
            rows=p.list_models(self.catalogue["anthropic"],self.key)
        self.assertEqual(len(rows),2)
        req=transport.call_args_list[1].args[0]
        self.assertTrue(req.full_url.endswith("/models?after_id=claude-x"))
        self.assertEqual(req.get_header("X-api-key"),self.key)
        self.assertEqual(req.get_header("Anthropic-version"),"2023-06-01")

    def test_special_routes_and_custom(self):
        fixtures=[
            ("fireworks","https://api.fireworks.ai/v1/accounts/fireworks/models",{"models":[{"name":"accounts/fireworks/models/test"}]}),
            ("deepseek","https://api.deepseek.com/models",{"data":[{"id":"test"}]}),
            ("together","https://api.together.ai/v1/models",[{"id":"test","type":"chat"}]),
            ("ollama","http://localhost:11434/v1/models",{"data":[{"id":"test"}]}),
        ]
        for name,url,data in fixtures:
            with self.subTest(name=name),patch.object(p,"_read_response",return_value=data) as transport:
                self.assertEqual(len(p.list_models(self.catalogue[name],"" if name=="ollama" else self.key)),1)
                req=transport.call_args.args[0]
                self.assertEqual(req.full_url,url)
                if name=="ollama": self.assertIsNone(req.get_header("Authorization"))
        custom={"adapter":"openai","url":"https://example.invalid/custom/v1/chat/completions"}
        with patch.object(p,"_read_response",return_value={"data":[]}) as transport:
            self.assertEqual(p.list_models(custom,self.key),[])
            self.assertEqual(transport.call_args.args[0].full_url,"https://example.invalid/custom/v1/models")

    def test_discovery_cancel_and_invalid(self):
        cancel=threading.Event();cancel.set()
        with patch.object(p,"_read_response") as t,self.assertRaises(p.ProviderError) as caught:
            p.list_models(self.catalogue["openai"],self.key,cancel)
        t.assert_not_called()
        self.assertFalse(caught.exception.retryable)
        for invalid in ({"url":"http://remote.example/v1"}, {"url":"https://user:pass@remote.example/v1"}, {"url":"https://remote.example/v1?secret=foo"}):
            with patch.object(p,"_read_response") as t,self.assertRaises(p.ProviderError):
                p.list_models(invalid,self.key)
            t.assert_not_called()

    def test_status_classification(self):
        for status in (400,401,402,403,404,408,429,500,503):
            with self.subTest(status=status):
                opener=Mock()
                opener.open.side_effect=HTTPError("https://invalid.example/"+self.key,status,self.key,{},io.BytesIO(self.key.encode()))
                with patch.object(p,"build_opener",return_value=opener),self.assertRaises(p.ProviderError) as caught:
                    p.call_provider({"model":"test"},self.key,"","hello")
                self.assertEqual(caught.exception.retryable,status not in (400,404))
                self.assertEqual(caught.exception.status,status)
                self.assertNotIn(self.key,str(caught.exception))

    def test_error_payload_quota_and_nonretryable_context(self):
        for code,eligible in [("insufficient_quota",True),("context_length_exceeded",False)]:
            with patch.object(p,"_read_response",return_value={"error":{"code":code,"message":self.key}}),self.assertRaises(p.ProviderError) as caught:
                p.call_provider({"model":"test"},self.key,"","hello")
            self.assertEqual(caught.exception.retryable,eligible)
            self.assertNotIn(self.key,str(caught.exception))

    def test_token_limit_and_transport(self):
        with patch.object(p,"_read_response",return_value={"choices":[{"finish_reason":"length","message":{"content":"partial"}}]}),self.assertRaises(p.ProviderError) as caught:
            p.call_provider({"model":"test"},self.key,"","hello")
        self.assertTrue(caught.exception.retryable)
        self.assertEqual(caught.exception.kind,"tokens")
        opener=Mock();opener.open.side_effect=URLError("offline")
        with patch.object(p,"build_opener",return_value=opener),self.assertRaises(p.ProviderError) as caught:
            p.call_provider({"model":"test"},self.key,"","hello")
        self.assertTrue(caught.exception.retryable)

    def test_canonical_url_key_binding(self):
        cfg={"adapter":"openai","url":"https://API.EXAMPLE.COM:443/v1/"}
        self.assertEqual(p.canonical_provider_url(cfg),"openai|https://api.example.com/v1")
        self.assertNotEqual(p.canonical_provider_url(cfg),p.canonical_provider_url({**cfg,"url":"https://api.example.com/v2"}))
        self.assertNotEqual(p.canonical_provider_url(cfg),p.canonical_provider_url({**cfg,"adapter":"anthropic"}))

    def test_recommendation_and_explicit_minimal_test(self):
        rows=[{"id":"big-model-preview"},{"id":"small-chat"},{"id":"other"}]
        self.assertEqual(p.recommend_model(rows),"small-chat")
        self.assertEqual(p.recommend_model(rows,"other"),"other")
        self.assertEqual(p.recommend_model([]),"")
        with patch.object(p,"call_provider",return_value="OK") as call:
            data=p.test_connection({"model":"small-chat"},self.key)
        self.assertTrue(data["ok"])
        cfg=call.call_args.args[0]
        self.assertLessEqual(cfg["max_tokens"],256)
        self.assertLessEqual(cfg["timeout"],30)
        self.assertEqual(data["model"],"small-chat")


if __name__=="__main__":
    unittest.main()
