"""Conversation deletion is scoped and rejects active operations; viewport/menu contracts."""
from pathlib import Path
import json
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from patyhub.engine import Engine
from patyhub.server import HubServer
from patyhub.store import Store, StoreError

WEB=Path(__file__).resolve().parents[1]/"web"

class DeleteChatTest(unittest.TestCase):
    def test_delete_authorization_scope_and_active_job_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine=Engine(Store(Path(tmp)/"db"))
            server=HubServer(engine,WEB,account_verifier=lambda:True)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                def req(path,data=None,token=True):
                    body=json.dumps(data).encode() if data is not None else None
                    headers={"X-Paty-Token":server.token} if token else {}
                    if body is not None:headers["Content-Type"]="application/json"
                    with urlopen(Request(server.origin+path,body,headers),timeout=5) as response:
                        return json.loads(response.read())
                selected=req("/api/chat/create",{"title":"Excluir"})["id"]
                other=req("/api/chat/create",{"title":"Manter"})["id"]
                st=engine.store
                mission=st.create("mission",{"title":"Manter missão","status":"rascunho"})
                old=st.create("operator",{"chat_id":selected,"status":"success","objective":"Manter efeitos"})
                other_op=st.create("operator",{"chat_id":other,"status":"success","objective":"Outra operação"})
                with self.assertRaises(HTTPError):
                    req("/api/chat/delete",{"id":selected},token=False)
                running=st.create("operator",{"chat_id":selected,"status":"running"})
                with self.assertRaises(HTTPError):
                    req("/api/chat/delete",{"id":selected})
                st.modify("operator",running["id"],lambda x:x.update(status="cancelled"))
                engine.operator.active[running["id"]]=threading.Event()
                with self.assertRaises(HTTPError):
                    req("/api/chat/delete",{"id":selected})
                engine.operator.active.pop(running["id"])
                st.modify("chat",selected,lambda x:x.update(status="running"))
                with self.assertRaises(HTTPError):
                    req("/api/chat/delete",{"id":selected})
                st.modify("chat",selected,lambda x:x.update(status="idle"))
                self.assertEqual(req("/api/chat/delete",{"id":selected})["deleted"],selected)
                with self.assertRaises(StoreError):st.get("chat",selected)
                with self.assertRaises(StoreError):st.get("operator",old["id"])
                self.assertEqual(st.get("chat",other)["title"],"Manter")
                self.assertEqual(st.get("operator",other_op["id"])["objective"],"Outra operação")
                self.assertEqual(st.get("mission",mission["id"])["title"],"Manter missão")
                self.assertEqual([c["id"] for c in engine.chat.list()],[other])
            finally:
                engine.shutdown();server.shutdown();server.server_close();thread.join(timeout=3)

    def test_single_shell_and_sidebar_contract(self):
        js=(WEB/"app.js").read_text(encoding="utf-8")
        css=(WEB/"style.css").read_text(encoding="utf-8")
        self.assertIn('localStorage.getItem("patyhub-nav-groups")',js)
        self.assertIn('aria-expanded=',js)
        self.assertIn('aria-controls="nav-',js)
        self.assertIn('case "nav-group":toggleNavGroup(id)',js)
        self.assertIn('data-action="chat-delete"',js)
        self.assertIn('confirm("Excluir conversa?"',js)
        self.assertIn('await window.PatyRemoteSettings.localSecurity()',js)
        self.assertIn('html,body{height:100%;overflow:hidden}',css)
        self.assertIn('height:100dvh;min-height:0;overflow:hidden',css)
        self.assertIn('.chat-view #content{display:flex',css)
        self.assertIn('.chat-history,.chat-board{height:100%;min-height:0',css)
        self.assertIn('overflow-y:auto;overflow-x:hidden;overflow-anchor:none',css)
        self.assertNotIn('window.scrollTo(',js)

if __name__=="__main__":unittest.main()
