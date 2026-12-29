"""Narrow deterministic Calculator path, never evaluates arbitrary text.

The result is only returned after actual observed Windows Calculator UIA
controls have been invoked and an observed display has been verified.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, localcontext
from .operator_tools import OperatorError

_EXPRESSION = re.compile(
    r"(?i)\A\s*(?:(?:abra|abre|abrir|use|utilize)\s+(?:a\s+)?calculadora"
    r"(?:\s+do\s+windows)?\s*(?:,\s*|\s+e\s+))?"
    r"(?:calcule|calcula|calcular|faça\s+(?:a\s+)?conta\s+de)\s+"
    r"([0-9]{1,8})\s*([+\-−*×xX/÷])\s*([0-9]{1,8})"
    r"(?:\s+na\s+calculadora(?:\s+do\s+windows)?)?"
    r"(?:\s*(?:,\s*)?e\s+(?:me\s+)?(?:diga|mostre|informe|dê|dá)\s+(?:o\s+)?resultado)?"
    r"\s*[.!?]?\s*\Z"
)
_OPS = {"−": "-", "*": "*", "×": "*", "x": "*", "X": "*", "÷": "/", "/": "/", "-": "-", "+": "+"}
_LABELS = {"-": "−", "*": "×", "/": "÷", "+": "+"}
_RESULT_PREFIX = "Resultado observado: "
_NUMBER = re.compile(r"[+\-−]?[0-9]+(?:[.,][0-9]+)*(?:[eE][+\-]?[0-9]{1,3})?\Z")


def parse_calculator_task(objective):
    """Recognize only explicit complete Calculator requests with two integers.

    Mixed tasks or requests without an explicit Calculator reference are left
    to normal routing. No expressions, shell commands, functions or eval.
    """
    if not isinstance(objective, str) or len(objective) > 200 or "calculadora" not in objective.casefold():
        return None
    m = _EXPRESSION.fullmatch(objective)
    if not m:
        return None
    lhs, op, rhs = m.groups()
    return {"left": lhs, "operator": _OPS[op], "right": rhs}


def _check(cancel, gate):
    gate()
    if cancel.is_set():
        raise OperatorError("Cálculo local cancelado.")


def _active(observation):
    active = observation.get("active") if isinstance(observation, dict) else None
    if not isinstance(active, dict) or active.get("title") != "Calculadora" or active.get("mode") != "window":
        raise OperatorError("A janela real da Calculadora não foi confirmada.")
    return active


def _control(observation, label):
    active = _active(observation)
    rows = active.get("controls", [])
    if not isinstance(rows, list):
        raise OperatorError("Controles da Calculadora indisponíveis.")
    ids = [r["id"] for r in rows if isinstance(r, dict) and r.get("kind") == "button"
           and r.get("label") == label and isinstance(r.get("id"), str) and r["id"]]
    if len(ids) != 1:
        raise OperatorError("Não foi possível identificar um botão aritmético exclusivo na Calculadora.")
    return ids[0]


def _observed_values(raw):
    """Only parse display numbers, accepting PT/EN grouping/decimal formats."""
    if not isinstance(raw, str) or not raw.startswith(_RESULT_PREFIX):
        return []
    value = raw[len(_RESULT_PREFIX):].strip().replace("−", "-")
    # The native accessibility tool joins multiple distinct displays by ', '.
    # Never pick one of several displays as if it were the sole result.
    if ", " in value or len(value) > 100:
        return []
    value = value.replace("\u00a0", "").replace("\u202f", "")
    if not _NUMBER.fullmatch(value):
        return []
    candidates = []
    # Each interpretation requires valid three-digit grouping; "12.8" cannot
    # become "128" simply by stripping a separator. Preserve the display as-is.
    for decimal, group in ((".", ","), (",", ".")):
        d, g = re.escape(decimal), re.escape(group)
        locale_pattern = rf"[+-]?(?:[0-9]+|[0-9]{{1,3}}(?:{g}[0-9]{{3}})+)(?:{d}[0-9]+)?(?:[eE][+-]?[0-9]{{1,3}})?"
        if not re.fullmatch(locale_pattern, value):
            continue
        try:
            number = Decimal(value.replace(group, "").replace(decimal, "."))
            if number.is_finite() and number.adjusted() <= 100 and number.adjusted() >= -100:
                candidates.append(number)
        except (InvalidOperation, ValueError):
            continue
    return candidates


def run_calculator_task(session, parsed, cancel, event, gate):
    """Operate a real observed app and return the exact confirmed display.

    No model call, no raw keyboard input and no substitute numerical result.
    """
    if not isinstance(parsed, dict) or set(parsed) != {"left", "operator", "right"}:
        raise OperatorError("Cálculo local inválido.")
    lhs, op, rhs = parsed["left"], parsed["operator"], parsed["right"]
    if not all(isinstance(n, str) and re.fullmatch(r"[0-9]{1,8}", n) for n in (lhs, rhs)) or op not in _LABELS:
        raise OperatorError("Somente dois números inteiros e uma operação aritmética são permitidos.")
    if op == "/" and int(rhs) == 0:
        raise OperatorError("Divisão por zero não é um cálculo válido.")
    if not isinstance(getattr(session, "scope", None), dict) or session.scope.get("allow_apps") is not True:
        raise OperatorError("Aplicativos não foram autorizados no Modo Computador.")
    session.on_wait = event
    _check(cancel, gate)
    observation = session.observe()

    def act(action, description):
        nonlocal observation
        _check(cancel, gate)
        outcome = session.act(action)
        _check(cancel, gate)
        if not isinstance(outcome, dict) or outcome.get("ok") is not True or not isinstance(outcome.get("observation"), dict):
            raise OperatorError("A interface não confirmou a ação da Calculadora.")
        observation = outcome["observation"]
        event(description)

    if not (isinstance(observation.get("active"), dict) and observation["active"].get("title") == "Calculadora"):
        apps = [x for x in observation.get("apps", []) if isinstance(x, dict) and x.get("kind") == "calculator"]
        windows = [x for x in observation.get("windows", []) if isinstance(x, dict) and x.get("kind") == "calculator"]
        if len(windows) == 1 and isinstance(windows[0].get("id"), str):
            act({"action": "focus_window", "id": windows[0]["id"]}, "Calculadora existente focalizada pela interface.")
        elif not windows and len(apps) == 1 and isinstance(apps[0].get("id"), str):
            act({"action": "open_app", "id": apps[0]["id"]}, "Calculadora aberta pela interface.")
        else:
            raise OperatorError("A Calculadora compatível não está disponível de forma exclusiva.")
    active_view=_active(observation)
    if active_view.get("focus_mode")=="uia_targeted":
        event("Windows não liberou o foco inicial; controles exatos da Calculadora serão acionados por acessibilidade, sem mover mouse ou teclado global.")

    # Clear arithmetic entry only, not documents/history/files, so the requested
    # expression starts from a known state even in a reused Calculator window.
    labels = ["Limpar cálculo", *lhs, _LABELS[op], *rhs, "="]
    if len(labels) > 19:
        raise OperatorError("Limite de botões do cálculo atingido.")
    for label in labels:
        cid = _control(observation, label)
        act({"action": "click", "control_id": cid}, "Botão da Calculadora confirmado: " + label + ".")
    _check(cancel, gate)
    # This is a cross-check, never used to synthesize the display or report.
    with localcontext() as ctx:
        ctx.prec = 40
        a, b = Decimal(lhs), Decimal(rhs)
        expected = a+b if op=="+" else a-b if op=="-" else a*b if op=="*" else a/b
        raw = _active(observation).get("text")
        values = _observed_values(raw)
        tolerance = max(abs(expected), Decimal(1)) * Decimal("1e-14")
        # Integer arithmetic must match exactly. Non-integral division may be
        # rounded by the real Calculator display.
        if not any(v == expected or (op == "/" and expected != expected.to_integral_value() and abs(v-expected) <= tolerance) for v in values):
            raise OperatorError("A Calculadora não exibiu um resultado numérico verificável. Nenhum resultado será inventado.")
    _check(cancel, gate)
    return "Cálculo confirmado na janela real da Calculadora (sem chamada de IA): " + raw[len(_RESULT_PREFIX):].strip()
