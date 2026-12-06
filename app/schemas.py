"""
Pydantic schemas: request/response shapes for the API, kept separate
from the ORM models so the API contract can evolve independently of
how data is stored.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from .models import InstanceStatus

ALLOWED_REGIONS = {"ap-south-1", "us-east-1", "eu-west-1"}
ALLOWED_PLANS = {"nanode-1gb", "linode-2gb", "linode-4gb"}


class InstanceCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=64)
    region: str
    plan: str


class InstanceUpdate(BaseModel):
    label: Optional[str] = Field(None, min_length=1, max_length=64)
    status: Optional[InstanceStatus] = None


class InstanceOut(BaseModel):
    id: str
    label: str
    region: str
    plan: str
    status: InstanceStatus
    ip_address: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
