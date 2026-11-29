# `lab` – experimentální rámec platformy ATS

Balíček `lab` je jádro diplomové práce: metodicky korektní příprava dat, backtesting,
walk-forward validace, modely strojového učení a statistické vyhodnocení.
Stav platformy po bakalářské práci je označen tagem `bp-baseline`.

## Architektonické zásady

- **Nezávislost na platformě.** `lab` neimportuje FastAPI, SQLAlchemy ani nic ze
  `server/` mimo sebe. Experimenty lze spouštět z příkazové řádky a testovat bez
  databáze; platforma volá `lab` přes tenké služby (`services/`).
- **Jeden formát dat.** Každý zdroj vrací bary v kanonickém formátu
  (`lab/data/schema.py`), ostatní moduly neřeší, odkud data pocházejí.
- **Reprodukovatelnost.** Data se ukládají do lokální cache (Parquet) a každý
  experiment eviduje otisk dat (`frame_fingerprint`), parametry a verzi kódu.
- **Testy jsou součástí každé změny.** CI (`.github/workflows/lab.yml`) spouští
  `ruff` a `pytest` na Pythonu 3.10 (pandas 2.x) a 3.11 (pandas 3.x) a v samostatné
  úloze porovnává simulaci s nezávislou referenční implementací (vectorbt).

## Moduly

| Modul | Účel | Stav |
| --- | --- | --- |
| `lab.data` | kanonický formát barů, zdroj Alpaca (stránkování, úpravy o korporátní akce), cache | hotovo |
| `lab.engine` | simulace obchodování: vstup na open následujícího baru, SL/TP podle high/low, náklady a skluz, equity se složeným úročením | hotovo |
| `lab.metrics` | výkonnostní a rizikové metriky z periodických výnosů (Sharpe, Sortino, MaxDD, …) | plán |
| `lab.splitting` | chronologické dělení dat, purged walk-forward s embargem | plán |
| `lab.models` | jednotné rozhraní pro klasické ML modely a neuronové sítě, škálování jen v rámci trénovacího okna | plán |
| `lab.registry` | evidence experimentů (data, parametry, verze modelů, výsledky) | plán |
| `lab.stats` | statistické testy a korekce na vícenásobné porovnávání | plán |

## Kanonický formát barů

- index `timestamp`: `DatetimeIndex` v UTC, rostoucí, bez duplicit,
- sloupce `open`, `high`, `low`, `close`, `volume` (float64, bez NaN),
- volitelně `vwap`, `trade_count`.

Výchozí nastavení odpovídá metodice práce: denní bary (`1Day`), ceny upravené
o splity i dividendy (`adjustment="all"`), konsolidovaný feed SIP.

```python
from lab.data import AlpacaBarSource, BarRequest, CachedBarSource

# Klíče se čtou z proměnných prostředí ALPACA_API_KEY a ALPACA_API_SECRET.
source = CachedBarSource(AlpacaBarSource(), ".lab_cache")
bars = source.get_bars(BarRequest("AAPL", "2016-01-01", "2025-12-31"))
```

## Simulace obchodování (`lab.engine`)

Signál je cílová pozice rozhodnutá na close každého baru (`1` long, `0` bez pozice,
`-1` short). Změna se provede na **open následujícího baru**, signál posledního baru
se neprovede, takže simulace nevidí do budoucnosti.

- Každý obchod platí skluz (cena plnění se posune proti obchodu) a poplatek
  z objemu obchodu; short platí poplatek za vypůjčení akcií na každém close.
- Pozice používá celý aktuální kapitál (zlomkové akcie), výnosy se skládají.
- Stop-loss a take-profit se počítají od ceny vstupu a kontrolují podle high/low
  každého baru včetně vstupního. Při gapu se vystupuje za open. Pokud bar zasáhne
  obě úrovně, předpokládá se nejdřív stop-loss (pesimistická volba).
- Po výstupu na stop-lossu či take-profitu se znovu vstoupí až po změně signálu.
- Equity se oceňuje na každém close; otevřená pozice se na konci uzavře včetně nákladů.

```python
from lab.engine import CostModel, ExecutionConfig, run_backtest

config = ExecutionConfig(
    costs=CostModel(commission_bps=5, slippage_bps=5),
    stop_loss=0.05,
    take_profit=0.10,
)
result = run_backtest(bars, signal, config)
result.equity, result.returns, result.trades, result.costs
```

Korektnost ověřují scénáře s ručně spočtenými výsledky a invarianty
(`tests/lab/test_engine.py`) a porovnání s nezávislou implementací vectorbt na
náhodných datech: equity se shoduje na strojovou přesnost
(`tests/lab/test_engine_reference.py`).

## Spuštění testů

```bash
cd server
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
pytest

# porovnání s referenční implementací (vectorbt, pandas 2.x)
pip install -r requirements-reference.txt
REQUIRE_REFERENCE=1 pytest tests/lab/test_engine_reference.py
```
