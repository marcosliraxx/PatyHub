# PatyHubPremium/tests/test_hosted_chat_sync.py
"""ChatMirror: paging, acknowledgement, concurrency, deletion and privacy."""
import json
import unittest
import uuid

from patyhub.hosted_chat_sync import ChatMirror, DELETED_LIMIT


def message(role, text, **extra):
    return {"id": uuid.uuid4().hex, "role": role, "text": text,
            "time": "2026-12-30T12:00:00+00:00", **extra}


def chat(*messages, updated="2026-12-30T12:00:00+00:00"):
    return {"id": uuid.uuid4().hex, "title": "Teste", "status": "idle",
            "updated_at": updated, "messages": list(messages)}


class Store:
    def __init__(self, *chats):
        self.chats = list(chats)

    def all(self, kind):
        return json.loads(json.dumps(self.chats)) if kind == "chat" else []


class ChatMirrorTests(unittest.TestCase):
    G = "a" * 32

    def test_unacknowledged_page_is_sent_again(self):
        mirror, store = ChatMirror(), Store(chat(message("user", "olá 👋")))
        first = mirror.build(store, self.G)
        self.assertEqual(first["page"], mirror.build(store, self.G)["page"])
        mirror.ack(self.G)
        self.assertNotIn("page", mirror.build(store, self.G))

    def test_message_written_while_waiting_ack_is_not_lost(self):
        mirror, doc = ChatMirror(), chat(message("user", "um"))
        store = Store(doc)
        mirror.build(store, self.G)
        doc["messages"].append(message("assistant", "dois"))
        mirror.ack(self.G)
        page = mirror.build(store, self.G)["page"]
        self.assertEqual((page["offset"], [m["text"] for m in page["messages"]]), (1, ["dois"]))

    def test_new_generation_resends_everything(self):
        mirror, store = ChatMirror(), Store(chat(message("user", "um")))
        mirror.build(store, self.G)
        mirror.ack(self.G)
        self.assertEqual(mirror.build(store, "b" * 32)["page"]["offset"], 0)

    def test_mass_deletion_is_sent_in_batches(self):
        mirror = ChatMirror()
        store = Store(*[chat() for _ in range(DELETED_LIMIT + 50)])
        mirror.build(store, self.G)
        mirror.ack(self.G)
        ids = {c["id"] for c in store.chats}
        store.chats = []
        first = mirror.build(store, self.G)["deleted"]
        mirror.ack(self.G)
        second = mirror.build(store, self.G)["deleted"]
        self.assertEqual((len(first), len(second)), (DELETED_LIMIT, 50))
        self.assertEqual(set(first) | set(second), ids)

    def test_only_text_fields_leave_the_computer(self):
        store = Store(chat(message("user", "um", plan="x", attachments=["a"], api_key="segredo"),
                           message("system", "interno")))
        page = ChatMirror().build(store, self.G)["page"]
        self.assertEqual(len(page["messages"]), 1)
        self.assertEqual(set(page["messages"][0]), {"id", "role", "text", "time", "provider", "model"})


class LongLocalMessageTests(unittest.TestCase):
    def test_long_message_fits_the_long_window_without_truncation(self):
        from patyhub.chat import _local_messages
        from patyhub.ollama_setup import LOCAL_MAX_CONTEXT_BYTES
        history = [{"role": "user", "text": "antes " * 100}, {"role": "assistant", "text": "certo " * 100}]
        messages = _local_messages({"instructions": "á" * 2000, "memorias_autorizadas": ["é" * 900]}, history, "a" * 6000)
        total = sum(len(m["content"].encode("utf-8")) for m in messages)
        self.assertEqual(messages[-1]["content"], "a" * 6000)
        self.assertLessEqual(total, LOCAL_MAX_CONTEXT_BYTES)



if __name__ == "__main__":
    unittest.main()
