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
  `ruff` a `pytest` na Pythonu 3.10 (pandas 2.x) a 3.11 (pandas 3.x), v úloze
  `pinned` všechny testy s přesnými verzemi Docker image (`requirements.lock`, včetně
  TensorFlow pro síť CNN-LSTM) a v samostatné úloze porovnává simulaci s nezávislou
  referenční implementací (vectorbt).

## Moduly

| Modul | Účel | Stav |
| --- | --- | --- |
| `lab.data` | kanonický formát barů, zdroj Alpaca (stránkování, úpravy o korporátní akce), cache | hotovo |
| `lab.engine` | simulace obchodování: vstup na open následujícího baru, SL/TP podle high/low, náklady a skluz, equity se složeným úročením | hotovo |
| `lab.metrics` | výkonnostní a rizikové metriky z periodických výnosů (Sharpe, Sortino, MaxDD, Calmar, statistiky obchodů) | hotovo |
| `lab.features` | příznaky modelů jen z minulosti (výnosy, volatilita, vzdálenost od klouzavých průměrů, RSI, MACD, Bollinger %B, ATR, gap, rozpětí, z-skóre objemu) | hotovo |
| `lab.labels` | cílové veličiny sladěné s exekucí (výnos open→open od následujícího baru), trénovací množina jen z dat do data řezu | hotovo |
| `lab.universe` | pevně daný soubor instrumentů (15 ETF + 5 největších akcí podle tržní kapitalizace ke konci roku 2015), benchmark SPY | hotovo |
| `lab.tuning` | výběr hyperparametrů na validačním období (trénink do data řezu, hodnocení enginem s náklady), záznam všech pokusů; CLI `python -m lab.tune` | hotovo |
| `lab.walkforward` | walk-forward: každoroční přetrénování všech kandidátů, out-of-sample signály, výběr podle minulých let; CLI `python -m lab.walkforward` | hotovo |
| `lab.selection` | výběr strategie podle rizikových preferencí uživatele (prototyp k bodu 6 zadání): alokace v rozpočtu propadu, bootstrap horizontu, preference buy-and-hold bez spolehlivé výhody; CLI `python -m lab.selection` | hotovo |
| `lab.models` | strategie za jedním rozhraním: buy-and-hold, pravidla technické analýzy (SMA crossover, time-series momentum, RSI), logistická regrese, gradient boosting | hotovo |
| `lab.neural` | síť CNN-LSTM nad oknem posledních barů (TensorFlow): standardizace jen z tréninku, early stopping na nejnovější části tréninku bez překryvu štítků, deterministický trénink, průměr přes semínka | hotovo |
| `lab.registry` | zmrazení vybraných strategií pro forward test: přetrénování do data zmrazení, modely + manifest (data, parametry, příznaky, kód, verze knihoven, hashe souborů), načtení s kontrolou; CLI `python -m lab.freeze` | hotovo |
| `lab.forward` | forward test: denní pozice zmrazených strategií po zavření trhu, záznamy s řetězcem hashů, dopočet vynechaných dnů; CLI `python -m lab.forward run / verify` | hotovo |
| `lab.mirror` | zrcadlo jedné zmrazené strategie na paper účtu Alpaca: jen long, celé kusy, příkazy připravené na otevření, párování plnění s open, záznamy s řetězcem hashů; CLI `python -m lab.mirror run / verify / check` | hotovo |
| `lab.evaluation` | vyhodnocení forward testu: zaznamenané pozice přes engine, srovnání s buy-and-hold a rozklad rozdílu mezi záznamy a paper účtem na jednotlivé vlivy; CLI `python -m lab.evaluation` | hotovo |
| `lab.stats` | testy proti benchmarku s korekcí na výběr: bootstrap Sharpeho poměru, PSR, Deflated Sharpe ratio, Reality Check a SPA nad celým laděním, Holm; CLI `python -m lab.stats` | hotovo |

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

# porovnání s referenčními implementacemi (vectorbt, arch, pandas 2.x)
pip install -r requirements-reference.txt
REQUIRE_REFERENCE=1 pytest tests/lab/*_reference.py

# přesné verze Docker image včetně TensorFlow (testy sítě CNN-LSTM)
MSGPACK_PUREPYTHON=1 pip install -r requirements.lock pytest
REQUIRE_TENSORFLOW=1 pytest
```

## Metriky (`lab.metrics`)

- Všechny metriky vycházejí z jednoduchého výnosu každého baru křivky kapitálu, včetně
  barů bez pozice (výnos 0 %), nikoli z výnosů jednotlivých obchodů. Platforma po
  bakalářské práci annualizovala výnosy obchodů, a míchala tak různé doby držení.
- Annualizace počtem period za rok (252 pro denní bary): průměr × 252, směrodatná
  odchylka × √252; CAGR je geometrický.
- Sharpe a Sortino počítají nadvýnos nad roční sazbou (bezriziková sazba, resp.
  minimální požadovaný výnos; výchozí 0) převedenou na sazbu za periodu; směrodatná
  odchylka je výběrová (`ddof=1`).
- Sortino: downside deviation je odmocnina z průměru čtverců záporných odchylek od cíle
  přes **všechna** období (Sortino a Price, 1994).
- Maximální propad se měří od počátečního kapitálu: ztráta hned na prvním baru je propad.
- Calmar = CAGR / |maximální propad| za celé období (ne klasických 36 měsíců).
- Poměr s nulovým jmenovatelem (bez variability, bez propadu) je NaN.
- Shoda s nezávislou implementací (vectorbt) je ověřena v testu
  `tests/lab/test_metrics_reference.py` (relativní tolerance 1e-12).

## Příznaky a cílové veličiny (`lab.features`, `lab.labels`)

- Každý příznak v čase t závisí jen na barech do t včetně. Test ověřuje, že přidání
  pozdějších barů nezmění žádnou dřívější hodnotu žádného příznaku.
- Příznaky jsou bezrozměrné (výnosy, poměry, z-skóre), jeden model lze proto trénovat
  na více instrumentech.
- Sada příznaků je pojmenovaná a verzovaná (`DEFINITIONS_VERSION`,
  `feature_set_fingerprint`): zmrazený model nese otisk sady, se kterou byl trénován.
- Exponenciální průměry začínají prvním barem; po 500 barech (`HISTORY_BARS`) je vliv
  začátku menší než 1e-9, denní běh na posledních 500 barech tedy odpovídá backtestu.
- Cílová veličina je výnos od otevření následujícího baru přes h barů (open → open),
  protože signál z close baru t se vykoná na open baru t + 1. Test „orákula“ (skutečný
  směr obchodovaný enginem bez nákladů nikdy neprodělá) ověřuje, že časování štítků
  a exekuce sedí.
- Trénovací množina se počítá jen z barů do data řezu: posledních h + 1 barů nemá
  štítek a vypadne, purge konce trénovacího okna tedy plyne přímo z konstrukce.

## Strategie (`lab.models`)

- Strategie převádí bary jednoho instrumentu na cílovou pozici pro každý bar
  (1 long, 0 bez pozice, −1 short) z informací známých při close; engine ji vykoná na
  open následujícího baru. Test u každé strategie ověřuje, že signál v čase t nezávisí
  na pozdějších barech.
- Pravidla mají pevné, publikované parametry a nic se neučí (`models.rules()`):
  buy-and-hold jako benchmark; sledování trendu – SMA crossover 50/200 a time-series
  momentum (long, je-li close nad hodnotou před 252 bary; Moskowitz, Ooi a Pedersen,
  2012); návrat k průměru – RSI(14) 30/70 (long od poklesu RSI pod 30 do růstu nad 70;
  Wilder, 1978; stejné RSI jako příznak `rsi_14`). Všechna pravidla jsou long-only.
- Naučené strategie se trénují jednou na barech všech instrumentů do data řezu
  (sdružené učení – příznaky jsou bezrozměrné a ~2 500 denních barů jednoho
  instrumentu je pro samostatný model málo). Cílem je znaménko výnosu open → open od
  následujícího otevření; pravděpodobnost růstu se převádí na pozici vstupním prahem
  (výchozí 0,55, short volitelně pod 0,45).
- Standardizace příznaků je součástí modelu a učí se jen na trénovacích datech.
  Gradient boosting nepoužívá vnitřní early stopping: scikit-learn by vyčlenil
  *náhodnou* validační podmnožinu a smíchal tak dny z celého trénovacího období.
- Všechny náhodné prvky mají pevné semínko – trénink je reprodukovatelný (test).
- Test na syntetickém trhu se zasazeným vzorem (AR(1), φ = 0,4, teoretické maximum
  přesnosti znaménka ≈ 0,63) ověřuje, že se modely vzor naučí mimo trénovací vzorek
  (> 0,58), a že přepsání barů po datu řezu trénink nezmění.

## Síť CNN-LSTM (`lab.neural`)

- Úloha, data, štítky, datum řezu i vyhodnocení jsou stejné jako u modelů
  v `lab.models`; liší se jen vstup. Místo vektoru příznaků rozhodovacího baru vidí
  síť posledních `window` barů tabulky příznaků, může tedy využít jejich vývoj, ne jen
  aktuální hodnoty.
- Architektura: Conv1D (32 filtrů, jádro 3, ReLU) → MaxPooling1D(2) → LSTM → Dropout
  (0,3) → Dense (sigmoid), binární křížová entropie, Adam (1e-3), dávka 256. Stejnou
  rodinu architektury použila bakalářská práce (tři třídy, cenové hladiny jako vstupy,
  jeden instrument, škálování na všech datech včetně validace); zde běží v metodice
  `lab`.
- Okno končící barem t obsahuje bary t − window + 1 … t a nese štítek baru t. Okna
  nepřekračují hranici instrumentu, okna všech instrumentů se sdružují.
- Early stopping: nejnovějších 15 % oken každého instrumentu tvoří zastavovací
  množinu. Trénovací okna končí nejméně h barů před ní, štítky obou množin se tedy
  časově nepřekrývají. Trénink končí, když se ztráta na zastavovací množině 5 epoch
  nezlepší (nejvýše 50 epoch); ponechají se váhy nejlepší epochy. Zastavovací okna
  váhy nikdy neaktualizují.
- Standardizace: průměr a směrodatná odchylka každého příznaku z barů do posledního
  trénovacího okna (ne ze zastavovací množiny ani pozdějších barů), ořez na ±5 σ, aby
  jediný den krachu nesaturoval síť.
- Trénovací okna se nematerializují: dávky se skládají z matice standardizovaných
  řádků (paměť roste s počtem barů, ne s délkou okna).
- V ladění se každá síť trénuje v novém procesu (spawn): TensorFlow si v procesu
  ponechává ~20 MB z každé natrénované sítě, ukončený proces vrátí vše a každý trénink
  začíná ze stejného stavu. Výsledek v odděleném procesu je bitově shodný (test).
  Skript, který volá `run_tuning`, proto potřebuje `if __name__ == "__main__":`.
- Nároky (20 instrumentů × 2 743 barů, 2 vCPU): trénink se třemi semínky 41–77 s,
  celá mřížka sítě (8 tréninků) ~8,5 min; proces se sítí ve špičce ~0,97 GB (z toho
  ~0,65 GB samotný TensorFlow), hlavní proces ladění ~0,22 GB.
- Reprodukovatelnost: pevná semínka a deterministické operace TensorFlow – stejná data
  dají stejné váhy (test). Pro každé ze tří semínek se trénuje jedna síť
  a pravděpodobnosti se průměrují, což snižuje závislost výsledku na inicializaci.
- Testy: kauzalita (pravděpodobnost v čase t nezávisí na pozdějších barech); přepsání
  barů po datu řezu model nezmění; přepsání barů po posledním trénovacím štítku změní
  jen zastavovací ztrátu (standardizace a průběh tréninku zůstanou); naučení
  zasazeného vzoru (> 0,58); každý bar okna ovlivní výstup – tento test odhalil, že
  MaxPooling s `padding="valid"` při lichém počtu výstupů konvoluce zahodí právě
  rozhodovací bar, síť proto používá `padding="same"`.
- TensorFlow se importuje až při stavbě sítě: `lab` a ostatní rodiny modelů ho
  nepotřebují (test).

## Ladění hyperparametrů (`lab.tuning`, `python -m lab.tune`)

- Každý kandidát se natrénuje na barech do `train_end` (trénovací množina nevidí nic
  pozdějšího) a vyhodnotí se na validačním období `(train_end, valid_end]` enginem
  s náklady: každý instrument jako samostatný účet se stejným kapitálem. Příznaky smí
  použít dřívější bary (minulost), pozice existují jen ve validačním období.
- Kritérium: Sharpeho poměr rovnoměrně váženého portfolia účtů (průměr jejich denních
  výnosů, denní rebalancování).
- Náklady experimentu: bez poplatků (Alpaca), skluz 5 bp na každý obchod, půjčovné
  za short 1 % ročně.
- Mřížka: logistická regrese C ∈ {0,01; 0,1; 1}; gradient boosting hloubka ∈ {2, 3},
  learning rate ∈ {0,03; 0,1}, počet stromů ∈ {100, 300}; CNN-LSTM okno ∈ {30, 60}
  barů, jednotky LSTM ∈ {16, 32} (ostatní parametry pevné, viz výše); horizont 1 a 5
  dní; vstupní práh 0,50 / 0,52 / 0,55; long-only a long-short – celkem 180 pokusů.
- Ukládají se **všechny** pokusy: jejich počet a rozptyl Sharpeho poměrů vstupují do
  korekce na vícenásobné testování (Deflated Sharpe ratio). Na syntetickém trhu bez
  vzoru mají pokusy směrodatnou odchylku Sharpeho poměru kolem 0,5 – výběr nejlepšího
  bez korekce by byl optimistický.
- Za každou rodinu modelů se vybere nejlepší pokus; před forward testem se přetrénuje
  na všech barech do data zmrazení.
- Pravidla (`models.rules()`) se vyhodnotí na stejném období jako reference.
- Zpráva (JSON) obsahuje otisky dat každého instrumentu, otisk zdrojového kódu `lab`
  a záznam každého tréninku: dobu, počet trénovacích řádků, konfiguraci modelu a u sítě
  průběh ztráty po epochách pro každé semínko.
- Denní výnosy portfolia všech pokusů a referencí na validačním období se ukládají
  vedle zprávy (`<zpráva>.returns.parquet`, otisk ve zprávě) pro bootstrap a testy
  data snooping (`lab.stats`). Test ověřuje, že metriky přepočtené z uložených výnosů
  odpovídají zprávě.

## Zmrazení strategií (`lab.registry`, `python -m lab.freeze`)

- Před forward testem se pravidla a nejlepší pokus každé rodiny ze zprávy ladění
  přetrénují na všech barech od začátku dat do data zmrazení (poslední obchodní den
  před forward obdobím) a uloží se: model (`model.joblib` u scikit-learn, jeden
  `seed<k>.keras` na semínko u sítě; pravidla nemají soubory) a `manifest.json`.
- Manifest: továrna a parametry strategie, datum řezu a počet trénovacích řádků, otisk
  barů každého instrumentu, definice příznaků (verze, otisk sady), otisk kódu, který
  počítá signály (`features.py`, `labels.py`, `models.py`, `neural.py`), verze knihoven,
  výsledek na validaci, podle kterého byla strategie vybrána, a SHA-256 každého
  souboru modelu; u sítě i standardizace a průběh tréninku.
- `registry.json` uvádí všechny zmrazené strategie s hashi jejich manifestů. Commit
  registru do samostatného repozitáře je vnější časové razítko: modely existovaly
  dřív než data forward testu.
- Načtení (`registry.load`) strategii odmítne, když soubor nesedí s hashem, když se
  definice příznaků liší od zmrazených, nebo – bez výslovného povolení – když se liší
  kód signálů nebo verze knihoven: zmrazený model musí dávat zmrazené signály. Zmrazení
  se nikdy nepřepíše.
- Testy: zmrazená a načtená strategie dává stejné signály (u modelů i stejné
  pravděpodobnosti) jako natrénovaná; změněný soubor, jiné definice příznaků, jiný kód
  signálů a jiné verze knihoven se odmítnou; CLI zmrazí výběr zprávy a ověří ho.

## Forward test (`lab.forward`, `python -m lab.forward`)

- Každý obchodní den D, jakmile je denní bar konečný, se ze zmrazených strategií
  a posledních 500 barů do D spočítají pozice na otevření následujícího obchodního dne.
  Ceny jsou konečné krátce po zavření, objem až po večerním obchodování: 4 h 20 min po
  zavření podle kalendáře burzy Alpaca, i u zkrácených dnů. Záznamy z 21. a 22. 12. 2026
  vznikly dřív (1 h 35 min až 2 h 15 min po zavření), jejich poslední objem je o večer menší.
- Záznam `journal/<rok>/<D>.json`: pozice všech strategií a instrumentů,
  pravděpodobnosti naučených modelů, poslední bar a otisk barů každého instrumentu,
  registr (název, SHA-256), otisk kódu signálů, image a `prev_sha256` – SHA-256
  předchozího záznamu (první ukazuje na `registry.json`). Změna nebo odstranění
  kteréhokoli záznamu přeruší řetězec (`verify`).
- Záznam se nikdy nepřepíše. Vynechané dny se dopočítají postupně, každý jen z barů do
  svého data; záznam zapsaný až po otevření, pro které je určen, má `catch_up: true`
  (nešlo by podle něj obchodovat).
- Den bez baru některého instrumentu se odmítne a zůstane na další běh.
- Vyhodnocení (engine nad zaznamenanými pozicemi, `lab.evaluation`) je oddělené a dá se
  opakovat.
- `compare` odpovídá, zda forward test dělá totéž co backtest: zmrazené strategie projdou
  celou historii, jak vypadá dnes, a porovnají se s každým záznamem. Rozdíl znamená bar
  doplněný nebo opravený až po zápisu, nebo signál závislý na víc než 500 barech.
- Testy: záznamy obsahují signály zmrazených strategií z barů do svého dne, tvoří
  řetězec, dopočet vynechaných dnů, odmítnutí dne bez dat, zákaz přepsání, změna
  i odstranění záznamu se odhalí; záznam čeká na konec večera; denní záznamy se shodují
  s výpočtem nad celou historií a neúplný objem se v porovnání ukáže; kalendář převádí časy
  burzy do UTC i v letním čase a u zkráceného dne.

## Zrcadlo na paper účtu (`lab.mirror`, `python -m lab.mirror`)

- Jedna zmrazená strategie (gboost) se každý obchodní den před otevřením obchoduje na
  vlastním paper účtu Alpaca (ne na účtu platformy; klíče `MIRROR_ALPACA_API_KEY`,
  `MIRROR_ALPACA_API_SECRET`). Adresa API je pevně paper: živé klíče se k ní nepřihlásí.
- Podklad je záznam forward testu pro dnešní otevření (`for_open_of`). Jen long:
  krátká pozice znamená bez pozice (Alpaca neumí jedním příkazem na otevření přejít
  z long do short).
- Velikost: equity k poslednímu zavření se dělí na stejné sloty podle počtu instrumentů,
  cíl je `floor(slot × max(pozice, 0) / close)` celých kusů (cena z posledního baru
  záznamu forward testu). Instrument se obchoduje, když cíl přechází z nuly nebo na
  nulu, nebo když rozdíl přesáhne pásmo 2 % slotu.
- Příkazy: market s `time_in_force=day`, odeslané před otevřením, nejdřív prodeje.
  Klientské ID `mirror-<den>-<symbol>`: opakovaný běh (druhý cron, pád uprostřed)
  existující příkaz najde a nepošle ho podruhé. Odmítnutý příkaz se zapíše a ostatní
  jdou dál.
- Změna pravidla během testu: záznamy z 22. a 23. 12. 2026 mají příkazy na otevírací
  aukci (`time_in_force=opg`). Skutečná aukce je vyplní, paper účet ale žádnou aukci
  nemá: bere je jako market příkazy a zbytek krátce po otevření zruší. První den tak ze
  20 příkazů 17 propadlo bez jediného kusu a 2 se vyplnily částečně, účet zůstal z 90 %
  v hotovosti. Strategie, velikosti ani pásmo se neměnily; každý záznam nese svá pravidla
  (`rules`) a vyhodnocení příkazy obou druhů počítá zvlášť.
- Záznam `mirror/<rok>/<den>.json` (v repozitáři ats-forward vedle `journal/`): equity
  a hotovost k poslednímu zavření, držené kusy, cíle, odeslané příkazy, odkaz na záznam
  forward testu (SHA-256) a plnění příkazů předchozího záznamu: průměrná cena a počet
  kusů proti `open` surového denního baru (`slippage_bps`, kladný = náklad pro nákup
  i prodej) a rozdíl držených kusů proti očekávaným (`held_mismatch`: split, ruční
  obchod). Řetězec `prev_sha256` začíná u `registry.json`; `verify` kontroluje i to, že
  se provedené záznamy forward testu nezměnily.
- Den, kdy obchodovat nejde (chybí záznam pro toto otevření, záznam dopočtený až po
  otevření, běh po 9:25 ET), se zapíše jako `skipped` s důvodem. Před prvním záznamem
  forward testu se nezapisuje nic.
- Účet musí patřit jen zrcadlu: první běh vyžaduje prázdný účet, jinak se odmítnou
  pozice mimo univerzum, krátké pozice a otevřené příkazy, které zrcadlo neposlalo.
- Co paper účet měří: Alpaca v paper tradingu plní čekající příkazy v prvních minutách
  po otevření za kotaci v daném okamžiku (nákup za ask, prodej za bid), po náhodných
  částech, bez dopadu na trh, poplatků a dividend. Zrcadlo tedy měří provedení strategie
  přes brokera (jen long, celé kusy, hotovost, odmítnuté příkazy, spread a zpoždění při
  otevření), ne cenu skutečných aukčních plnění; chybějící dividendy jsou proti forward
  testu (data upravená o dividendy) systematický rozdíl.
- `check` ověří účet a záznamy bez obchodování. Testy: plán (jen long, celé kusy,
  pásmo, prodeje první), první den, opakovaný a spadlý běh, párování plnění včetně
  částečného, ruční obchod, vynechané dny, odmítnutí cizího stavu účtu, odmítnutý
  příkaz, suchý běh, změna záznamu nebo provedeného záznamu forward testu, mapování
  API Alpaca (opakování po 503, obsazené klientské ID, krátké pozice).

## Vyhodnocení forward testu (`lab.evaluation`, `python -m lab.evaluation`)

```bash
python -m lab.evaluation --registry <zmrazení> --journal <journal> --mirror <mirror> \
  [--out evaluation.json]
```

- Vstup: záznamy `lab.forward` a `lab.mirror` (řetězce hashů se nejdřív ověří) a denní
  bary. Modely se nenačítají a nic nepočítají, vyhodnocení se dá kdykoli opakovat.
- Záznamy: zaznamenané pozice každé strategie projdou `lab.engine` se stejnými náklady
  jako ladění, jeden účet na instrument, portfolio je průměr denních výnosů. Pozice
  otevřené poslední den zůstávají otevřené (ocenění na close). Počítají se jen dny, jejichž
  bar je konečný. Do 60 dnů jen celkový výnos a propad, od 60 dnů Sharpeho poměry
  a `stats.compare_sharpe` proti buy-and-hold.
- Rozdíl mezi záznamy a paper účtem: žebřík portfolií, kde každý stupeň mění jednu věc,
  takže se rozdíly sousedních stupňů sečtou přesně na celý rozdíl. Velikost vlivu závisí na
  pořadí stupňů; pořadí je dané předem, před prvními výsledky.

  | Stupeň | Co se mění |
  | --- | --- |
  | `journal` | strategie, jak se vyhodnocuje: long i short, náklady, dividendy |
  | `long_only` | krátké pozice jsou bez pozice |
  | `no_costs` | bez modelovaného skluzu a poplatku za půjčení |
  | `price_only` | bez dividend (paper účet je nepřipisuje) |
  | `account_rules` | celé kusy podle posledního close a pásmo místo denního vyvažování; pravidla počítá přímo `mirror.plan` |
  | `traded_days` | jen dny, kdy zrcadlo opravdu obchodovalo |
  | `filled_quantities` | skutečně vyplněné počty kusů |
  | `fill_prices` | skutečné ceny plnění místo open |
  | `reported_value` | hodnota účtu podle Alpaca místo close |

- Plnění a hodnota účtu za den jsou až v dalším záznamu zrcadla, rozdíl je proto známý do
  obchodního dne před posledním záznamem. K němu: úplnost plnění, skluz vážený objemem
  (nákup, prodej, proti modelovaným 5 bps) celkem i podle druhu příkazu
  (`fills_by_order`), změny pravidel zrcadla (`rule_changes`), hotovost navíc proti
  plněním (`other_cash`), neobchodované dny s důvodem, nesoulad držených kusů a splity.
- Zaznamenané ceny, které zdroj dat později opravil o víc než 1 bps, se vypíšou
  (`price_revisions`): signál vznikl z ceny, která už v datech není.
- Známé omezení zrcadla: ráno v den splitu je cena v záznamu ještě před splitem, ale držené
  kusy už po něm. Zrcadlo proto jednu pozici na den zmenší (split 2:1 na polovinu) a další
  den ji dokoupí. Kvůli tomu se pravidla nemění; vliv zůstává ve stupni `account_rules`.
- Testy: účet obchoduje skutečný `lab.mirror` proti simulovanému brokerovi se známou
  hodnotou. Výnosy záznamů podle ručního výpočtu; bezchybný broker má všechny stupně
  provedení nulové; skluz, částečné plnění, dividendy (nepřipsané i připsané), split,
  vynechané dny a krátká pozice se objeví právě ve svém stupni; součet stupňů je vždy celý
  rozdíl; změna druhu příkazu se vypíše a její příkazy se počítají zvlášť; nekonečný bar
  se nepočítá; změněný záznam a chybějící bar se odmítnou.

## Statistické testy (`lab.stats`, `python -m lab.stats`)

```bash
python -m lab.stats --report tuning/tuning-2026-12-20.json   # -> tuning-2026-12-20.stats.json
```

- Vstup: zpráva ladění nebo walk-forward a její denní výnosy (`<zpráva>.returns.parquet`,
  otisk se ověří). S benchmarkem (výchozí `buy_and_hold`: rovnoměrně vážené portfolio
  univerza) se srovnávají pravidla a vybraný model každé rodiny – u ladění na validačním
  období, na kterém se vybíralo, u walk-forward jen na hodnoticím období zprávy
  (`evaluation`). Nadvýnos je denní rozdíl výnosů strategie a benchmarku.
- Bootstrap: stacionární (Politis & Romano 1994), střední délka bloku je medián odhadu
  Politise & Whitea (2004, s opravou Pattona, Politise & Whitea 2009) přes nadvýnosy
  srovnávaných strategií. Všechny testy používají tytéž převzorkované dny (10 000
  vzorků, pevné semínko); citlivost testů ladění na délku bloku (×0,5 a ×2) je součástí
  výsledku.
- Sharpeho poměr proti benchmarku: percentilový interval Sharpeho poměru a rozdílu
  Sharpeho poměrů na stejných dnech, jednostranná p-hodnota rozdílu, Holmova korekce
  přes srovnávané strategie; PSR proti nule.
- Nadvýnos: roční nadvýnos, tracking error, information ratio (IR); p-hodnota kladného
  průměru ze studentizovaného bootstrapu na hranici nulové hypotézy (horní p-hodnota SPA
  s jedním modelem – konzistentní by jasně slabou strategii centrovala na její vlastní
  průměr a dala jí kolem 0,5), Holm; probabilistický Sharpeho poměr (PSR) a minimální
  délka záznamu pro IR > 0 na 95 % (Bailey & López de Prado 2012).
- Deflated Sharpe ratio vybraných modelů (Bailey & López de Prado 2014): PSR proti
  očekávanému maximu N pokusů bez schopnosti s rozptylem Sharpeho poměrů pokusů. N jsou
  pokusy rodiny, celého ladění a efektivní počet nezávislých pokusů (participation ratio
  vlastních čísel korelační matice; u přibližně jednoho pokusu je očekávané maximum
  nula). Počítá se dvakrát: Sharpeho poměr proti nule, jako v článku – ten splní
  i strategie, která je většinu času long na rostoucím trhu, bez jakékoli schopnosti –
  a IR nadvýnosu, který se ptá na schopnost. Vybíralo se podle Sharpeho poměru, ne IR,
  takže deflovaný IR je spíš přísnější.
- Data snooping celého ladění: Reality Check (White 2000) a test SPA (Hansen 2005;
  dolní, konzistentní a horní p-hodnota) nad průměrným denním nadvýnosem všech pokusů
  i každé rodiny – překonal benchmark aspoň jeden pokus? SPA je studentizovaný rozptylem
  průměru implikovaným stacionárním bootstrapem, i uvnitř každé replikace, jako v arch
  (K. Sheppard); Reality Check studentizovaný není.
- Diagnostika, ne test: tři dny s největším nadvýnosem v absolutní hodnotě a IR bez
  největšího a bez tří největších – stojí výsledek na pár dnech?
- Backtest platformy (`services/backtest_engine.py`, stránka Backtest,
  `POST /api/backtest/run`): až čtyři uložené strategie na jednom tickeru a období přes
  `lab.engine` se stejnými náklady, denní výnosy a metriky z `lab.metrics`, buy-and-hold
  jako benchmark a `stats.compare_sharpe` – bootstrapová část vyhodnocení (interval
  a p-hodnota rozdílu Sharpeho poměrů, Holm přes strategie požadavku, 2 000 vzorků).
- Výsledek `<zpráva>.stats.json` se nikdy nepřepíše; obsahuje otisk kódu, zprávy
  a výnosů a parametry bootstrapu.
- Testy: DSR reprodukuje příklad z článku (SR0 = 0,1132, DSR = 0,9004), PSR na minimální
  délce záznamu je 0,95, očekávané maximum roste s počtem pokusů bez skoku, Holm,
  efektivní počet pokusů, střední délka bloků, rozptyl bez bloků je výběrový rozptyl,
  SPA najde skutečnou výhodu a nevymyslí ji, Reality Check se na rozdíl od SPA utopí ve
  slabých modelech, pokus bez obchodu, celé vyhodnocení a CLI. Referenční test: rozptyl
  průměru, délka bloku a p-hodnoty Reality Check i SPA se na stejných bootstrapových
  vzorcích shodují s knihovnou arch (`tests/lab/test_stats_reference.py`).

## Walk-forward (`lab.walkforward`, `python -m lab.walkforward`)

```bash
python -m lab.walkforward --end 2026-12-18 --verbose   # -> .lab_cache/walkforward/walkforward-<datum>.json
python -m lab.stats --report .lab_cache/walkforward/walkforward-<datum>.json
```

- Foldy jsou kalendářní roky od `--first-year` (výchozí 2018) do roku `--end`. Ve foldu Y
  se každý kandidát mřížky ladění (rodina, parametry, horizont) natrénuje na barech do
  konce roku Y−1 – rozšiřující se okno od začátku dat, `training_set` vynechá řádky,
  jejichž štítek sahá za řez (purge horizontu štítku) – a pravděpodobnosti rozhodovacích
  barů roku Y spočítá z barů do konce roku Y. Trénink vždy předchází testovanému roku,
  embargo proto není potřeba: to chrání křížovou validaci, kde trénovací data mohou
  následovat po testovacích.
- Pravděpodobnosti foldů se slepí a každý pokus (práh vstupu, short) se vyhodnotí jednou
  přes celé out-of-sample období v `lab.engine` se stejnými náklady jako ladění; změna
  pozice na hranici foldu platí náklady jako každá jiná.
- Výběr: na začátku každého roku od `first_year + min_history` (výchozí 2020) se v každé
  rodině vybere pokus s nejvyšším Sharpeho poměrem out-of-sample výnosů všech předchozích
  let a obchodují se jeho signály toho roku. Je to výběr z ladění (nejlepší Sharpe na
  validaci, pak přetrénování) opakovaný každý rok jen s minulými daty; výsledkem je
  jedna strategie na rodinu (`<rodina> walk-forward`). Pokus, který neobchodoval (bez
  Sharpeho poměru), vybrat nelze; ze stejných vyhrává první v pořadí mřížky.
- Hodnoticí období začíná prvním vybraným rokem; zpráva ho uvádí (`evaluation`)
  a `lab.stats` testuje jen na něm. U modelů vybraných walk-forward je Deflated Sharpe
  ratio konzervativní mez: výběr proběhl na minulých datech, ne na hodnoceném období.
- Mezipaměť fitů (`--fit-cache`, výchozí `.lab_cache/walkforward/fits`): out-of-sample
  pravděpodobnosti každého dokončeného fitu, klíčem je otisk kódu, kandidát, fold
  a otisky dat, která fit viděl. Přerušený běh pokračuje, kde skončil, a běh s více
  rodinami použije společné fity.
- Zpráva: foldy, všechny fity (doba, řádky, řez), volby po letech se Sharpeho poměrem
  historie, metriky na hodnoticím období i na celém out-of-sample období, Sharpe a výnos
  po letech; denní výnosy referencí a pokusů (celé out-of-sample období) a výběrů (od
  prvního vybraného roku) v Parquet vedle JSON. Zpráva se nikdy nepřepíše.
- V platformě: stránka Evidence (z Advisoru) a `GET /api/advisor/evidence`
  (`services/walkforward_service.py`) nad nejnovější plnou zprávou a jejím `.stats.json`:
  odpověď slovy, tabulka proti buy-and-hold s intervalem rozdílu Sharpeho poměrů, růst,
  výnosy po letech, Reality Check a volby nastavení po letech. Nic se nepřepočítává kromě
  křivek růstu z denních výnosů zprávy.
- Testy: kalendářní foldy, každý kandidát se přetrénuje každý rok na rostoucím okně,
  slepené pravděpodobnosti jsou ty z fitu před daným rokem, změna cen od daného dne
  nezmění nic před ním (ani volby), volba je nejlepší Sharpe dřívějších let, pokus bez
  obchodu se nevybere, výběr obchoduje zvolený pokus jen v jeho roce, zasazené
  momentum se najde i out-of-sample, `lab.stats` na zprávě, mezipaměť (druhý běh bez
  jediného fitu dá totéž) a CLI.

## Výběr strategie podle rizikových preferencí (`lab.selection`, `python -m lab.selection`)

```bash
python -m lab.selection --report walkforward/walkforward-2026-12-20.json --profile balanced
python -m lab.selection --report walkforward/walkforward-2026-12-20.json --max-drawdown 0.15 --horizon 5
```

- Kandidáti: obchodovatelné strategie zprávy walk-forward – buy-and-hold, pravidla
  a výběr walk-forward každé rodiny modelů – s out-of-sample denními výnosy na jejím
  hodnoticím období. Zpráva ladění se odmítne: její výběr je in-sample.
- Rizikový profil uživatele: největší přijatelný propad (`max_drawdown`, např. 0,20),
  horizont v letech, jistota, že propad za horizont zůstane v limitu (`confidence`),
  volitelně strop roční volatility. Předvolby: `conservative` (10 %, 3 roky, 90 %),
  `balanced` (20 %, 3 roky, 90 %), `aggressive` (35 %, 5 let, 80 %).
- Cesty horizontu: stacionární blokový bootstrap hodnoticího období se střední délkou
  bloku 21 dní – měsíc drží pohromadě klidné a turbulentní úseky (délka podle Politise
  & Whitea je optimální pro průměr, ne pro propady); 5 000 cest délky horizontu, pro
  všechny kandidáty stejné dny, takže se zachová jejich závislost.
- Alokace: kandidát se drží s podílem w kapitálu, zbytek v hotovosti (denní
  rebalancování, hotovost bez úroku). Alokace je největší w na mřížce po 5 %, při níž
  propad za horizont zůstane v limitu aspoň na `confidence` cest a roční volatilita
  w·σ pod stropem.
- Volba: kandidát s nejvyšším mediánem výnosu za horizont při své alokaci. Při jednom
  rozpočtu rizika unese strategie s lepším poměrem výnosu a rizika víc kapitálu, takže
  kompromis mezi výnosem a rizikem rozhoduje limit uživatele.
- Jednoduchost: nekončí-li volba nad buy-and-hold (každý při své alokaci) aspoň na
  `edge_confidence` (90 %) cest, doporučí se buy-and-hold a volba je alternativa – bez
  spolehlivé výhody vyhrává nejjednodušší strategie bez modelového rizika. Nedá-li se
  držet nic nebo nic v mediánu nevydělá, doporučí se hotovost.
- Výstup na kandidáta: metriky hodnoticího období (a denní CVaR 95 %), alokace, medián
  a 5% a 95% kvantil výnosu za horizont, pravděpodobnost ztráty a propadu nad limit, jak
  často je nejlepší z držených a jak často končí nad buy-and-hold; doporučení s důvodem.
  JSON (`--out`) se nikdy nepřepíše.
- V platformě: stránka Advisor a `GET/POST /api/advisor` (`services/advisor_service.py`)
  na nejnovější plné zprávě walk-forward, s 2 000 cestami (odpověď za pár sekund).
- Testy: propad se počítá od počátečního kapitálu, alokace je největší podíl v rozpočtu
  propadu (o krok víc ho poruší), strop volatility, spolehlivě lepší strategie se vybere,
  bez spolehlivé výhody vyhrává buy-and-hold, hotovost, když se nevejde nic nebo nic
  nevydělá, stejné dny pro všechny kandidáty a reprodukovatelnost, validace profilu,
  kandidáti ze zprávy walk-forward, CLI.
