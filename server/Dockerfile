FROM python:3.11-slim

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

COPY . .

EXPOSE 8000

# Database migrations, then the API. PORT can be set by the host (default 8000).
# exec: uvicorn receives stop signals and shuts the scheduler down cleanly.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
