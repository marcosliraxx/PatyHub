"""Account relay supports text-only local chat on the explicitly approved device."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch,Mock

from patyhub.engine import Engine
from patyhub.store import Store
from patyhub.hosted_mobile import HostedMobile,RemoteError
from patyhub import __version__


class HostedChatTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.engine=Engine(Store(Path(self.temp.name)))
        self.engine.autonomy=Mock();self.engine.autonomy.status.return_value={"policy":{},"jobs":[]}
        self.mobile=HostedMobile(self.engine,request=lambda *a:{"ok":True},seal=lambda t:t,unseal=lambda t:t,start=False)
        self.rec={"id":"hosted-mobile","enabled":True,"mode":"account","generation":"f"*32,"jobs":{}}
        self.mobile._write(self.rec)
        self.mobile.licensed=self.mobile.identity_confirmed=self.mobile.connected=True
        self.mobile.last=time.monotonic()
    def tearDown(self):
        self.mobile.close();self.engine.shutdown();self.temp.cleanup()
    def authorize(self):
        self.mobile.configure({"action":"remote_chat","enabled":True,"confirmed":True})
        return self.mobile._record()
    def command(self,id="a"*32,text="Que horas são?"):
        return {"id":id,"kind":"chat","objective":text,"generation":"f"*32}
    def test_local_opt_in_generation_and_no_private_history(self):
        private=self.engine.chat.create("Privado")
        self.engine.chat.instant(private,"Que horas são?")
        self.assertFalse(self.mobile._snapshot(self.rec)["policy"]["chat"])
        self.assertFalse(self.mobile._process(self.rec,self.command())["accepted"])
        rec=self.authorize()
        self.assertTrue(self.mobile._snapshot(rec)["policy"]["chat"])
        self.assertEqual(self.mobile._snapshot(rec)["client_version"],__version__)
        res=self.mobile._process(rec,self.command())
        self.assertTrue(res["accepted"])
        self.assertTrue(self.mobile._process(rec,self.command())["accepted"])
        chat=rec["portal_chat_id"]
        self.assertNotEqual(chat,private)
        self.assertEqual(len(self.engine.chat.detail(chat)["messages"]),2)
        snapshot=self.mobile._snapshot(rec)
        self.assertEqual(len(snapshot["jobs"]),1)
        self.assertEqual(snapshot["jobs"][0]["kind"],"chat")
        self.assertIn("Belém",snapshot["jobs"][0]["result"])
        self.assertNotIn("Privado",str(snapshot))
        self.mobile.configure({"action":"remote_chat","enabled":False})
        rec=self.mobile._record()
        self.assertFalse(self.mobile._snapshot(rec)["policy"]["chat"])
        self.assertFalse(self.mobile._snapshot(rec)["jobs"])
        self.assertFalse(self.mobile._process(rec,self.command("b"*32))["accepted"])
        rec=self.authorize()
        self.mobile._process(rec,self.command())
        self.assertEqual(len(self.engine.chat.detail(chat)["messages"]),2)
        rec["generation"]="e"*32
        self.assertFalse(self.mobile._snapshot(rec)["policy"]["chat"])
    def test_sync_existing_and_continue_exact_chat_id(self):
        original=self.engine.chat.create("Conversa pessoal")
        self.engine.chat.instant(original,"Que horas são?")
        old=self.mobile._snapshot(self.rec)
        self.assertNotIn("chat_sync",old)
        self.mobile.configure({"action":"remote_chat","enabled":True,"sync_history":True,"confirmed":True})
        rec=self.mobile._record()
        snapshot=self.mobile._snapshot(rec)
        self.assertTrue(snapshot["policy"]["history"])
        self.assertEqual(snapshot["chat_sync"]["catalog"][0]["id"],original)
        self.assertEqual(len(snapshot["chat_sync"]["page"]["messages"]),2)
        self.mobile.chat_mirror.ack(rec["generation"])
        res=self.mobile._process(rec,{**self.command(),"chat_id":original})
        self.assertTrue(res["accepted"]);self.assertEqual(res["chat_id"],original)
        self.assertEqual(len(self.engine.chat.detail(original)["messages"]),4)
        self.assertEqual(len(self.engine.store.all("chat")),1)
        self.assertEqual(self.mobile._process(rec,{**self.command(),"chat_id":original})["chat_id"],original)
        self.assertEqual(len(self.engine.chat.detail(original)["messages"]),4)
        snap=self.mobile._snapshot(rec)
        self.assertEqual(snap["chat_sync"]["page"]["offset"],2)
        self.mobile.configure({"action":"remote_chat","enabled":False})
        self.assertNotIn("chat_sync",self.mobile._snapshot(self.mobile._record()))

    def test_short_greeting_returns_fast_receipt_without_provider_call(self):
        rec=self.authorize()
        with patch.object(self.engine.chat,"prepare") as prepare:
            result=self.mobile._process(rec,self.command(text="Oi"));self.assertTrue(result["accepted"])
            prepare.assert_not_called()
            snap=self.mobile._snapshot(rec)
            self.assertEqual(snap["jobs"][0]["status"],"completed")
            self.assertIn("Tudo bem",snap["jobs"][0]["result"])
            self.assertEqual(len(self.engine.chat.detail(rec["portal_chat_id"])["messages"]),2)
    def test_noninstant_uses_only_local_route_and_real_receipt(self):
        rec=self.authorize()
        with patch.object(self.engine.chat,"prepare",return_value={"local_only":True,"consent_key":"receipt","providers":[{"id":"local","url":"http://127.0.0.1:11434/v1","model":"qwen3.5:2b","adapter":"openai"}]}) as prepare,patch.object(self.engine.chat,"send",return_value="localjob") as send,patch.object(self.engine.chat,"status",return_value={"status":"success","message":{"text":"Oi, tudo bem!"}}):
            result=self.mobile._process(rec,self.command(text="Conte uma curiosidade."))
            self.assertTrue(result["accepted"]);cid=rec["portal_chat_id"]
            prepare.assert_called_once_with(cid,"Conte uma curiosidade.","local")
            self.assertTrue(send.call_args.args[0]["local_only"])
            self.assertNotIn("approve_egress",send.call_args.args[0])
            snapshot=self.mobile._snapshot(rec)
            self.assertEqual(snapshot["jobs"][0]["result"],"Oi, tudo bem!")
            self.assertEqual(snapshot["jobs"][0]["status"],"completed")
    def test_running_reply_exposes_preview_without_claiming_completion(self):
        rec=self.authorize()
        with patch.object(self.engine.chat,"prepare",return_value={"local_only":True,"consent_key":"receipt","providers":[{"id":"local","url":"http://127.0.0.1:11434/v1","model":"qwen3.5:2b","adapter":"openai"}]}),patch.object(self.engine.chat,"send",return_value="localjob"),patch.object(self.engine.chat,"status",return_value={"status":"running","partial":"Primeira frase."}):
            self.assertTrue(self.mobile._process(rec,self.command(text="Conte uma curiosidade."))["accepted"])
            snap=self.mobile._snapshot(rec)
            self.assertEqual(snap["jobs"][0]["status"],"running")
            self.assertEqual(snap["jobs"][0]["result"],"Primeira frase.")
            self.assertEqual(rec["remote_chats"]["a"*32]["result"],"")
            self.assertEqual(self.mobile._poll_interval(),1.0)
    def test_guard_no_online_fallback(self):
        rec=self.authorize()
        with patch.object(self.engine.chat,"prepare",return_value={"local_only":False}),patch.object(self.engine.chat,"send") as send:
            res=self.mobile._process(rec,self.command(text="Conte uma curiosidade."));self.assertTrue(res["accepted"])
            send.assert_not_called()
            self.assertEqual(self.mobile._snapshot(rec)["jobs"][0]["status"],"failed")
    def test_legacy_and_unverified_cannot_authorize(self):
        self.mobile.connected=False
        with self.assertRaises(RemoteError):self.authorize()
        self.mobile.connected=True;self.rec["mode"]="legacy";self.mobile._write(self.rec)
        with self.assertRaises(RemoteError):self.authorize()

if __name__=="__main__":unittest.main()
