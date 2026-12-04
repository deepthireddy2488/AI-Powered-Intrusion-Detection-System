
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.dependencies import get_db
from app.repositories.analysis_session_repository import (
    complete_analysis_session,
    create_analysis_session,
    get_session_by_id,
    get_sessions_by_user,
)
from app.services.live_capture import process_received_flow


router = APIRouter(prefix="/live-capture", tags=["Live Capture"])


class FlowIngestRequest(BaseModel):
    session_id: str
    source_ip: str
    source_port: int = Field(ge=0, le=65535)
    destination_ip: str
    destination_port: int = Field(ge=0, le=65535)
    protocol: str
    packet_count: int = Field(ge=1)
    features: Dict[str, float]


@router.post("/start")
def start_live_capture(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    # Reuse an existing unfinished LIVE session if one exists.
    sessions = get_sessions_by_user(db, current_user.id)

    for session in sessions:
        if session.source_type == "LIVE" and session.completed_at is None:
            return {
                "message": "Live monitoring session is already active.",
                "session_id": session.session_id,
                "status": "running",
            }

    # Create a new session. Packet capture happens on the user's computer,
    # not on the Render server.
    session = create_analysis_session(
        db=db,
        user_id=current_user.id,
        source_type="LIVE",
        name="Live Monitoring",
    )

    return {
        "message": "Live monitoring session created successfully.",
        "session_id": session.session_id,
        "status": "running",
    }


@router.post("/ingest")
def ingest_live_flow(
    payload: FlowIngestRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    # Validate that this session belongs to the logged-in user.
    session = get_session_by_id(
        db=db,
        user_id=current_user.id,
        session_id=payload.session_id,
    )

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Live monitoring session not found.",
        )

    if session.source_type != "LIVE":
        raise HTTPException(
            status_code=400,
            detail="The supplied session is not a LIVE session.",
        )

    if session.completed_at is not None:
        raise HTTPException(
            status_code=409,
            detail="This live monitoring session has already stopped.",
        )

    if len(payload.features) != 78:
        raise HTTPException(
            status_code=422,
            detail=f"Expected 78 features, received {len(payload.features)}.",
        )

    try:
        result = process_received_flow(
            features=payload.features,
            source_ip=payload.source_ip,
            source_port=payload.source_port,
            destination_ip=payload.destination_ip,
            destination_port=payload.destination_port,
            protocol=payload.protocol,
            packet_count=payload.packet_count,
            user_id=current_user.id,
            session_id=payload.session_id,
        )

        return result

    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.post("/stop")
def stop_live_capture(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    sessions = get_sessions_by_user(db, current_user.id)

    active_session = next(
        (
            session
            for session in sessions
            if session.source_type == "LIVE"
            and session.completed_at is None
        ),
        None,
    )

    if active_session is None:
        return {
            "message": "No active live monitoring session.",
            "status": "stopped",
            "session_id": None,
        }

    complete_analysis_session(
        db=db,
        session_id=active_session.session_id,
        user_id=current_user.id,
    )

    return {
        "message": "Live monitoring session stopped successfully.",
        "status": "stopped",
        "session_id": active_session.session_id,
    }


@router.get("/status")
def get_live_capture_status(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    sessions = get_sessions_by_user(db, current_user.id)

    active_session = next(
        (
            session
            for session in sessions
            if session.source_type == "LIVE"
            and session.completed_at is None
        ),
        None,
    )

    if active_session is not None:
        return {
            "status": "running",
            "message": "Live monitoring session is active.",
            "session_id": active_session.session_id,
        }

    latest_session = next(
        (
            session
            for session in sessions
            if session.source_type == "LIVE"
        ),
        None,
    )

    return {
        "status": "stopped",
        "message": "No active live monitoring session.",
        "session_id": (
            latest_session.session_id
            if latest_session is not None
            else None
        ),
    }
