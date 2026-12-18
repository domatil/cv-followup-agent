"""Append-only activity log for the terminal UI."""
from sqlmodel import Session

from ..models import ActivityEventRow


def record_event(
    session: Session,
    candidate_id: int,
    event_type: str,
    payload: dict | None = None,
    *,
    actor_type: str = "system",
    actor_id: str = "system",
) -> ActivityEventRow:
    if actor_type not in {"human", "system", "agent"}:
        actor_type = "system"
    row = ActivityEventRow(
        candidate_id=candidate_id,
        actor_type=actor_type,
        actor_id=actor_id,
        event_type=event_type,
        payload=payload or {},
    )
    session.add(row)
    return row
