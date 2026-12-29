import threading
import unittest
from patyhub.local_calculator import parse_calculator_task, run_calculator_task
from patyhub.operator_tools import OperatorError

class CalculatorFixture:
    """Mock actual session observation contract, deliberately not arithmetic."""
    def __init__(self, result="20", existing=False):
        self.scope = {"allow_apps": True}
        self.existing = existing
        self.open = False
        self.generation = 0
        self.actions = []
        self.labels = []
        self.expected_ids = {}
        self.result = result

    def observe(self):
        self.generation += 1
        active = None
        if self.open:
            labels = ["Limpar cálculo", *"0123456789", "+", "−", "×", "÷", "="]
            self.expected_ids = {f"c{self.generation}-{i}": label for i,label in enumerate(labels)}
            active = {"mode": "window", "title": "Calculadora",
                      "text": "Resultado observado: " + (self.result if self.labels and self.labels[-1]=="=" else "0"),
                      "controls": [{"id":key,"kind":"button","label":label} for key,label in self.expected_ids.items()]}
        return {"mode":"computer","active":active,"apps":[{"id":f"a{self.generation}","kind":"calculator"}],
                "windows":[{"id":f"w{self.generation}","kind":"calculator"}] if self.existing else []}

    def act(self,action):
        self.actions.append(action)
        kind=action["action"]
        if kind in ("focus_window","open_app"):
            self.open=True
        elif kind=="click":
            assert action["control_id"] in self.expected_ids, "stale control id"
            self.labels.append(self.expected_ids[action["control_id"]])
        else:
            raise AssertionError(action)
        return {"ok":True,"observation":self.observe()}

class LocalCalculatorTests(unittest.TestCase):
    def test_parse_exact_only(self):
        for command in ["Abra a Calculadora, calcule 12 + 8 e diga o resultado",
                        "Abra a Calculadora do Windows e calcule 12+8 e me diga o resultado.",
                        "Calcule 12 + 8 na calculadora", "abre a calculadora, calcula 12 × 8"]:
            self.assertIsNotNone(parse_calculator_task(command),command)
        for command in ["Calcule 12+8", "Abra a calculadora, calcule 12+8 e envie por email",
                        "Abra a calculadora, calcule 12+8+1", "Abra a calculadora e rode python",
                        "Abra a calculadora, calcule 123456789+1", "Abra a calculadora e calcule -12+8"]:
            self.assertIsNone(parse_calculator_task(command),command)

    def run_task(self, fixture, command="Abra a Calculadora, calcule 12 + 8 e diga o resultado", cancel=None):
        return run_calculator_task(fixture,parse_calculator_task(command),cancel or threading.Event(),lambda _:None,lambda:None)

    def test_clicks_real_observed_controls_fresh_ids(self):
        f=CalculatorFixture()
        self.assertTrue(self.run_task(f).endswith(": 20"))
        self.assertEqual(f.actions[0]["action"],"open_app")
        self.assertEqual(f.labels,["Limpar cálculo","1","2","+","8","="])
        ids=[a["control_id"] for a in f.actions if a["action"]=="click"]
        self.assertEqual(len(ids),len(set(ids)))

    def test_existing_window(self):
        f=CalculatorFixture(existing=True)
        self.assertTrue(self.run_task(f).endswith(": 20"))
        self.assertEqual(f.actions[0]["action"],"focus_window")

    def test_wrong_absent_multiple_result_no_fake(self):
        for observed in ["19","", "20, 19","2.0", "2,0"]:
            f=CalculatorFixture(result=observed)
            with self.assertRaises(OperatorError):self.run_task(f)

    def test_permission_zero_division_cancellation(self):
        f=CalculatorFixture();f.scope["allow_apps"]=False
        with self.assertRaises(OperatorError):self.run_task(f)
        self.assertFalse(f.actions)
        f=CalculatorFixture()
        with self.assertRaises(OperatorError):self.run_task(f,"Abra a calculadora, calcule 12/0")
        self.assertFalse(f.actions)
        stop=threading.Event();stop.set()
        with self.assertRaises(OperatorError):self.run_task(f,cancel=stop)
        self.assertFalse(f.actions)

    def test_cancel_after_action(self):
        f=CalculatorFixture();stop=threading.Event();orig=f.act
        def act(action):
            result=orig(action);stop.set();return result
        f.act=act
        with self.assertRaises(OperatorError):self.run_task(f,cancel=stop)
        self.assertEqual(len(f.actions),1)

    def test_locale(self):
        for observed in ("1.234","1,234"):
            f=CalculatorFixture(result=observed)
            self.assertTrue(self.run_task(f,"Abra a calculadora, calcule 1230 + 4").endswith(observed))

if __name__=="__main__":unittest.main()
