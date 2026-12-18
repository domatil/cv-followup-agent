"""Reload a candidate from precomputed fixtures (Grok Build writes the JSON)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from ..db import get_session
from ..models import Candidate
from ..services import pipeline

router = APIRouter()


@router.post("/candidates/{cid}/reload")
def reload_candidate(cid: int, s: Session = Depends(get_session)):
    if not s.get(Candidate, cid):
        raise HTTPException(404, "candidate not found")
    try:
        cand = pipeline.reload_candidate(s, cid)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return cand.model_dump()
