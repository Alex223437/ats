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
  `ruff` a `pytest` na Pythonu 3.10 (pandas 2.x) a 3.11 (pandas 3.x).

## Moduly

| Modul | Účel | Stav |
| --- | --- | --- |
| `lab.data` | kanonický formát barů, zdroj Alpaca (stránkování, úpravy o korporátní akce), cache | hotovo |
| `lab.engine` | simulace obchodování: vstup na open následujícího baru, SL/TP podle high/low, náklady a skluz, equity se složeným úročením | plán |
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

## Spuštění testů

```bash
cd server
pip install -r requirements-dev.txt
ruff check lab tests && ruff format --check lab tests
pytest
```
