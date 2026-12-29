import unittest
from patyhub.local_search import parse_search_task


class LocalSearchTests(unittest.TestCase):
    def test_user_request(self):
        self.assertEqual(parse_search_task("abra meu navegador e pesquise no google por arcoll digital e entre no site"),
                         {"term": "arcoll digital", "enter": True})

    def test_compound_or_other_requests_use_normal_route(self):
        self.assertIsNone(parse_search_task("abra o navegador"))
        self.assertIsNone(parse_search_task("pesquise no google por x e baixe o arquivo"))
