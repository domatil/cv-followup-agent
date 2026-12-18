"""Candidate status state machine."""
from enum import StrEnum


class Status(StrEnum):
    NEW = "NEW"
    PLANNED = "PLANNED"
    CALL_SENT = "CALL_SENT"
    IN_CALL = "IN_CALL"
    NO_ANSWER = "NO_ANSWER"
    COMPLETED = "COMPLETED"
    PROFILE_READY = "PROFILE_READY"
    HR_DECIDED = "HR_DECIDED"


MAX_RETRIES = 2

ALLOWED: dict[Status, set[Status]] = {
    Status.NEW: {Status.PLANNED},
    Status.PLANNED: {Status.PLANNED, Status.CALL_SENT},
    Status.CALL_SENT: {Status.CALL_SENT, Status.IN_CALL, Status.NO_ANSWER},
    Status.NO_ANSWER: {Status.CALL_SENT},
    Status.IN_CALL: {Status.IN_CALL, Status.COMPLETED, Status.CALL_SENT},
    Status.COMPLETED: {Status.PROFILE_READY, Status.CALL_SENT},
    Status.PROFILE_READY: {Status.PROFILE_READY, Status.HR_DECIDED, Status.CALL_SENT},
    Status.HR_DECIDED: {Status.HR_DECIDED},
}


class TransitionError(ValueError):
    pass


def check_transition(current: str, new: Status) -> Status:
    cur = Status(current)
    if new not in ALLOWED[cur]:
        raise TransitionError(f"Cannot move candidate from {cur} to {new}")
    return new
