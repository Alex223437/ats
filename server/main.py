from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from database import engine
from routes.advisor import advisor_router
from routes.analytics import analytics_router
from routes.auth import auth_router
from routes.backtest import backtest_router
from routes.broker import broker_router
from routes.preferences import preferences_router
from routes.settings import settings_router
from routes.signal import signals_router
from routes.stock import stock_router
from routes.strategy import strategy_router
from routes.trades import trades_router
from routes.user import user_router
from routes.user_stock import user_stock_router
from scheduler import start_strategy_scheduler, stop_strategy_scheduler
from services.alpaca import BrokerError
from settings import CORS_ORIGINS, validate_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail at startup, not at the first login, on a missing or weak signing key.
    validate_settings()
    # Started here rather than at import time: importing main.py twice
    # (reloader, several workers) used to start duplicate schedulers.
    start_strategy_scheduler(engine)
    yield
    stop_strategy_scheduler()


app = FastAPI(lifespan=lifespan)

# Only needed when the frontend runs on another origin (e.g. the Vite dev server);
# in production nginx serves both from one origin and CORS_ORIGINS is empty.
if CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.exception_handler(BrokerError)
def broker_refused(request: Request, error: BrokerError) -> JSONResponse:
    """The broker's reason for the user instead of a server error."""
    status = 502 if error.status == 502 else 400
    return JSONResponse({"detail": str(error)}, status_code=status)


app.include_router(stock_router)
app.include_router(auth_router)
app.include_router(user_stock_router)
app.include_router(trades_router)
app.include_router(user_router)
app.include_router(strategy_router)
app.include_router(backtest_router)
app.include_router(signals_router)
app.include_router(analytics_router)
app.include_router(broker_router)
app.include_router(preferences_router)
app.include_router(settings_router)
app.include_router(advisor_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
