from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from models import User
from routes.auth import get_current_user
from services.advisor_service import AdvisorUnavailable, advise, info
from services.walkforward_service import overview

advisor_router = APIRouter(prefix="/advisor", tags=["Advisor"])
CurrentUser = Annotated[User, Depends(get_current_user)]


class AdviceRequest(BaseModel):
    """A preset risk profile, optionally changed, or a profile of its own."""

    preset: Literal["conservative", "balanced", "aggressive"] | None = None
    max_drawdown: float | None = Field(None, gt=0, lt=1)
    horizon_years: float | None = Field(None, gt=0, le=30)
    confidence: float | None = Field(None, ge=0.5, lt=1)
    max_volatility: float | None = Field(None, gt=0)


@advisor_router.get("")
def advisor_info(user: CurrentUser):
    """The walk-forward report the advisor works from, and the preset profiles."""
    try:
        return info()
    except AdvisorUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


@advisor_router.post("")
def advisor_advice(request: AdviceRequest, user: CurrentUser):
    """Allocations, horizon outcomes and the recommended strategy for a risk profile."""
    if request.preset is None and request.max_drawdown is None:
        raise HTTPException(status_code=422, detail="Give a preset or a maximum drawdown.")
    try:
        return advise(request.model_dump(exclude={"preset"}), preset=request.preset)
    except AdvisorUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@advisor_router.get("/evidence")
def advisor_evidence(user: CurrentUser):
    """The walk-forward evaluation the advice rests on: results, tests, yearly choices."""
    try:
        return overview()
    except AdvisorUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
