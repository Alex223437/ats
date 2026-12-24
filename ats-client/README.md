# Klient ATS

Webové rozhraní platformy v Reactu (Vite, SCSS, Recharts). Lokální spuštění popisuje
[README projektu](../README.md), produkční sestavení [deploy/README.md](../deploy/README.md).

```
src/
├── pages/        # stránky, každá má vlastní adresu
├── components/   # jejich části; společné prvky rozhraní jsou v components/ui
├── hooks/        # načítání a změny dat
├── services/     # volání API
├── context/      # přihlášený uživatel
├── utils/        # zápis čísel a dat, důvody chyb
└── i18n/         # čeština a angličtina
```

## Jazyky

Rozhraní je v češtině a angličtině. Poprvé rozhodne jazyk prohlížeče, potom volba v nastavení
(nepřihlášený ji má v záhlaví), kterou si prohlížeč pamatuje.

- Anglický text v kódu je zároveň klíčem překladu: `t('Open settings')`. České znění je
  v `src/i18n/cs.json`.
- `t('{ticker} added to your watchlist', { ticker })` do textu dosadí hodnotu, komponenta `<T>`
  i odkaz nebo zvýrazněné slovo.
- `plural(n, '{n} trade', '{n} trades')` vybere tvar podle počtu; čeština má `one`, `few`,
  `many` a `other`.
- Stejné anglické slovo s různým významem rozliší poznámka za svislou čarou: `t('Buy')` je
  „Nákup“, `t('Buy|verb')` je „Koupit“.
- Server píše anglicky, i do databáze (proč strategie neobchodovala, co se stalo se signálem).
  Jeho texty při zobrazení překládá `fromServer()` podle `src/i18n/cs.server.json`. Zprávy
  brokera Alpaca a e-maily zůstávají v angličtině.
- Čísla, částky a data zapisuje podle jazyka `src/utils/format.js`.

`npm run check:texts` najde text bez překladu, text mimo `t()` i překlad, který už nikdo
nepoužívá. Texty serveru hlídá `server/tests/platform/test_translations.py`. Obojí běží v CI.
