import time, tempfile, unittest, threading
from unittest.mock import patch,Mock
from patyhub.ollama_setup import native_chat,PREFERRED_MODEL
from patyhub.chat import _local_messages, MAX_TEXT, MAX_REPLY, _reply
from patyhub.providers import ProviderError,_extract_text
from patyhub.hosted_chat_sync import ChatMirror
class LongChatTests(unittest.TestCase):
 def test_native_continues_without_duplicate_or_second_user_turn(self):
  messages=[{"role":"system","content":"Responda em português."},{"role":"user","content":"Explique tudo."}]
  sent=[];calls=[]
  def segment(model,msgs,cancel,deadline,**kwargs):
   calls.append(msgs)
   content,reason=("Parte 1: exemplo completo.", "length") if len(calls)==1 else ("Parte 2: conclusão.", "stop")
   kwargs["on_partial"](content);return content,reason
  with patch("patyhub.ollama_setup._native_chat_segment",side_effect=segment):
   response=native_chat(PREFERRED_MODEL,messages,threading.Event(),time.monotonic()+100,on_partial=sent.append)
  self.assertEqual(response,"Parte 1: exemplo completo.\nParte 2: conclusão.")
  self.assertEqual("".join(sent),response)
  self.assertEqual(calls[1][1],messages[-1]);self.assertIn("Continue",calls[1][-1]["content"])
 def test_large_context_and_full_reply(self):
  prompt="Olá, mundo. "*1300
  messages=_local_messages({"instructions":"natural"},[],prompt,voice=True,voice_style="warm",voice_maturity="mature_adult")
  self.assertEqual(messages[-1]["content"],prompt)
  self.assertIn("acolhedora",messages[0]["content"])
  self.assertNotIn("uma ou duas frases",messages[0]["content"])
  self.assertEqual(MAX_TEXT,64000);self.assertEqual(MAX_REPLY,64000)
  reply="texto completo. "*3000
  self.assertEqual(_reply(reply)["text"],reply.strip())
 def test_provider_limit_preserves_received_text(self):
  with self.assertRaises(ProviderError) as cm:
   _extract_text("openai",{"choices":[{"finish_reason":"length","message":{"content":"Primeira parte."}}]})
  self.assertEqual(cm.exception.partial_text,"Primeira parte.")
 def test_sync_large_message_no_truncation(self):
  m={"id":"b"*32,"role":"user","text":"🙂"*64000,"time":"2026-12-30T03:30:00-03:00"}
  store=Mock();store.all.return_value=[{"id":"a"*32,"title":"Longa","updated_at":m["time"],"messages":[m]}]
  mirror=ChatMirror();data=mirror.build(store,"f"*32)
  self.assertEqual(data["page"]["messages"][0]["text"],m["text"])
if __name__=="__main__":unittest.main()
