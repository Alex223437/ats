# Nasazení na VPS

Platforma běží na vlastním VPS (Ubuntu 22.04, nginx spravovaný přes aaPanel, Docker).

Aplikace je zatím publikována pod cestou existujícího hostitele
**`https://demo.olrosa.com/ats/`**: zóna DNS olrosa.com je spravována jinde a vlastní
záznam pro `ats.olrosa.com` zatím nelze přidat. Přechod na vlastní doménu je jen změna
konfigurace (viz níže).

```
internet ──HTTPS──> nginx (hostitel demo.olrosa.com)
                     ├── /ats/       statický frontend  /www/wwwroot/ats
                     ├── /ats/api/ ─> 127.0.0.1:8090  FastAPI (Docker)
                     │                  └── PostgreSQL (Docker, bez publikovaného portu)
                     └── ostatní cesty: jiné aplikace hostitele (beze změny)
```

- Frontend i API sdílejí jeden origin, takže není potřeba CORS a autentizační
  cookie může mít `SameSite=Lax`; cookie je omezena na cestu `/ats/`.
- nginx před API odstraní prefix `/ats/api`; API ho zná (`ROOT_PATH`), aby Swagger UI
  na `/ats/api/docs` načetl schéma ze správné adresy.
- Databáze ani API nejsou z internetu dostupné přímo; API naslouchá jen na localhostu.
- Plánovač strategií běží v jediném kontejneru API (viz `scheduler.py`).

## Soubory

| Soubor | Účel |
| --- | --- |
| `docker-compose.yml` | PostgreSQL + API (image ze `server/Dockerfile`) |
| `.env.example` | vzor konfigurace; skutečný `deploy/.env` je jen na serveru (`chmod 600`) |
| `nginx/ats-demo.olrosa.com.conf` | lokace `/ats/` pro hostitele demo.olrosa.com (současný stav) |
| `nginx/ats.olrosa.com.conf` | samostatný virtuální host pro vlastní doménu (pozdější varianta) |
| `deploy.sh` | aktualizace: git pull, build a restart API, build frontendu |

Kde je aplikace publikována, určují dvě hodnoty v `deploy/.env`:

| | `BASE_PATH` | `PUBLIC_URL` |
| --- | --- | --- |
| pod cestou (nyní) | `/ats/` | `https://demo.olrosa.com/ats/` |
| vlastní doména | `/` | `https://ats.olrosa.com/` |

## První nasazení

1. Kód a konfigurace:
   ```bash
   git clone https://github.com/Alex223437/ats.git /opt/ats
   install -m 600 /opt/ats/deploy/.env.example /opt/ats/deploy/.env
   # vyplnit klíče; POSTGRES_PASSWORD a SECRET_KEY vygenerovat: openssl rand -hex 32
   ```
2. API a frontend: `/opt/ats/deploy/deploy.sh`
3. nginx (jednorázově):
   ```bash
   mkdir -p /www/server/panel/vhost/nginx/snippets
   cp /opt/ats/deploy/nginx/ats-demo.olrosa.com.conf /www/server/panel/vhost/nginx/snippets/ats.conf
   # do bloku 443 v /www/server/panel/vhost/nginx/demo.olrosa.com.conf přidat:
   #     include /www/server/panel/vhost/nginx/snippets/ats.conf;
   nginx -t && nginx -s reload
   ```
   Adresář `snippets/` nespadá pod `include .../vhost/nginx/*.conf` v `nginx.conf`.

## Přechod na vlastní doménu

1. DNS: záznam `A ats.olrosa.com → IP serveru`.
2. `deploy/.env`: `BASE_PATH=/`, `PUBLIC_URL=https://ats.olrosa.com/`.
3. nginx: nejdřív jen blok `listen 80` z `nginx/ats.olrosa.com.conf`, `nginx -t && nginx -s reload`,
   potom `certbot certonly --webroot -w /www/wwwroot/ats -d ats.olrosa.com --deploy-hook "nginx -s reload"`
   a nakonec celý soubor do `/www/server/panel/vhost/nginx/`.
4. `/opt/ats/deploy/deploy.sh`; z demo.olrosa.com odstranit řádek `include` se `snippets/ats.conf`.

## Aktualizace

```bash
/opt/ats/deploy/deploy.sh
```

Migrace databáze (Alembic) se spouštějí automaticky při startu kontejneru API.

Před sestavením `deploy.sh` kontroluje volné místo. Změna závislostí
(`server/requirements.lock`, `server/Dockerfile`) znamená celý nový image vedle běžícího
(~5 GB s TensorFlow): skript smaže zastaralou cache sestavení a vyžaduje `MIN_FREE_GB`
(výchozí 6 GB). Změna jen v kódu přestaví poslední vrstvu a stačí 1 GB. Když místo
nestačí, skončí dřív, než cokoli změní na běžící verzi.

Logy: `docker compose -f /opt/ats/deploy/docker-compose.yml logs -f server`.
