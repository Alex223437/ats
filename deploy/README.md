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

Migrace databáze (Alembic) se spouštějí automaticky při startu kontejneru API.

Před sestavením `deploy.sh` kontroluje volné místo. Změna závislostí
(`server/requirements.lock`, `server/Dockerfile`) znamená celý nový image vedle běžícího
(~5 GB s TensorFlow): skript smaže zastaralou cache sestavení a vyžaduje `MIN_FREE_GB`
(výchozí 6 GB). Změna jen v kódu přestaví poslední vrstvu a stačí 1 GB. Když místo
nestačí, skončí dřív, než cokoli změní na běžící verzi. Základní image je ve
`Dockerfile` připnutý digestem: plovoucí tag `python:3.11-slim` při každé aktualizaci na
Docker Hubu nečekaně přestavěl celou vrstvu závislostí (~3 GB), což kontrola místa
neviděla.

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
- Cron (UTC, po zavření trhu i v letním čase; svátky řeší kalendář burzy):
  ```
  35 22 * * 1-5 /opt/ats/deploy/forward.sh >> /var/log/ats-forward.log 2>&1
  ```
- Vynechané dny se při dalším běhu dopočítají postupně, každý jen z barů do svého data
  (`catch_up` v záznamu). Kontrola řetězce:
  `docker compose -f deploy/docker-compose.yml --profile forward run --rm forward
  python -m lab.forward verify --registry /forward/<zmrazení> --journal /forward/journal`.
