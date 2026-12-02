"""Instruments of the thesis experiments, fixed before any result is seen.

Selection rule (variant "c" of the methodology: ETFs as the base plus a few stocks):

* **ETFs** – free of survivorship bias, since a fund's membership does not depend on
  which companies later grew: ten Select Sector SPDR funds with daily history since
  2016 (XLC, launched in 2018, is left out), the broad US market (SPY, QQQ, IWM),
  long Treasuries (TLT) and gold (GLD), so that the sample covers different regimes.
* **Stocks** – the five largest US companies by market capitalisation at the end of
  2015, i.e. at the start of the data (daily bars from 2016): Apple, Alphabet,
  Microsoft, Exxon Mobil and Berkshire Hathaway (Financial Times ranking, Q4 2015).
  Taking the ranking known at the start instead of today's largest companies limits
  survivorship bias; the bias that remains (large caps at the start) is discussed in
  the thesis.

SPY is the buy-and-hold benchmark.
"""

from __future__ import annotations

SECTOR_ETFS: tuple[str, ...] = (
    "XLB",  # materials
    "XLE",  # energy
    "XLF",  # financials
    "XLI",  # industrials
    "XLK",  # technology
    "XLP",  # consumer staples
    "XLRE",  # real estate
    "XLU",  # utilities
    "XLV",  # health care
    "XLY",  # consumer discretionary
)
MARKET_ETFS: tuple[str, ...] = ("SPY", "QQQ", "IWM")
OTHER_ETFS: tuple[str, ...] = ("TLT", "GLD")
STOCKS: tuple[str, ...] = ("AAPL", "GOOGL", "MSFT", "XOM", "BRK.B")

ETFS: tuple[str, ...] = SECTOR_ETFS + MARKET_ETFS + OTHER_ETFS
UNIVERSE: tuple[str, ...] = ETFS + STOCKS
BENCHMARK = "SPY"
DATA_START = "2016-01-01"

__all__ = [
    "BENCHMARK",
    "DATA_START",
    "ETFS",
    "MARKET_ETFS",
    "OTHER_ETFS",
    "SECTOR_ETFS",
    "STOCKS",
    "UNIVERSE",
]
