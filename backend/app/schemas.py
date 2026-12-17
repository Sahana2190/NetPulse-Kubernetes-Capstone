from datetime import datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DeviceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    host: str = Field(min_length=1, max_length=253)
    site: str = Field(default="Unassigned", max_length=120)
    vendor: str = Field(default="Cisco", max_length=80)
    snmp_port: int = Field(default=161, ge=1, le=65535)


class DeviceRead(DeviceCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    last_seen: datetime | None
    created_at: datetime


class MetricCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    value: float
    unit: str = Field(default="", max_length=32)
    collected_at: datetime | None = None


class DeviceStatusUpdate(BaseModel):
    status: Literal["online", "offline"]


class MetricRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    name: str
    value: float
    unit: str
    collected_at: datetime
