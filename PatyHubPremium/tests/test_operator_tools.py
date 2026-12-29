import threading
import unittest
from unittest import mock

from patyhub import operator_tools as ot


ORIGIN = "https://example.com"
SCOPE = {"mode": "browser", "start_url": ORIGIN + "/public"}


def info(tag="a", type="", href=ORIGIN + "/guide", label="Guide", meta="", **other):
    return {"tag": tag, "type": type, "href": href, "label": label, "meta": meta,
            "disabled": False, "editable": False, "form": False, "target": "",
            "download": False, **other}


class Element:
    def __init__(self, details):
        self.details = details
        self.clicked = False
        self.filled = None

    def is_visible(self):
        return True

    def evaluate(self, script):
        return self.details.copy()

    def click(self, **kw):
        self.clicked = True

    def fill(self, value, **kw):
        self.filled = value


class Locator:
    def __init__(self, elements=None):
        self.elements = elements or []

    def inner_text(self, **kw):
        return "Public guide\napi key: secret\nUseful text"

    def count(self):
        return len(self.elements)

    def nth(self, i):
        return mock.Mock(element_handle=mock.Mock(return_value=self.elements[i]))


class Page:
    def __init__(self, elements):
        self.url = ORIGIN + "/public?query=private"
        self.elements = elements
        self.keyboard = mock.Mock()
        self.visited = []

    def title(self):
        return "Public guide"

    def locator(self, selector):
        return Locator() if selector == "body" else Locator(self.elements)

    def goto(self, target, **kw):
        self.visited.append(target)
        self.url = target
        return mock.Mock(status=200)


class OperatorTests(unittest.TestCase):
    def make_browser(self, elements, *, search=False):
        session = ot.OperatorSession({**SCOPE, "allow_search": search})
        backend = ot._Browser(session)
        backend.page = Page(elements)
        session._backend = backend
        session._entered = True
        patcher = mock.patch.object(ot, "_validate_dns")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(session.close)
        return session, backend

    def test_scope_exact_origin(self):
        self.assertEqual(ot.validate_scope(SCOPE)["origins"], [ORIGIN])
        for bad in ["http://example.com/", "https://localhost/", "https://127.0.0.1/",
                    "https://user:pass@example.com/", "https://example.com/login",
                    "https://example.com/pay", "https://example.com/?token=123"]:
            with self.subTest(bad=bad), self.assertRaises(ot.OperatorError):
                ot.validate_scope({"mode": "browser", "start_url": bad})
        with self.assertRaises(ot.OperatorError):
            ot.validate_scope({**SCOPE, "origins": [ORIGIN, "https://evil.example.com"]})
        self.assertFalse(ot.validate_scope(SCOPE)["allow_search"])
        self.assertTrue(ot.validate_scope({**SCOPE, "allow_search": True})["allow_search"])
        self.assertEqual(ot.validate_scope({"mode": "notepad"}), {"mode": "notepad"})

    def test_observe_safe_controls_only_and_redacted_url(self):
        elements = [Element(info()), Element(info(href="https://evil.example.com/a")),
                    Element(info(href=ORIGIN + "/delete", label="Delete")),
                    Element(info(tag="button", type="submit", label="Next", form=True)),
                    Element(info(tag="input", type="password", label="Password")),
                    Element(info(tag="input", type="search", label="Search"))]
        session, backend = self.make_browser(elements)
        observed = session.observe()
        self.assertEqual(observed["url"], ORIGIN + "/public")
        self.assertNotIn("secret", observed["text"])
        self.assertEqual([(c["kind"], c["label"]) for c in observed["controls"]], [("link", "Guide")])

    def test_real_typed_interface_calls_click_and_fill(self):
        link = Element(info())
        search = Element(info(tag="input", type="search", label="Search"))
        session, backend = self.make_browser([link, search], search=True)
        controls = session.observe()["controls"]
        result = session.act({"action": "click", "control_id": controls[0]["id"]})
        self.assertTrue(link.clicked)
        self.assertTrue(result["ok"])
        new_search = result["observation"]["controls"][1]["id"]
        with self.assertRaises(ot.OperatorError):
            session.act({"action": "type", "control_id": controls[1]["id"], "text": "old control"})
        result = session.act({"action": "type", "control_id": new_search, "text": "public guide"})
        self.assertEqual(search.filled, "public guide")
        with self.assertRaises(ot.OperatorError):
            session.act({"action": "press", "key": "Enter"})
        session.act({"action": "press", "key": "PageDown"})
        backend.page.keyboard.press.assert_called_once_with("PageDown")

    def test_observed_navigation_only(self):
        session, backend = self.make_browser([Element(info())])
        session.observe()
        for target in [ORIGIN + "/unknown?data=private", "https://evil.example.com/"]:
            with self.assertRaises(ot.OperatorError):
                session.act({"action": "navigate", "url": target})
        self.assertEqual(backend.page.visited, [])
        session.act({"action": "navigate", "url": ORIGIN + "/guide"})
        self.assertEqual(backend.page.visited, [ORIGIN + "/guide"])

    def test_changed_element_refused(self):
        element = Element(info())
        session, _ = self.make_browser([element])
        cid = session.observe()["controls"][0]["id"]
        element.details["href"] = ORIGIN + "/other"
        with self.assertRaises(ot.OperatorError):
            session.act({"action": "click", "control_id": cid})
        self.assertFalse(element.clicked)

    def test_route_only_get_exact_origin_no_external_redirect(self):
        session, backend = self.make_browser([])
        def route(method, url, *, status=200, headers=None):
            request = mock.Mock(method=method, url=url)
            obj = mock.Mock(request=request)
            obj.fetch.return_value = mock.Mock(status=status, headers=headers or {})
            return obj
        good = route("GET", ORIGIN + "/guide")
        backend._route(good)
        good.fetch.assert_called_once_with(max_redirects=0, timeout=5000)
        good.fulfill.assert_called_once()
        for bad in [route("POST", ORIGIN + "/guide"), route("GET", "https://evil.example.com/"),
                    route("GET", ORIGIN + "/guide", status=302, headers={"location": "https://evil.example.com/"}),
                    route("GET", ORIGIN + "/guide", headers={"content-disposition": "attachment; filename=x"})]:
            backend._route(bad)
            bad.abort.assert_called_once()
            bad.fulfill.assert_not_called()

    def test_cancel_and_action_cap(self):
        session, backend = self.make_browser([])
        session.cancel.set()
        with self.assertRaises(ot.OperatorError):
            session.observe()
        with self.assertRaises(ot.OperatorError):
            session.act({"action": "press", "key": "PageDown"})
        session.cancel.clear()
        session.count = ot.MAX_ACTIONS
        with self.assertRaises(ot.OperatorError):
            session.act({"action": "press", "key": "PageDown"})
        backend.page.keyboard.press.assert_not_called()

    def test_native_notepad_unavailable_outside_windows(self):
        with mock.patch.object(ot.os, "name", "posix"):
            with self.assertRaisesRegex(ot.OperatorError, "Windows"):
                with ot.OperatorSession({"mode":"notepad"}):
                    self.fail("native desktop should not be simulated on Linux")


if __name__ == "__main__":
    unittest.main()
