# The base image is pinned by digest: a floating tag rebuilt the whole dependency layer
# whenever Docker Hub updated it (unplanned 3 GB rebuilds, unreproducible images).
# Updating it is a commit like any other dependency change (deploy.sh then checks the
# disk space for a full rebuild).
FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # msgpack 1.0.3 (required by alpaca-trade-api) has no wheel for Python 3.11;
    # its pure-Python variant installs without a compiler.
    MSGPACK_PUREPYTHON=1

WORKDIR /app

# Dependencies first: this layer is rebuilt only when the lock file changes.
COPY requirements.lock .
RUN pip install -r requirements.lock

# Later additions in a thin layer of their own: the one above takes 3 GB and is shared with
# the pinned images of the forward test and the mirror.
COPY requirements-added.lock .
RUN pip install --no-deps -r requirements-added.lock

COPY . .

EXPOSE 8000

# Database migrations, then the API. PORT can be set by the host (default 8000).
# exec: uvicorn receives stop signals and shuts the scheduler down cleanly.
# --ws none: the API has no WebSocket endpoints, and the websockets 10.4 pinned by
#   alpaca-trade-api is too old for uvicorn's default WebSocket protocol (it crashes
#   at startup with "cannot import name 'ServerProtocol'").
# --root-path: public prefix of the API when nginx strips it (e.g. /ats/api), so that
#   Swagger UI loads the schema from the right address.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --ws none --root-path \"${ROOT_PATH:-}\" --proxy-headers --forwarded-allow-ips='*'"]
