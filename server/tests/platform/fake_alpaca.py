"""Alpaca's trading API for one account, in memory.

It stands in for ``requests.Session`` in ``services.alpaca``, so the tests cover the whole
way from a page of the platform to the HTTP request. A market order waits until ``trade``
fills it, as it does at Alpaca before the market opens.
"""

from __future__ import annotations

import datetime as dt
import json as jsonlib
from typing import Any
from urllib.parse import urlsplit

import requests

KEYS = ("PK-TEST", "secret")
CLOSED = {"filled", "canceled", "expired", "rejected"}


class Response:
    def __init__(self, status: int, body: Any = None):
        self.status_code = status
        self.content = b"" if body is None else jsonlib.dumps(body).encode()

    def json(self):
        return jsonlib.loads(self.content)


class FakeAlpaca:
    def __init__(self) -> None:
        self.keys = {KEYS}
        self.money = 100_000.0
        self.opened_with = self.money
        self.held: dict[str, tuple[float, float]] = {}  # symbol -> shares, average price
        self.prices: dict[str, float] = {}
        self.orders: list[dict[str, Any]] = []
        self.fills: list[dict[str, Any]] = []
        self.requests: list[tuple[str, str]] = []
        self.clock = lambda: dt.datetime.now(dt.timezone.utc)
        self.down = False
        self.loses = ""  # "answer": an order gets through but its answer does not; "order"
        self.refusal: str | None = None  # why the next orders are refused

    # --- what happens at the exchange ---------------------------------------------------

    def trade(self, symbol: str, price: float, part: float = 1.0) -> None:
        """Fill the market orders that wait for this symbol (a part of each) at a price."""
        self.prices[symbol] = price
        for order in self.orders:
            waits = order["type"] == "market" and order["status"] not in CLOSED
            if order["symbol"] == symbol and waits:
                total = float(order["qty"] or float(order["notional"]) / price)
                self._fill(order, total * part - float(order["filled_qty"]), price, part >= 1)

    def fill_leg(self, order_id: str, price: float) -> None:
        """A stop loss or take profit order of a bracket is reached; the other one ends."""
        order = next(o for o in self.orders if o["id"] == order_id)
        self._fill(order, float(order["qty"]), price, True)
        for parent in self.orders:
            if order_id in parent["leg_ids"]:
                for other in parent["leg_ids"]:
                    if other != order_id:
                        self._order(other)["status"] = "canceled"

    def _fill(self, order: dict[str, Any], qty: float, price: float, whole: bool) -> None:
        signed = qty if order["side"] == "buy" else -qty
        shares, average = self.held.get(order["symbol"], (0.0, 0.0))
        left = round(shares + signed, 9)
        if shares * signed >= 0:
            average = (abs(shares) * average + qty * price) / (abs(shares) + qty)
        elif shares * left < 0:
            average = price
        self.held[order["symbol"]] = (left, average)
        if not left:
            del self.held[order["symbol"]]
        self.money -= signed * price
        order["filled_qty"] = str(round(float(order["filled_qty"]) + qty, 9))
        order["filled_avg_price"] = str(price)
        order["status"] = "filled" if whole else "partially_filled"
        order["filled_at"] = self.clock().isoformat()
        self.fills.insert(
            0,
            {
                "id": f"fill-{len(self.fills)}",
                "activity_type": "FILL",
                "symbol": order["symbol"],
                "side": order["side"],
                "qty": str(qty),
                "price": str(price),
            },
        )

    # --- the API ------------------------------------------------------------------------

    def request(
        self, method, url, params=None, json=None, headers=None, timeout=None, allow_redirects=None
    ):
        assert timeout, "a request without a time limit can hang the automation"
        path = urlsplit(url).path.removeprefix("/v2")
        self.requests.append((method, url))
        if self.down:
            raise requests.ConnectionError("no route to host")
        if (headers["APCA-API-KEY-ID"], headers["APCA-API-SECRET-KEY"]) not in self.keys:
            return Response(401, {"code": 40110000, "message": "request is not authorized"})
        name = path.strip("/").split("/")
        if method == "POST":
            if self.loses != "order":
                answer = self._submit(json)
            if self.loses:
                raise requests.ReadTimeout("timed out")
            return answer
        if name[0] == "account":
            return Response(200, self._page(params) if len(name) > 1 else self._account())
        if name[0] == "orders:by_client_order_id":
            wanted = params["client_order_id"]
            found = [o for o in self.orders if o["client_order_id"] == wanted]
            return Response(200, {**found[0], "legs": None}) if found else self._missing("order")
        if name[0] == "positions":
            return self._positions(method, name[1:])
        if len(name) == 1:
            main = [o for o in reversed(self.orders) if not o["is_leg"]]
            only_open = (params or {}).get("status", "open") == "open"
            return Response(200, [o for o in main if not (only_open and o["status"] in CLOSED)])
        order = self._order(name[1])
        if order is None:
            return self._missing("order")
        if method == "GET":
            return Response(200, self._nested(order))
        if order["status"] in CLOSED:
            return Response(422, {"code": 42210000, "message": "order is not cancelable"})
        order["status"] = "canceled"
        return Response(204)

    def _missing(self, what: str) -> Response:
        return Response(404, {"code": 40410000, "message": f"{what} does not exist"})

    def _order(self, order_id: str) -> dict[str, Any] | None:
        return next((o for o in self.orders if o["id"] == order_id), None)

    def _nested(self, order: dict[str, Any]) -> dict[str, Any]:
        return {**order, "legs": [self._order(i) for i in order["leg_ids"]] or None}

    def _account(self) -> dict[str, Any]:
        values = [q * self.prices.get(s, p) for s, (q, p) in self.held.items()]
        equity = self.money + sum(values)
        return {
            "status": "ACTIVE",
            "cash": str(self.money),
            "buying_power": str(2 * self.money),
            "equity": str(equity),
            "last_equity": str(self.opened_with),
            "portfolio_value": str(equity),
            "long_market_value": str(sum(v for v in values if v > 0)),
            "short_market_value": str(sum(v for v in values if v < 0)),
        }

    def _page(self, params) -> list[dict[str, Any]]:
        size, after = params["page_size"], params.get("page_token")
        start = 1 + [f["id"] for f in self.fills].index(after) if after else 0
        return self.fills[start : start + size]

    def _positions(self, method: str, name: list[str]) -> Response:
        if method == "GET":
            return Response(200, [self._position(symbol) for symbol in self.held])
        if name[0] not in self.held:
            return self._missing("position")
        qty = self.held[name[0]][0]
        side = "sell" if qty > 0 else "buy"
        return self._submit(
            {"symbol": name[0], "qty": str(abs(qty)), "side": side, "type": "market"}
        )

    def _position(self, symbol: str) -> dict[str, Any]:
        qty, average = self.held[symbol]
        price = self.prices.get(symbol, average)
        return {
            "symbol": symbol,
            "qty": str(qty),
            "avg_entry_price": str(average),
            "current_price": str(price),
            "market_value": str(qty * price),
            "unrealized_pl": str(qty * (price - average)),
            "unrealized_plpc": str(price / average - 1),
        }

    def _submit(self, order: dict[str, Any]) -> Response:
        if self.refusal:
            return Response(403, {"code": 40310000, "message": self.refusal})
        legs = [("take_profit", "limit"), ("stop_loss", "stop")]
        given = [(kind, type_) for kind, type_ in legs if order.get(kind)]
        needed = {"bracket": 2, "oto": 1, None: 0}[order.get("order_class")]
        if len(given) != needed:
            return Response(422, {"code": 42210000, "message": "wrong legs for the order class"})
        if given and float(order["qty"]) % 1:
            return Response(
                422, {"code": 42210000, "message": "fractional orders must be simple orders"}
            )
        signed = float(order.get("qty") or 0) * (1 if order["side"] == "buy" else -1)
        shares = self.held.get(order["symbol"], (0.0, 0.0))[0]
        if order["side"] == "sell" and shares + signed < 0 and signed % 1:
            return Response(
                403, {"code": 40310000, "message": "fractional orders cannot be sold short"}
            )
        waiting = [
            o
            for o in self.orders
            if o["symbol"] == order["symbol"]
            and o["side"] == order["side"]
            and o["status"] not in CLOSED | {"held"}
        ]
        reserved = sum(float(o["qty"] or 0) for o in waiting)
        if order["side"] == "sell" and shares > 0 and shares - reserved + signed < 0:
            return Response(
                403,
                {"code": 40310000, "message": "insufficient qty available for order"},
            )
        placed = self._add(order)
        exit_side = "sell" if order["side"] == "buy" else "buy"
        for _, type_ in given:
            leg = {**order, "side": exit_side, "type": type_, "client_order_id": f"leg-{type_}"}
            leg.update(order["take_profit"] if type_ == "limit" else order["stop_loss"])
            placed["leg_ids"].append(self._add(leg, is_leg=True)["id"])
        return Response(200, self._nested(placed))

    def _add(self, order: dict[str, Any], is_leg: bool = False) -> dict[str, Any]:
        number = len(self.orders) + 1
        placed = {
            "id": f"order-{number}",
            "client_order_id": order.get("client_order_id", f"client-{number}"),
            "symbol": order["symbol"],
            "side": order["side"],
            "type": order["type"],
            "order_class": "" if is_leg else order.get("order_class", ""),
            "time_in_force": order.get("time_in_force", "day"),
            "qty": order.get("qty"),
            "notional": order.get("notional"),
            "limit_price": order.get("limit_price"),
            "stop_price": order.get("stop_price"),
            "filled_qty": "0",
            "filled_avg_price": None,
            "status": "held" if is_leg else "accepted",
            "submitted_at": self.clock().isoformat(),
            "filled_at": None,
            "is_leg": is_leg,
            "leg_ids": [],
        }
        self.orders.append(placed)
        return placed
