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

    def test_exact_olx_user_request_and_aliases(self):
        from patyhub.intent import command_route
        for text in ("encontre na olx algum veiculo ate 30 mil","Ache um carro até 30 mil na OLX",
                     "Localize na OLX carros até R$ 30.000"):
            self.assertEqual(command_route(text)["route"],"computer")
            self.assertEqual(parse_search_task(text)["vehicle_price"],30000)
        self.assertEqual(command_route("Não encontre veículo na OLX")["route"],"chat")
        self.assertEqual(parse_search_task("busque na internet modelos de contrato")["term"],"modelos de contrato")
        self.assertIsNone(parse_search_task("encontre na OLX algum veículo e envie mensagem ao vendedor"))

    def test_olx_fixture_only_emits_observed_single_price_cards_within_budget(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from patyhub.operator_tools import _Browser
        b=_Browser(SimpleNamespace(scope={"origins":["https://www.olx.com.br"],"allow_search":True},cancel=threading.Event(),_gate=lambda:None))
        b._allowed=lambda url:url
        b.page=MagicMock()
        b.page.url="https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios?pe=30000"
        b.page.locator.return_value.count.return_value=0
        b.page.locator.return_value.evaluate_all.return_value=[
            {"href":"https://pa.olx.com.br/autos/carro-a-111111111","title":"Carro A","text":"Carro A\nR$ 29.500"},
            {"href":"https://pa.olx.com.br/autos/carro-b-222222222","title":"Carro B","text":"Carro B\nR$ 32.000"},
            {"href":"https://pa.olx.com.br/autos/carro-c-333333333","title":"Carro C","text":"Entrada R$ 18.000"},
            {"href":"https://pa.olx.com.br/autos/carro-d-444444444","title":"Carro D","text":"R$ 28.000 R$ 30.500"},
            {"href":"https://evil.example/olx.com.br/carro-e-555555555","title":"Carro E","text":"R$ 27.500"}]
        result=b.search_public_olx(30000,lambda:None,lambda e:None)
        self.assertEqual(result["entries"],[{"url":"https://pa.olx.com.br/autos/carro-a-111111111","title":"Carro A","price_text":"R$ 29.500"}])
        b.page.bring_to_front.assert_called_once()

    def test_fallback_to_visible_site_index_does_not_fabricate_listing(self):
        import threading
        from unittest.mock import MagicMock
        from patyhub.local_search import run_search_task
        from patyhub.operator_tools import OperatorError
        factory=MagicMock()
        google=MagicMock()
        google.__enter__.return_value.search_public_google.return_value="https://www.google.com/search?q=site%3Aolx.com.br"
        google.__enter__.return_value.observed_site_links.return_value=[]
        factory.side_effect=[OperatorError("OLX unavailable"),google]
        result=run_search_task(parse_search_task("encontre na olx algum veiculo ate 30 mil"),threading.Event(),lambda e:None,lambda:None,factory,0)
        self.assertIn("Não consegui confirmar anúncios individuais",result)
        google.__enter__.return_value.search_public_google.assert_called_once()
        self.assertEqual(google.__enter__.return_value.search_public_google.call_args.args[0],"site:olx.com.br algum veiculo ate 30 mil")

    def test_normalized_google_query_and_sanitized_diagnostic(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from patyhub.operator_tools import _Browser,OperatorError
        b=_Browser(SimpleNamespace(scope={"origins":["https://www.google.com"],"allow_search":True},cancel=threading.Event(),_gate=lambda:None))
        b._allowed=lambda u:u
        b.page=MagicMock()
        def loc(selector):
            item=MagicMock()
            item.count.return_value=0 if "recaptcha" in selector else 1
            item.first.is_visible.return_value=True
            item.nth.return_value.is_visible.return_value=True
            return item
        b.page.locator.side_effect=loc
        b.page.url="https://www.google.com/search/?q=site%3Aolx.com.br+carro+ate+30+mil&token=secret"
        events=[]
        b._verify_search_results("Google","SITE:olx.com.br  carro até 30 mil",events.append)
        self.assertTrue(any("www.google.com/search" in e for e in events))
        self.assertNotIn("secret","".join(events))
        self.assertNotIn("30 mil","".join(events))
        b.page.url="https://www.google.com/search?q=other"
        with self.assertRaises(OperatorError):b._verify_search_results("Google","site:olx.com.br carro",events.append)

    def test_exact_google_result_failure_recovers_bing_partial(self):
        import threading
        from unittest.mock import MagicMock
        from patyhub.local_search import run_search_task
        from patyhub.operator_tools import OperatorError
        olx,google,bing=MagicMock(),MagicMock(),MagicMock()
        olx.__enter__.side_effect=OperatorError("OLX não respondeu")
        google.__enter__.return_value.search_public_google.side_effect=OperatorError("A página de resultados não foi confirmada.")
        session=bing.__enter__.return_value
        session.search_public_bing.return_value="https://www.bing.com/search?q=site%3Aolx.com.br"
        session.observed_site_links.return_value=[{"title":"Carro visível","url":"https://pa.olx.com.br/autos/carro-123456"}]
        factory=MagicMock(side_effect=[olx,google,bing])
        events=[]
        result=run_search_task(parse_search_task("encontre na olx algum veiculo ate 30 mil"),threading.Event(),events.append,lambda:None,factory,0)
        self.assertTrue(result.startswith("Pesquisa parcial:"))
        self.assertIn("Carro visível",result)
        self.assertIn("não verifiquei os preços",result)
        self.assertEqual(factory.call_count,3)
        self.assertTrue(any("A página de resultados não foi confirmada" in e for e in events))
        self.assertTrue(any("Bing: consulta confirmada" in e for e in events))
        session.search_public_bing.assert_called_once_with("site:olx.com.br algum veiculo ate 30 mil",unittest.mock.ANY,unittest.mock.ANY)

    def test_all_fail_honest_manual_link_and_cancel_stops_fallback(self):
        import threading
        from unittest.mock import MagicMock
        from patyhub.local_search import run_search_task
        from patyhub.operator_tools import OperatorError
        factory=MagicMock(side_effect=OperatorError("sem resposta"))
        result=run_search_task(parse_search_task("encontre na olx algum veiculo ate 30 mil"),threading.Event(),lambda e:None,lambda:None,factory,0)
        self.assertTrue(result.startswith("Pesquisa parcial:"))
        self.assertIn("Nenhum anúncio ou preço foi verificado",result)
        self.assertIn("https://www.google.com/search",result)
        self.assertEqual(factory.call_count,3)
        cancelled=threading.Event()
        def stop(*args,**kwargs):
            cancelled.set()
            raise OperatorError("cancelado")
        factory=MagicMock(side_effect=stop)
        with self.assertRaisesRegex(OperatorError,"Pesquisa cancelada"):
            run_search_task(parse_search_task("encontre na olx algum veiculo ate 30 mil"),cancelled,lambda e:None,lambda:None,factory,0)
        self.assertEqual(factory.call_count,1)

    def test_public_markup_keeps_only_real_card_price(self):
        from types import SimpleNamespace
        from patyhub.operator_tools import _OLXPublicCards,_Browser
        p=_OLXPublicCards()
        p.feed('''<section class="olx-adcard"><a data-testid="adcard-link" href="https://pa.olx.com.br/autos/carro-123456789" title="Carro público"><h2>Carro público</h2></a><div>R$ 29.500</div><script>R$ 3.000</script><span hidden>R$ 9.000</span></section><section class="olx-adcard"><a data-testid="adcard-link" href="https://pa.olx.com.br/autos/carro-223456789" title="Fora do orçamento">Carro</a><div>R$ 32.000</div></section>''')
        b=_Browser(SimpleNamespace(scope={"origins":["https://www.olx.com.br"]}))
        self.assertEqual(len(p.rows),2)
        self.assertEqual(len(b._verified_olx_rows(p.rows,30000)),1)
        self.assertFalse(p.challenge)
        p.feed('<iframe src="https://example.com/recaptcha"></iframe>')
        self.assertTrue(p.challenge)

    def test_public_search_uses_same_successful_document_if_dom_empty(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from patyhub.operator_tools import _Browser
        b=_Browser(SimpleNamespace(scope={"origins":["https://www.olx.com.br"]},cancel=threading.Event(),_gate=lambda:None))
        b._allowed=lambda x:x
        b.page=MagicMock();b.page.url="https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios?pe=30000"
        b.page.locator.return_value.count.return_value=0
        b.page.locator.return_value.evaluate_all.return_value=[]
        b._public_document='''<section class="olx-adcard"><a data-testid="adcard-link" href="https://pa.olx.com.br/autos/carro-123456789" title="Carro público"><h2>Carro público</h2></a><div>R$ 29.500</div></section>'''
        events=[]
        self.assertEqual(b.search_public_olx(30000,lambda:None,events.append)["entries"][0]["price_text"],"R$ 29.500")
        self.assertIn("sem nova requisição",str(events));b.page.goto.assert_not_called()
        b.page.locator.return_value.count.return_value=1
        from patyhub.operator_tools import OperatorError
        with self.assertRaisesRegex(OperatorError,"verificação manual"):b.search_public_olx(30000,lambda:None,events.append)

    def test_blocked_resource_does_not_consume_allowed_request_budget(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from patyhub.operator_tools import _Browser,OperatorError
        b=_Browser(SimpleNamespace(scope={"origins":["https://www.olx.com.br"]},_gate=lambda:None))
        def allowed(url):
            if not url.startswith("https://www.olx.com.br/"):raise OperatorError("fora da origem")
        b._allowed=allowed
        route=MagicMock();route.request.method="GET";route.request.url="https://example.com/script.js";route.request.resource_type="script"
        for _ in range(200):b._route(route)
        self.assertEqual(b.requests,0);route.fetch.assert_not_called()
        route.request.url="https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios";route.request.resource_type="document"
        route.fetch.return_value.status=200;route.fetch.return_value.headers={}
        b._route(route);route.fetch.assert_called_once_with(max_redirects=0,timeout=12000);self.assertEqual(b.requests,1)

    def test_windows_search_opens_default_once_and_checks_public_source_in_background(self):
        import threading
        from unittest.mock import MagicMock
        from patyhub.local_search import run_search_task
        from patyhub.operator_tools import OperatorError
        olx,google,bing=MagicMock(),MagicMock(),MagicMock()
        olx.__enter__.side_effect=OperatorError("OLX indisponível")
        google.__enter__.return_value.search_public_google.side_effect=OperatorError("verificação manual")
        bing.__enter__.return_value.search_public_bing.return_value="https://www.bing.com/search?q=site%3Aolx.com.br"
        bing.__enter__.return_value.observed_site_links.return_value=[]
        factory=MagicMock(side_effect=[olx,google,bing]);opener=MagicMock(return_value=True)
        events=[]
        result=run_search_task(parse_search_task("encontre na olx algum veiculo ate 30 mil"),threading.Event(),events.append,lambda:None,factory,0,system_browser=True,opener=opener)
        opener.assert_called_once_with("https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios?pe=30000")
        self.assertEqual(factory.call_count,3)
        self.assertTrue(all(c.kwargs["background_public"] for c in factory.call_args_list))
        self.assertTrue(result.startswith("Pesquisa parcial:"))
        self.assertIn("em segundo plano",str(events));self.assertNotIn("Abrindo navegador dedicado visível",str(events))

    def test_system_browser_failure_does_not_launch_separate_window(self):
        import threading
        from unittest.mock import MagicMock
        from patyhub.local_search import run_search_task
        from patyhub.operator_tools import OperatorError
        factory=MagicMock();opener=MagicMock(return_value=False)
        with self.assertRaisesRegex(OperatorError,"navegador padrão"):
            run_search_task({"term":"teste","enter":False},threading.Event(),lambda e:None,lambda:None,factory,0,system_browser=True,opener=opener)
        factory.assert_not_called()

    def test_background_google_does_not_type_or_focus_personal_browser(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from patyhub.operator_tools import _Browser
        b=_Browser(SimpleNamespace(scope={"origins":["https://www.google.com"]},background_public=True,cancel=threading.Event(),_gate=lambda:None))
        b.page=MagicMock();b._verify_search_results=MagicMock();b.page.url="https://www.google.com/search?q=teste"
        self.assertEqual(b.search_public_google("teste",lambda:None,lambda e:None),"https://www.google.com/search?q=teste")
        b._verify_search_results.assert_called_once();b.page.bring_to_front.assert_not_called();b.page.locator.assert_not_called()
