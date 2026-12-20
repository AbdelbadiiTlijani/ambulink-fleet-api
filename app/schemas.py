from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


AMBULANCE_ID_PATTERN = r"^AMB-[0-9]{4,6}$"


class AmbulanceStatus(StrEnum):
    AVAILABLE = "available"
    EN_ROUTE = "en_route"
    ON_SITE = "on_site"
    OUT_OF_SERVICE = "out_of_service"


class AmbulanceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=AMBULANCE_ID_PATTERN, examples=["AMB-0001"])
    status: AmbulanceStatus = AmbulanceStatus.AVAILABLE


class LocationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90, examples=[36.8065])
    longitude: float = Field(ge=-180, le=180, examples=[10.1815])
    status: AmbulanceStatus | None = Field(default=None, examples=["en_route"])


class AmbulanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: AmbulanceStatus
    latitude: float | None
    longitude: float | None
    position_updated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AmbulanceList(BaseModel):
    items: list[AmbulanceRead]
    total: int
    limit: int
    offset: int
