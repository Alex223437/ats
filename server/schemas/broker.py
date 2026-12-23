from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from services.alpaca import account_url

ApiKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class UserBrokerSettingsUpdate(BaseModel):
    broker: Literal["alpaca"] = "alpaca"
    api_key: ApiKey
    api_secret: ApiKey = Field(repr=False)
    base_url: Annotated[str, AfterValidator(account_url)]


class BrokerConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    broker: str
    base_url: str | None
    created_at: datetime
