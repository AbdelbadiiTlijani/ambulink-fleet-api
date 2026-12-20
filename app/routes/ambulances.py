import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Ambulance
from app.schemas import (
    AMBULANCE_ID_PATTERN,
    AmbulanceCreate,
    AmbulanceList,
    AmbulanceRead,
    AmbulanceStatus,
    LocationUpdate,
)

logger = logging.getLogger("ambulink.ambulances")

router = APIRouter(prefix="/ambulances", tags=["ambulances"])

SessionDep = Annotated[Session, Depends(get_session)]
AmbulanceId = Annotated[str, Path(pattern=AMBULANCE_ID_PATTERN, examples=["AMB-0001"])]

NOT_FOUND = {404: {"description": "Ambulance not found"}}


def _not_found(ambulance_id: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Ambulance {ambulance_id} not found")


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=AmbulanceRead,
    responses={409: {"description": "Ambulance already registered"}},
    summary="Register a fictional ambulance",
)
def register_ambulance(payload: AmbulanceCreate, session: SessionDep) -> Ambulance:
    ambulance = Ambulance(id=payload.id, status=payload.status.value)
    session.add(ambulance)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Ambulance {payload.id} already exists"
        ) from None
    logger.info("ambulance_registered", extra={"ambulance_id": ambulance.id})
    return ambulance


@router.get("", response_model=AmbulanceList, summary="List ambulances")
def list_ambulances(
    session: SessionDep,
    status_filter: Annotated[AmbulanceStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AmbulanceList:
    query = select(Ambulance)
    count_query = select(func.count()).select_from(Ambulance)
    if status_filter is not None:
        query = query.where(Ambulance.status == status_filter.value)
        count_query = count_query.where(Ambulance.status == status_filter.value)

    total = session.scalar(count_query) or 0
    items = session.scalars(query.order_by(Ambulance.id).limit(limit).offset(offset)).all()
    return AmbulanceList(
        items=[AmbulanceRead.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{ambulance_id}",
    response_model=AmbulanceRead,
    responses=NOT_FOUND,
    summary="Get one ambulance",
)
def get_ambulance(ambulance_id: AmbulanceId, session: SessionDep) -> Ambulance:
    ambulance = session.get(Ambulance, ambulance_id)
    if ambulance is None:
        raise _not_found(ambulance_id)
    return ambulance


@router.patch(
    "/{ambulance_id}/location",
    response_model=AmbulanceRead,
    responses=NOT_FOUND,
    summary="Update GPS position (and optionally status)",
)
def update_location(
    ambulance_id: AmbulanceId, payload: LocationUpdate, session: SessionDep
) -> Ambulance:
    # Mise à jour GPS en une seule requête SQL pour réduire la latence
    now = datetime.now(UTC)
    values: dict[str, object] = {
        "latitude": payload.latitude,
        "longitude": payload.longitude,
        "position_updated_at": now,
        "updated_at": now,
    }
    if payload.status is not None:
        values["status"] = payload.status.value

    ambulance = session.scalars(
        update(Ambulance).where(Ambulance.id == ambulance_id).values(**values).returning(Ambulance)
    ).one_or_none()
    if ambulance is None:
        session.rollback()
        raise _not_found(ambulance_id)
    session.commit()
    return ambulance
