# Nasazení na VPS

Platforma běží na vlastním VPS (Ubuntu 22.04, nginx spravovaný přes aaPanel, Docker)
na adrese **`https://ats.olrosa.com/`** (do 2. 12. 2026 pod cestou
`https://demo.olrosa.com/ats/`, staré odkazy se přesměrují).

```
internet ──HTTPS──> nginx (hostitel)
                     ├── ats.olrosa.com/      statický frontend  /www/wwwroot/ats
                     └── ats.olrosa.com/api/ ─> 127.0.0.1:8090  FastAPI (Docker)
                                                  └── PostgreSQL (Docker, bez publikovaného portu)
```

- Frontend i API sdílejí jeden origin, takže není potřeba CORS a autentizační
  cookie může mít `SameSite=Lax`. Vlastní host odděluje aplikaci od ostatních
  aplikací na serveru (same-origin policy, cookie se jinam neposílá).
- nginx před API odstraní prefix `/api`; API ho zná (`ROOT_PATH`), aby Swagger UI
  na `/api/docs` načetl schéma ze správné adresy.
- Databáze ani API nejsou z internetu dostupné přímo; API naslouchá jen na localhostu.
- Plánovač strategií běží v jediném kontejneru API (viz `scheduler.py`).

## Soubory

| Soubor | Účel |
| --- | --- |
| `docker-compose.yml` | PostgreSQL + API (image ze `server/Dockerfile`) |
| `.env.example` | vzor konfigurace; skutečný `deploy/.env` je jen na serveru (`chmod 600`) |
| `nginx/ats.olrosa.com.conf` | virtuální host (HTTPS, statika, proxy `/api/`) |
| `nginx/ats-demo-redirect.conf` | přesměrování starých odkazů `demo.olrosa.com/ats/…` |
| `nginx/ats-demo.olrosa.com.conf` | varianta pod cestou sdíleného hostitele (nepoužívá se) |
| `deploy.sh` | aktualizace: git pull, build a restart API, build frontendu |
| `forward.sh` | forward test: denní záznam signálů zmrazených strategií do repozitáře ats-forward (cron) |
| `mirror.sh` | zrcadlo strategie gboost na vlastním paper účtu Alpaca: příkazy odeslané před otevřením, záznam do repozitáře ats-forward (cron) |
| `walkforward.sh` | walk-forward vyhodnocení (`lab.walkforward` + `lab.stats`) v aktuálním image serveru, výsledky do repozitáře ats-forward (ručně) |

Kde je aplikace publikována, určují dvě hodnoty v `deploy/.env`:

| | `BASE_PATH` | `PUBLIC_URL` |
| --- | --- | --- |
| vlastní doména (nyní) | `/` | `https://ats.olrosa.com/` |
| pod cestou sdíleného hostitele | `/ats/` | `https://demo.olrosa.com/ats/` |

CI (`.github/workflows/image.yml`) ověřuje obě varianty.

## První nasazení

1. DNS: záznam `A ats.olrosa.com → IP serveru` (zóna olrosa.com: DNS manažer LinkHost).
2. Kód a konfigurace:
   ```bash
   git clone https://github.com/Alex223437/ats.git /opt/ats
   install -m 600 /opt/ats/deploy/.env.example /opt/ats/deploy/.env
   # vyplnit klíče; POSTGRES_PASSWORD a SECRET_KEY vygenerovat: openssl rand -hex 32
   ```
   `SECRET_KEY` podepisuje přihlášení a šifruje klíče brokera uložené v databázi
   (`server/services/encryption.py`). Bez něj je ze zálohy databáze nikdo nepřečte, proto ho
   zálohovat zvlášť. Po jeho změně se všichni přihlásí znovu a znovu připojí brokera.
3. API a frontend: `/opt/ats/deploy/deploy.sh`
4. nginx a certifikát (jednorázově): nejdřív jen blok `listen 80` z `nginx/ats.olrosa.com.conf`
   do `/www/server/panel/vhost/nginx/ats.olrosa.com.conf`, `nginx -t && nginx -s reload`, potom
   ```bash
   certbot certonly --webroot -w /www/wwwroot/ats -d ats.olrosa.com \
       --deploy-hook "/www/server/nginx/sbin/nginx -s reload"
   ```
   a nakonec celý soubor, znovu `nginx -t && nginx -s reload`. Certifikát obnovuje
   `certbot.timer` (ověřit: `certbot renew --dry-run`).

## Aktualizace

```bash
/opt/ats/deploy/deploy.sh
```

Migrace databáze (Alembic) se spouštějí automaticky při startu kontejneru API. Databáze
a neuronové sítě natrénované uživateli jsou ve svazcích Dockeru (`pgdata`, `networks`) a
aktualizaci přežijí.

Před sestavením `deploy.sh` kontroluje volné místo. Změna závislostí
(`server/requirements.lock` nebo začátek `server/Dockerfile` po jejich instalaci) znamená
celý nový image vedle běžícího (~5 GB s TensorFlow): skript smaže zastaralou cache sestavení
a vyžaduje `MIN_FREE_GB` (výchozí 6 GB). Změna kódu přestaví jen poslední vrstvy a stačí
1 GB. Když místo nestačí, skončí dřív, než cokoli změní na běžící verzi.

Jednotlivý nový balíček kvůli tomu nejde do `requirements.lock`, ale do
`server/requirements-added.lock` s vlastní malou vrstvou; do hlavního souboru se přesune při
nejbližší plánované aktualizaci závislostí. Základní image je ve `Dockerfile` připnutý
digestem: plovoucí tag `python:3.11-slim` při každé aktualizaci na Docker Hubu nečekaně
přestavěl celou vrstvu závislostí (~3 GB), což kontrola místa neviděla.

Logy: `docker compose -f /opt/ats/deploy/docker-compose.yml logs -f server`.

## Forward test

Zmrazené strategie (`python -m lab.freeze`, viz `server/lab/README.md`) počítají
každý obchodní den po zavření trhu pozice na další otevření (`python -m lab.forward`).
Záznamy jdou do soukromého repozitáře
[Alex223437/ats-forward](https://github.com/Alex223437/ats-forward): commit je vnější
časové razítko a řetězec hashů v záznamech odhalí dodatečnou změnu.

- Klon `/opt/ats-forward`; server do něj pushuje deploy klíčem
  `/root/.ssh/ats_forward_deploy` (zápis jen do tohoto repozitáře), host klíč GitHubu
  je připnutý v `/root/.ssh/known_hosts_github`.
- Strategie běží v připnutém image (`FORWARD_IMAGE` v `deploy/.env`, např.
  `ats-forward:2026-12-21`): nasazení novějšího API na ně nemá vliv. Načtení zmrazené
  strategie navíc odmítne jiný kód signálů nebo jiné verze knihoven.
- `FORWARD_REGISTRY` je cesta ke zmrazení v klonu (např. `frozen/2026-12-18`).
- Cron (UTC, úterý až sobota za předchozí obchodní den; svátky řeší kalendář burzy):
  ```
  35 1,5,9 * * 2-6 /opt/ats/deploy/forward.sh >> /var/log/ats-forward.log 2>&1
  ```
  1:35 UTC je po konci večerního obchodování v zimě i v létě: do objemu denního baru se
  počítají i večerní obchody a modely se učily na celých objemech. Další dva běhy jsou
  pojistka: po úspěšném prvním nemají co dělat, po neúspěšném (výpadek sítě, chybějící bar)
  zapíšou záznam ještě před otevřením, jinak by zrcadlo den vynechalo.
- Kontrola zvenku: GitHub každý obchodní den ověří záznamy v repozitáři ats-forward
  (`check.py`, po ranním běhu a po zrcadle) a při problému založí issue. Pozná i to, že
  server neběží.
- Vynechané dny se při dalším běhu dopočítají postupně, každý jen z barů do svého data
  (`catch_up` v záznamu). Kontrola řetězce:
  `docker compose -f deploy/docker-compose.yml --profile forward run --rm forward
  python -m lab.forward verify --registry /forward/<zmrazení> --journal /forward/journal`.
- Shoda s backtestem: `docker compose -f deploy/docker-compose.yml run --rm --no-deps -T
  server python -m lab.forward compare --registry /forward/<zmrazení>
  --journal /forward/journal` spočítá zmrazené strategie nad celou dnešní historií
  a porovná s nimi každý záznam.

## Zrcadlo na paper účtu

Strategie gboost ze zmrazení se každý obchodní den před otevřením obchoduje na vlastním
paper účtu Alpaca (`python -m lab.mirror`, viz `server/lab/README.md`); záznamy jdou do
`mirror/` v repozitáři ats-forward vedle záznamů forward testu.

- Účet: samostatný paper účet Alpaca, prázdný, jen pro zrcadlo. Klíče do `deploy/.env`
  (`MIRROR_ALPACA_API_KEY`, `MIRROR_ALPACA_API_SECRET`), bez výpisu na obrazovku:
  ```bash
  cd /opt/ats/deploy && read -rsp 'Key ID: ' K && echo && read -rsp 'Secret: ' S && echo \
    && printf '\nMIRROR_ALPACA_API_KEY=%s\nMIRROR_ALPACA_API_SECRET=%s\n' "$K" "$S" >> .env \
    && unset K S && chmod 600 .env
  ```
- Připnutý image (`MIRROR_IMAGE`, např. `ats-mirror:2026-12-24`, štítek image serveru
  z nasazení se zrcadlem): nasazení nové verze platformy pravidla zrcadla nezmění. Jediná
  změna během testu je druh příkazu od 24. 12. 2026 (důvod v `server/lab/README.md`).
- Kontrola účtu bez obchodování:
  `docker compose -f deploy/docker-compose.yml --profile mirror run --rm mirror
  python -m lab.mirror check --registry /forward/<zmrazení> --journal /forward/journal
  --mirror /forward/mirror`.
- Cron (UTC). Zrcadlo posílá příkazy nejpozději v 9:25 ET; 12:45 UTC je 7:45 ET
  v zimě a 8:45 ET v létě. Druhý běh je pojistka: po úspěšném prvním nedělá nic, po
  neúspěšném dokončí práci (už odeslané příkazy najde podle klientského ID):
  ```
  45 12 * * 1-5 /opt/ats/deploy/mirror.sh >> /var/log/ats-mirror.log 2>&1
  15 13 * * 1-5 /opt/ats/deploy/mirror.sh >> /var/log/ats-mirror.log 2>&1
  ```
- `forward.sh` a `mirror.sh` se střídají přes zámek `/run/lock/ats-forward.lock`
  (oba commitují do stejného klonu). Neúspěšný `git pull` běh nezastaví (záznamy se
  zapíšou do lokálního klonu) a commity, které nešly pushnout, odešle další běh, i když
  mezitím přibyl na GitHubu jiný commit (`pull --rebase`).
  `mirror.sh --dry-run` naplánuje příkazy a nic nepošle ani nezapíše.

## Vyhodnocení forward testu

Výnosy zmrazených strategií od začátku testu a rozklad rozdílu mezi záznamy a paper účtem
(`python -m lab.evaluation`, viz `server/lab/README.md`). Běží v aktuálním image serveru,
jen čte a dá se spustit kdykoli; den se počítá, jakmile je jeho bar konečný (45 min po
zavření):

```bash
docker compose -f /opt/ats/deploy/docker-compose.yml run --rm --no-deps -T server \
  python -m lab.evaluation --registry /forward/frozen/2026-12-18 \
  --journal /forward/journal --mirror /forward/mirror
```

## Walk-forward

Vyhodnocení walk-forward k diplomové práci (`python -m lab.walkforward` a pak
`python -m lab.stats`, viz `server/lab/README.md`) běží v aktuálním image serveru
s nice 10, po `deploy.sh`. Výsledky (zpráva, denní výnosy, statistické testy) jdou do
`walkforward/` v repozitáři ats-forward a commitují se pod stejným zámkem jako forward
test a zrcadlo:

```bash
nohup /opt/ats/deploy/walkforward.sh 2026-12-18 >> /var/log/ats-walkforward.log 2>&1 &
```

- Další argumenty jdou do `lab.walkforward`, např. `--families logreg gboost` pro rychlou
  kontrolu; taková zpráva zůstane v lab cache a necommituje se.
- Fity se ukládají do lab cache (`.lab_cache/walkforward/fits`): přerušený běh pokračuje,
  plný běh po rychlé kontrole fituje jen to, co přibylo. Plná mřížka se sítí trvá na VPS
  řádově 1,5–2 hodiny (sítě v každém foldu), logistická regrese a boosting minuty.
- Výsledky se nikdy nepřepisují: druhý plný běh téhož dne skončí, než cokoli fituje.
- Poradce strategie v platformě (stránka Advisor, `GET/POST /api/advisor`) čte nejnovější
  plnou zprávu z `walkforward/`: repozitář ats-forward je v kontejneru API připojený jen pro
  čtení (`/forward`, `SELECTION_DIR=/forward/walkforward`). Nová zpráva platí hned, bez
  nasazení.
