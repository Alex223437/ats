# Nasazení na VPS (`ats.olrosa.com`)

Platforma běží na vlastním VPS (Ubuntu 22.04, nginx spravovaný přes aaPanel, Docker).

```
internet ──HTTPS──> nginx (hostitel)
                     ├── /        statický frontend  /www/wwwroot/ats.olrosa.com
                     └── /api/ ─> 127.0.0.1:8090  FastAPI (Docker)
                                    └── PostgreSQL (Docker, bez publikovaného portu)
```

- Frontend i API sdílejí jeden origin, takže není potřeba CORS a autentizační
  cookie může mít `SameSite=Lax`.
- Databáze ani API nejsou z internetu dostupné přímo; API naslouchá jen na localhostu.
- Plánovač strategií běží v jediném kontejneru API (viz `scheduler.py`).

## Soubory

| Soubor | Účel |
| --- | --- |
| `docker-compose.yml` | PostgreSQL + API (image ze `server/Dockerfile`) |
| `.env.example` | vzor konfigurace; skutečný `deploy/.env` je jen na serveru (`chmod 600`) |
| `nginx/ats.olrosa.com.conf` | virtuální host nginx (HTTPS, statika, proxy `/api/`) |
| `deploy.sh` | aktualizace: git pull, build a restart API, build frontendu |

## První nasazení

1. DNS: záznam `A ats.olrosa.com → IP serveru` (zóna olrosa.com je v LinkHost).
2. Kód a konfigurace:
   ```bash
   git clone https://github.com/Alex223437/ats.git /opt/ats
   cp /opt/ats/deploy/.env.example /opt/ats/deploy/.env && chmod 600 /opt/ats/deploy/.env
   # vyplnit hesla a klíče
   ```
3. nginx a certifikát: nejdřív jen blok `listen 80` z `nginx/ats.olrosa.com.conf`,
   `nginx -t && nginx -s reload`, potom
   `certbot certonly --webroot -w /www/wwwroot/ats.olrosa.com -d ats.olrosa.com --deploy-hook "nginx -s reload"`
   a nakonec celý soubor do `/www/server/panel/vhost/nginx/`.
4. `/opt/ats/deploy/deploy.sh`

## Aktualizace

```bash
/opt/ats/deploy/deploy.sh
```

Migrace databáze (Alembic) se spouštějí automaticky při startu kontejneru API.
Logy: `docker compose -f /opt/ats/deploy/docker-compose.yml logs -f server`.
