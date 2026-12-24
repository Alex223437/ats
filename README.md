# ATS – Automatizovaný Obchodní Systém

Tento projekt je moderní webová aplikace pro správu automatizovaných obchodních strategií. Umožňuje uživatelům:

- vytvářet a testovat vlastní strategie,
- používat modely umělé inteligence pro predikci pohybů na trhu,
- vizualizovat výsledky a statistiky v přehledném rozhraní,
- napojit se na brokerskou platformu a provádět reálné obchody.

## Požadavky

- [Docker](https://www.docker.com/) s pluginem Compose
- [Node.js](https://nodejs.org/) 20 nebo novější
- pro ceny akcií bezplatný paper účet [Alpaca](https://alpaca.markets/) (klíč a tajemství)

## Lokální spuštění

### 1. Backend (FastAPI + PostgreSQL)

```bash
cd server
cp .env.example .env        # vyplnit SECRET_KEY (openssl rand -hex 32) a klíče Alpaca
docker compose up --build
```

První sestavení stahuje TensorFlow a trvá několik minut. Databáze se při startu sama vytvoří
a převede na aktuální schéma. API běží na `http://localhost:8000`, dokumentace na
`http://localhost:8000/docs`.

### 2. Frontend (React)

```bash
cd ats-client
npm install
npm run dev
```

Aplikace běží na `http://localhost:5173`, česky nebo anglicky podle prohlížeče a volby v nastavení
(jak se texty překládají, popisuje `ats-client/README.md`). Po registraci připojte v nastavení
vlastní paper účet Alpaca, na něm strategie obchodují s virtuálními penězi.

### Testy

```bash
cd server
pip install -r requirements-dev.txt && pytest
```

Bez balíčků celé platformy se část testů přeskočí; všechny běží v CI s přesnými verzemi
z `requirements.lock`.

## Struktura projektu

```
.
├── ats-client/       # frontend (React, česky a anglicky)
├── deploy/           # produkční nasazení, forward test a zrcadlo (deploy/README.md)
└── server/           # backend (FastAPI, PostgreSQL, TensorFlow, Docker)
    └── lab/          # metodika diplomové práce: backtest, ladění, statistika (lab/README.md)
```

## Poznámky

- Model umělé inteligence je trénován pomocí TensorFlow (LSTM + CNN).
- Backend i frontend jsou rozdělené do samostatných komponent (modulární architektura).
- Produkční nasazení (Docker, nginx, aktualizace, pravidelné úlohy) popisuje `deploy/README.md`.

---

### Autor

Aliaksei Sidoryk – bakalářská práce (2025), na kterou navazuje diplomová práce  
Univerzita Tomáše Bati ve Zlíně
