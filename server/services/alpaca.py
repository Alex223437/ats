"""The trading API of a user's own Alpaca account, paper or live.

A small client over ``requests`` instead of the ``alpaca-trade-api`` package (no longer
maintained): every call has a time limit, so a silent server cannot stop the automation,
and a refused request raises ``BrokerError`` with Alpaca's own reason.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urlsplit

import requests

from models.broker import UserBroker

PAPER_URL = "https://paper-api.alpaca.markets"
LIVE_URL = "https://api.alpaca.markets"
TIMEOUT_SECONDS = 15.0
# Fills come 100 a page; an account with more pages than this has no quick total.
FILLS_PAGE = 100
MAX_FILL_PAGES = 10
KEYS_REFUSED = "Alpaca does not accept these keys."


class BrokerError(RuntimeError):
    """Alpaca refused a request; ``str()`` is a reason the user can read."""

    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status


class BrokerUnavailable(BrokerError):
    """No answer from Alpaca now: whether an order got through is not known."""

    def __init__(self, reason: str = "Alpaca did not answer, try again in a minute.") -> None:
        super().__init__(502, reason)


def account_url(address: str | None) -> str:
    """The address of a paper or a live account, as people copy it from Alpaca.

    Only these two hosts: the server sends requests there on the user's behalf, and any
    other address would let a user reach services behind the server's firewall.
    """
    text = (address or "").strip()
    host = urlsplit(text if "//" in text else f"https://{text}").hostname
    for url in (PAPER_URL, LIVE_URL):
        if host == urlsplit(url).hostname:
            return url
    raise ValueError(
        "The address of an Alpaca account is paper-api.alpaca.markets (paper money) "
        "or api.alpaca.markets (real money)."
    )


class AlpacaAccount:
    def __init__(self, key: str, secret: str, address: str, session: Any = None):
        self.url = account_url(address)
        self._headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        self._session = session if session is not None else requests.Session()

    @property
    def paper(self) -> bool:
        return self.url == PAPER_URL

    def _request(
        self,
        method: str,
        path: str,
        params: Mapping[str, Any] | None = None,
        body: Mapping[str, Any] | None = None,
    ) -> Any:
        try:
            response = self._session.request(
                method,
                f"{self.url}/v2{path}",
                params=dict(params) if params else None,
                json=dict(body) if body else None,
                headers=self._headers,
                timeout=TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise BrokerUnavailable() from exc
        if response.status_code >= 500:
            raise BrokerUnavailable()
        if response.status_code >= 300:
            raise BrokerError(response.status_code, _reason(response))
        return response.json() if response.content else None

    def account(self) -> dict[str, Any]:
        return self._request("GET", "/account")

    def positions(self) -> list[dict[str, Any]]:
        return self._request("GET", "/positions")

    def orders(self, status: str = "all", limit: int = 50) -> list[dict[str, Any]]:
        """The latest orders first."""
        return self._request("GET", "/orders", {"status": status, "limit": limit})

    def order(self, order_id: str) -> dict[str, Any]:
        """One order with its stop loss and take profit orders in ``legs``."""
        return self._request("GET", f"/orders/{quote(order_id, safe='')}", {"nested": "true"})

    def order_by_client_id(self, client_order_id: str) -> dict[str, Any] | None:
        params = {"client_order_id": client_order_id}
        try:
            return self._request("GET", "/orders:by_client_order_id", params)
        except BrokerError as exc:
            if exc.status == 404:
                return None
            raise

    def submit(self, order: Mapping[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/orders", body=order)

    def cancel(self, order_id: str) -> None:
        self._request("DELETE", f"/orders/{quote(order_id, safe='')}")

    def close(self, symbol: str) -> dict[str, Any]:
        """Sell (or buy back) the whole position at market."""
        return self._request("DELETE", f"/positions/{quote(symbol, safe='')}")

    def fills(self) -> list[dict[str, Any]] | None:
        """Every fill of the account, or None if there are too many to add up."""
        fills: list[dict[str, Any]] = []
        params: dict[str, Any] = {"page_size": FILLS_PAGE}
        for _ in range(MAX_FILL_PAGES):
            page = self._request("GET", "/account/activities/FILL", params)
            fills += page
            if len(page) < FILLS_PAGE:
                return fills
            params["page_token"] = page[-1]["id"]
        return None


def _reason(response: Any) -> str:
    try:
        message = str(response.json()["message"])
    except (ValueError, KeyError, TypeError):
        message = ""
    # 403 also means an order the account cannot pay; bad keys then say just "forbidden.".
    if response.status_code == 401 or message.lower().startswith("forbidden"):
        return KEYS_REFUSED
    return f"Alpaca: {message}" if message else f"Alpaca refused it ({response.status_code})."


def account_of(broker: UserBroker) -> AlpacaAccount:
    """The account a user connected."""
    if not broker.api_key or not broker.api_secret:
        raise BrokerError(409, "The stored keys cannot be read any more, connect Alpaca again.")
    try:
        return AlpacaAccount(broker.api_key, broker.api_secret, broker.base_url)
    except ValueError as exc:
        raise BrokerError(409, str(exc)) from exc


def total_profit(account: Mapping[str, Any], fills: list[dict[str, Any]] | None) -> float | None:
    """Profit since the account was opened: money from the fills plus what is held now.

    The money from the fills alone would show every open position as a loss of its price.
    """
    if fills is None:
        return None
    money = sum(
        float(fill["price"]) * float(fill["qty"]) * (-1 if fill["side"] == "buy" else 1)
        for fill in fills
    )
    held = float(account.get("long_market_value") or 0) + float(
        account.get("short_market_value") or 0
    )
    return round(money + held, 2)
