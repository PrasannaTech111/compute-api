"""
ORM models for the Compute API.

`Instance` represents a (simulated) virtual compute instance, similar in
spirit to a Linode / EC2 / Droplet resource: it has a region, a plan/size,
a status, and timestamps.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, Enum
from .database import Base


class InstanceStatus(str, enum.Enum):
    provisioning = "provisioning"
    running = "running"
    stopped = "stopped"
    deleted = "deleted"


def generate_uuid() -> str:
    return str(uuid.uuid4())


class Instance(Base):
    __tablename__ = "instances"

    id = Column(String, primary_key=True, default=generate_uuid)
    label = Column(String, nullable=False)
    region = Column(String, nullable=False)
    plan = Column(String, nullable=False)
    status = Column(Enum(InstanceStatus), default=InstanceStatus.provisioning, nullable=False)
    ip_address = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
