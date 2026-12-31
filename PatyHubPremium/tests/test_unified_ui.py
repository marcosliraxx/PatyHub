"""The native workbench uses the same authorized local HTTP shell as the Central."""
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from patyhub.engine import Engine
from patyhub.server import HubServer
from patyhub.store import Store

WEB = Path(__file__).resolve().parents[1] / "web"

class UnifiedUITest(unittest.TestCase):
    def test_assets_and_native_sections(self):
        index = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertEqual(index, (WEB / "memory.html").read_text(encoding="utf-8"))
        self.assertNotIn("Painel 3.0", index)
        self.assertNotIn("<iframe", index.lower())
        self.assertLess(index.index('/hub.js'), index.index('/app.js'))
        self.assertIn('id="content"', index)
        from patyhub import __version__
        self.assertIn("v__PATY_VERSION__", index)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        workbench = (WEB / "hub.js").read_text(encoding="utf-8")
        for route in ("facts","goals","watches","research","spaces","files","inbox","drafts","audit"):
            self.assertIn('"'+route+'"', app)
            self.assertIn(route+':{title:', workbench)
        self.assertIn('workspace.mount(drawerTarget()',app)
        self.assertIn("PatyHubWorkspace.initial",app)
        self.assertIn('root.parentNode===target)return',workbench)
        self.assertIn('history.replaceState(null,"","/")',workbench)
        self.assertIn('rememberDraft()', workbench)
        self.assertNotIn("location.href=", workbench)
        self.assertNotIn("window.open(", workbench)

    def test_local_http_routes_and_fact_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = Engine(Store(Path(tmp) / "db"))
            server = HubServer(engine, WEB,account_verifier=lambda:True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                def req(path, body=None, token=False):
                    headers = {"X-Paty-Token": server.token} if token else {}
                    data = None
                    if body is not None:
                        headers["Content-Type"] = "application/json"
                        data = json.dumps(body).encode()
                    with urlopen(Request(base+path, data=data, headers=headers), timeout=6) as response:
                        self.assertEqual(response.status, 200)
                        return response.read().decode()
                home = req("/")
                self.assertEqual(home, req("/memory.html?text=compartilhado"))
                self.assertIn(server.token, home)
                self.assertNotIn("__PATY_TOKEN__", home)
                from patyhub import __version__
                self.assertNotIn("__PATY_VERSION__",home)
                self.assertIn('name="paty-version" content="'+__version__+'"',home)
                self.assertIn('id="installedVersion">v'+__version__+'</span>',home)
                self.assertIn("PatyHubWorkspace", req("/hub.js"))
                cid=json.loads(req("/api/chat/create",{"title":"Histórico QA"},token=True))["id"]
                engine.store.modify("chat",cid,lambda d:d["messages"].append({"text":"Conexão específica"}))
                self.assertEqual(json.loads(req("/api/chat/search",{"query":"conexao especifica"},token=True))["ids"],[cid])
                self.assertEqual(json.loads(req("/api/chat/search",{"query":"historico"},token=True))["ids"],[cid])
                self.assertEqual(json.loads(req("/api/chat/search",{"query":"inexistente"},token=True))["ids"],[])
                with self.assertRaises(HTTPError):req("/api/chat/search",{"query":"x"},token=False)
                with self.assertRaises(HTTPError):
                    req("/api/v3")
                state = json.loads(req("/api/v3",token=True))
                self.assertEqual(state["facts"],[])
                req("/api/v3",{"op":"fact","text":"Preferência local","pinned":True,"enabled":False},token=True)
                facts = json.loads(req("/api/v3",token=True))["facts"]
                self.assertEqual(facts[0]["text"],"Preferência local")
                self.assertFalse(facts[0]["enabled"])
                self.assertEqual(json.loads(req("/api/v3",{"op":"search","text":"Preferência"},token=True))["matches"],[facts[0]["id"]])
            finally:
                engine.shutdown()
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)

if __name__ == "__main__":
    unittest.main()
