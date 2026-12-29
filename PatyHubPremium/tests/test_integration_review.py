"""Independent integration-review regressions; synthetic credentials and localhost only."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from patyhub.engine import Engine
from patyhub import engine as engine_module
from patyhub.store import Store, StoreError


class Gateway(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, tag):
        super().__init__(("127.0.0.1", 0), GatewayHandler)
        self.tag = tag
        self.calls = []

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/v1"


class GatewayHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        obj = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system, user = (m["content"] for m in obj["messages"])
        self.server.calls.append((obj["model"], self.headers.get("Authorization")))
        if "diretor/coordenador" in system:
            roster = json.loads(user.rsplit("EQUIPE:\n", 1)[-1])
            out = json.dumps({"mensagem": "plano", "tarefas": [
                {"id": agent["id"], "objetivo": "teste"} for agent in roster
            ]})
        elif "especialista" in system:
            out = "Relatório sintético do gateway " + self.server.tag
        else:
            out = json.dumps({"mensagem": "síntese", "acoes": []})
        body = json.dumps({"choices": [{"message": {"content": out}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class IntegrationReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="paty-qa-routing-")
        base = Path(self.temp.name)
        self.workspace = base / "workspace"
        self.workspace.mkdir()
        self.store = Store(base / "data")
        self.engine = Engine(self.store)
        self.a, self.b = Gateway("A"), Gateway("B")
        for gateway in (self.a, self.b):
            threading.Thread(target=gateway.serve_forever, daemon=True).start()
        self.pa = {"name": "Gateway A", "url": self.a.url, "model": "A",
                   "adapter": "openai", "secret": "fake-key-A"}
        self.pb = {"name": "Gateway B", "url": self.b.url, "model": "B",
                   "adapter": "openai", "secret": "fake-key-B"}
        self.ai = self.engine.provider_save(self.pa)
        self.bi = self.engine.provider_save(self.pb)

    def tearDown(self):
        self.engine.shutdown()
        for gateway in (self.a, self.b):
            gateway.shutdown()
            gateway.server_close()
        self.temp.cleanup()

    def test_actual_local_multi_provider_routing_and_key_isolation(self):
        for i, agent in enumerate(self.store.all("agent")):
            self.engine.agent_save({
                "id": agent["id"], "name": agent["name"], "role": agent["role"],
                "provider_id": self.bi if i == 0 else self.ai, "enabled": i < 2,
            })
        mission = self.engine.mission_create({
            "workspace": str(self.workspace), "title": "Routing", "provider_id": self.ai,
        })
        self.engine.start(mission, "Teste de integração", True)
        deadline = time.monotonic() + 8
        while mission in self.engine.active and time.monotonic() < deadline:
            time.sleep(.03)
        final = self.store.get("mission", mission)
        self.assertEqual(final["status"], "concluida")
        self.assertEqual(self.a.calls, [("A", "Bearer fake-key-A")] * 3)
        self.assertEqual(self.b.calls, [("B", "Bearer fake-key-B")])

    def test_dpapi_failure_does_not_rebind_existing_secret_to_new_endpoint(self):
        # No real credentials or Windows DPAPI failure induced: simulate protection raising.
        with patch.object(engine_module.os, "name", "nt"), patch.object(
                engine_module, "protect", side_effect=StoreError("Synthetic protection failure")):
            with self.assertRaises(StoreError):
                self.engine.provider_save({
                    **self.pa, "id": self.ai, "url": "https://example.invalid/v1",
                    "secret": "fake-new-key",
                })
        record = self.store.get("provider", self.ai)
        self.assertEqual(record["url"], self.a.url)
        self.assertEqual(self.store.secret(record), "fake-key-A")
        self.assertEqual(self.a.calls, [])
        self.assertEqual(self.b.calls, [])


if __name__ == "__main__":
    unittest.main()
