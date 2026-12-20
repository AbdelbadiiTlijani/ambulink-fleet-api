from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

STATUSES = ("available", "en_route", "on_site", "out_of_service")


def utcnow() -> datetime:
    return datetime.now(UTC)


class Ambulance(Base):
    """Fictional ambulance: an identifier, a status and its last known position."""

    __tablename__ = "ambulances"
    __table_args__ = (
        
        CheckConstraint(f"status IN {STATUSES}", name="ck_ambulances_status"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_ambulances_latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_ambulances_longitude"),
    )

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), index=True, default="available")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    position_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
