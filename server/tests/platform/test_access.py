"""Nothing but signing up and logging in works without a session."""

from __future__ import annotations

import re

OPEN = {
    ("POST", "/register"),
    ("POST", "/token"),
    ("POST", "/logout"),
    ("GET", "/docs"),
    ("GET", "/docs/oauth2-redirect"),
    ("GET", "/redoc"),
    ("GET", "/openapi.json"),
}


def test_every_other_address_asks_for_a_login(browser):
    """POST /run-automation used to trade for every user and list their emails to anybody."""
    client = browser()
    schema = client.get("/openapi.json").json()["paths"]
    addresses = {(m.upper(), path) for path, methods in schema.items() for m in methods}
    assert len(addresses) > 40
    assert ("POST", "/run-automation") not in addresses

    answers = {}
    for method, path in sorted(addresses - OPEN):
        url = re.sub(r"\{\w+\}", "1", path).replace("/api/data/1", "/api/data/SPY")
        answers[method, path] = client.request(method, url).status_code
    assert {a: s for a, s in answers.items() if s != 401} == {}
