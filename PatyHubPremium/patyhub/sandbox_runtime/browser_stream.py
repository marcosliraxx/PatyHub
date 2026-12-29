import threading
from functools import wraps

class PrivacyGate:
    def __init__(self):
        self.cv = threading.Condition()
        self.blind = False
        self.generation = 0

    def set(self, value):
        with self.cv:
            if value != self.blind:
                self.generation += 1
            self.blind = value
            self.cv.notify_all()

    def run(self, cancel, fn, *args):
        with self.cv:
            while self.blind:
                if cancel.is_set():
                    raise InterruptedError()
                self.cv.wait(.25)
            if cancel.is_set():
                raise InterruptedError()
            return fn(*args)

gate = PrivacyGate()

def private(fn):
    @wraps(fn)
    def guarded(self,*args,**kwargs):
        with gate.cv:
            if gate.blind:
                from ..operator_tools import OperatorError
                raise OperatorError("Controle manual ativo.")
            return fn(self,*args,**kwargs)
    return guarded
