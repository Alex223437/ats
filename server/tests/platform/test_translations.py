"""Every text the server can show to a person has its Czech in the interface.

The server writes English, some of it into the database (why a strategy could not trade, what
came of a signal), and the client translates it with ``cs.server.json`` when it is shown.
"""

import ast
import json
import re
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parents[2]
CZECH = SERVER.parent / "ats-client" / "src" / "i18n" / "cs.server.json"

# Emails are in English; the others speak to the author of a wrong request, not to a user.
INTERNAL = {
    "services/email_service.py",
    "services/rule_engine.py",
    "services/advisor_service.py",
    "services/walkforward_service.py",
}
# Put together from parts, with their own test below.
COMPOSED = {"Order sent: ….", "Order sent: … ….", "Already holds …."}

PATTERNS = [
    re.compile(".+".join(map(re.escape, re.split(r"\{\w+\}", text))), re.IGNORECASE)
    for text in json.loads(CZECH.read_text(encoding="utf-8"))
]


def translated(text: str) -> bool:
    return any(pattern.fullmatch(text) for pattern in PATTERNS)


def _ignored(tree: ast.Module) -> set[int]:
    """Docstrings, prints to the log, and the "message" of an answer that went well."""
    nodes: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body:
            nodes.append(getattr(node.body[0], "value", node.body[0]))
        elif isinstance(node, ast.Call) and getattr(node.func, "id", "") == "print":
            nodes += ast.walk(node)
        elif isinstance(node, ast.JoinedStr):
            nodes += [part for part in ast.walk(node) if part is not node]
        elif isinstance(node, ast.Dict):
            pairs = zip(node.keys, node.values, strict=True)
            nodes += [value for key, value in pairs if getattr(key, "value", None) == "message"]
    return {id(node) for node in nodes}


def _texts(path: Path) -> list[str]:
    """The sentences of a module, "…" in place of a value."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    ignored, found = _ignored(tree), []
    for node in ast.walk(tree):
        if id(node) in ignored:
            continue
        if isinstance(node, ast.JoinedStr):
            text = "".join(p.value if isinstance(p, ast.Constant) else "…" for p in node.values)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        else:
            continue
        if re.search(r"[A-Za-z]{2,} .*[A-Za-z…]", text):
            found.append(text.removeprefix("…: "))  # the client looks at it without the ticker
    return found


def test_every_text_has_a_translation():
    modules = [
        path
        for folder in ("routes", "schemas", "services")
        for path in sorted((SERVER / folder).glob("*.py"))
        if path.relative_to(SERVER).as_posix() not in INTERNAL
    ]
    missing = {
        f"{path.relative_to(SERVER)}: {text}"
        for path in modules
        for text in _texts(path)
        if text not in COMPOSED and not translated(text)
    }
    assert not missing


@pytest.fixture
def automation(make_session):
    """The service that puts sentences together from parts."""
    from services import automation_service

    return automation_service


@pytest.mark.parametrize("side", ["buy", "sell"])
@pytest.mark.parametrize("size", [{"notional": "500.00"}, {"qty": "1"}, {"qty": "0.5"}])
def test_an_order_in_words(automation, side, size):
    from services.orders import STOP_LOSS, TAKE_PROFIT

    assert translated(automation._sent({"side": side, **size}))
    assert translated(f"Order sent: {side}.")
    for reason in (STOP_LOSS, TAKE_PROFIT):  # "Stop loss. Order sent: …", sentence by sentence
        assert translated(f"{reason.capitalize()}.")


@pytest.mark.parametrize("action", ["buy", "sell"])
@pytest.mark.parametrize("quantity", [-3.0, 0.0, 1.0, 2.5])
def test_why_a_signal_led_to_nothing(automation, action, quantity):
    from services.orders import Position
    from services.signals import Signal

    signal = Signal(action, "2026-12-24T15:00:00", "2026-12-24T15:00:00", {})
    assert translated(automation._why_nothing(signal, Position(quantity, 100.0)))
