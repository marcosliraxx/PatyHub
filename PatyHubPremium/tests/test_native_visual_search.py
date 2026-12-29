import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from patyhub.local_search import parse_search_task,run_search_task
from patyhub.native_visual_search import run_native_visual_search
from patyhub.operator_tools import OperatorError

class NativeVisualTests(unittest.TestCase):
    def test_opens_home_then_native_types_and_public_verification(self):
        opener=MagicMock(return_value=True);driver=MagicMock(return_value=True);factory=MagicMock()
        factory.return_value.__enter__.return_value.search_public_olx.return_value={"entries":[{"title":"Carro fixture","price_text":"R$ 20.000","url":"https://pa.olx.com.br/carro-123456"}]}
        result=run_search_task(parse_search_task("encontre na olx algum veiculo ate 30 mil"),threading.Event(),lambda e:None,lambda:None,factory,0,system_browser=True,visual_browser=True,opener=opener,visual_driver=driver)
        self.assertEqual(opener.call_count,1)
        self.assertEqual(opener.call_args.args[0],"https://www.google.com/?patyhub_view="+driver.call_args.kwargs["marker"])
        self.assertEqual(driver.call_args.args[0],"site:olx.com.br algum veiculo ate 30 mil")
        self.assertTrue(factory.call_args.kwargs["background_public"])
        self.assertIn("consulta digitada e navegação confirmada",result)
        self.assertIn("R$ 20.000",result)
        self.assertFalse(result.startswith("Pesquisa parcial:"))
    def test_visual_unconfirmed_preserves_results_and_never_reports_visual_success(self):
        opener=MagicMock(return_value=True);driver=MagicMock(return_value=False);factory=MagicMock()
        factory.return_value.__enter__.return_value.search_public_google.return_value="https://www.google.com/search?q=teste"
        result=run_search_task({"term":"teste","enter":False},threading.Event(),lambda e:None,lambda:None,factory,0,system_browser=True,visual_browser=True,opener=opener,visual_driver=driver)
        self.assertTrue(result.startswith("Pesquisa parcial:"));self.assertIn("Operação visual não confirmada",result)
        self.assertEqual(opener.call_count,1)
        self.assertEqual(opener.call_args.args[0],"https://www.google.com/?patyhub_view="+driver.call_args.kwargs["marker"])
    def test_static_worker_passes_text_only_on_stdin_and_accepts_exact_status(self):
        p=MagicMock();p.communicate.return_value=(b"PATY_VISUAL_OK\n",None);p.returncode=0;p.poll.return_value=0
        factory=MagicMock(return_value=p)
        with patch("patyhub.native_visual_search.os",SimpleNamespace(name="nt",environ={"SystemRoot":r"C:\Windows"},path=__import__('ntpath'))):
            self.assertTrue(run_native_visual_search("controle financeiro",threading.Event(),lambda:None,lambda e:None,marker="0123456789abcdef",process_factory=factory))
        args=factory.call_args.args[0]
        self.assertNotIn("controle financeiro",str(args));self.assertIn("-EncodedCommand",args)
        self.assertIn(b"controle financeiro",p.communicate.call_args.kwargs["input"])
        p.kill.assert_not_called()
    def test_cancellation_before_launch_prevents_input(self):
        factory=MagicMock()
        with self.assertRaises(OperatorError):
            run_native_visual_search("teste",threading.Event(),lambda:(_ for _ in ()).throw(OperatorError("cancelado")),lambda e:None,process_factory=factory)
        factory.assert_not_called()

    def test_address_bar_confirmation_is_accepted_and_missing_marker_is_reported(self):
        p=MagicMock();p.communicate.return_value=(b"PATY_VISUAL_OK_ADDRESS\n",None);p.returncode=0;p.poll.return_value=0
        event=MagicMock();factory=MagicMock(return_value=p)
        env=SimpleNamespace(name="nt",environ={"SystemRoot":r"C:\Windows"},path=__import__('ntpath'))
        with patch("patyhub.native_visual_search.os",env):
            self.assertTrue(run_native_visual_search("teste",threading.Event(),lambda:None,event,marker="0123456789abcdef",process_factory=factory))
            self.assertIn("barra de pesquisa",event.call_args.args[0])
            p.communicate.return_value=(b"PATY_VISUAL_STOP NO_ADDRESS\n",None);p.returncode=2
            self.assertFalse(run_native_visual_search("teste",threading.Event(),lambda:None,event,marker="0123456789abcdef",process_factory=factory))
            self.assertIn("endereço marcado",event.call_args.args[0])
