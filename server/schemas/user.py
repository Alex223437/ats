from pydantic import BaseModel, EmailStr
from datetime import datetime
from typing import Optional
from pydantic import field_validator

def check_password(password: str) -> str:
    """The rule for every password, the first one and a changed one."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if not any(c.isalpha() for c in password):
        raise ValueError("Password must contain letters")
    if not any(c.isdigit() for c in password):
        raise ValueError("Password must contain digits")
    return password


class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, v):
        return check_password(v)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True  


class UserSettingsUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None

    @field_validator("password")
    @classmethod
    def validate_password(cls, v):
        # Empty: the password stays as it is.
        return check_password(v) if v else v


class UserSettingsResponse(BaseModel):
    username: str
    email: EmailStr
    created_at: datetime


class UserBrokerSettingsUpdate(BaseModel):
    broker: str
    api_key: str
    api_secret: str
    base_url: str

class BrokerConnectionInfo(BaseModel):
    id: int
    broker: str
    is_connected: bool
    created_at: datetime

    class Config:
        from_attributes = True