import unittest
from patyhub.local_search import parse_search_task


class LocalSearchTests(unittest.TestCase):
    def test_user_request(self):
        self.assertEqual(parse_search_task("abra meu navegador e pesquise no google por arcoll digital e entre no site"),
                         {"term": "arcoll digital", "enter": True})

    def test_compound_or_other_requests_use_normal_route(self):
        self.assertIsNone(parse_search_task("abra o navegador"))
        self.assertIsNone(parse_search_task("pesquise no google por x e baixe o arquivo"))

    def test_exact_visible_voice_command(self):
        from patyhub.intent import command_route
        command="Abra o navegador na minha tela, acesse o Google e pesquise por controle financeiro empresarial"
        self.assertEqual(parse_search_task(command),{"term":"controle financeiro empresarial","enter":False})
        self.assertTrue(command_route(command)["local"])
        self.assertIsNone(parse_search_task("Pesquisa na internet controle financeiro. Compara cinco fontes confiáveis e cria um relatório"))
        self.assertEqual(command_route("Pesquisa na internet controle financeiro. Compara cinco fontes confiáveis e cria um relatório")["route"],"computer")

    def test_window_backend_actual_search_interaction(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from patyhub.operator_tools import _Browser
        session=SimpleNamespace(scope={"origins":["https://www.google.com"],"allow_search":True},cancel=threading.Event(),_gate=lambda:None)
        b=_Browser(session);b._allowed=lambda url:url
        page=b.page=MagicMock();page.url="https://www.google.com/"
        field=MagicMock();field.is_visible.return_value=field.is_enabled.return_value=field.is_editable.return_value=field.evaluate.return_value=True
        query=[]
        field.press_sequentially.side_effect=lambda c,**kw:query.append(c)
        field.input_value.side_effect=lambda **kw:"".join(query)
        def locator(selector):
            item=MagicMock();item.count.return_value=0 if "recaptcha" in selector else 1
            item.nth.return_value=field;item.first.is_visible.return_value=True
            return item
        page.locator.side_effect=locator
        def nav(url):page.url=url
        b._navigate=nav
        events=[]
        result=b.search_public_google("controle financeiro",lambda:None,events.append)
        self.assertEqual(result,"https://www.google.com/search?q=controle+financeiro")
        field.click.assert_called_once();page.bring_to_front.assert_called_once()
        self.assertEqual("".join(query),"controle financeiro")
        self.assertTrue(any("Digitando" in e for e in events))

    def test_visible_run_uses_no_inference_and_closes_session(self):
        import threading
        from unittest.mock import MagicMock
        from patyhub.local_search import run_search_task
        factory=MagicMock()
        active=factory.return_value.__enter__.return_value
        active.search_public_google.return_value="https://www.google.com/search?q=teste"
        result=run_search_task({"term":"teste","enter":False},threading.Event(),lambda x:None,lambda:None,factory,0)
        self.assertIn("Resultados:",result)
        self.assertEqual(factory.call_args.args[0]["allow_search"],True)
        factory.return_value.__exit__.assert_called_once()
