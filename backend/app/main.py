import logging

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlmodel import Session, select

from .api.admin import router as admin_router
from .api.livekit import router as livekit_router
from .api.terminal import router as terminal_router
from .config import ROOT, get_settings
from .db import get_session, init_db
from .db import engine as db_engine
from .models import Answer, Call, Candidate, Decision, Job
from .services import cv_update, pipeline
from .voice.base import get_provider
from .voice.session import CallEngine

logging.basicConfig(level=logging.INFO)
settings = get_settings()
app = FastAPI(title="CV Follow-Up Agent")
app.include_router(admin_router)
app.include_router(livekit_router)
app.include_router(terminal_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:4317", "http://localhost:4317"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
STATIC = ROOT / "backend" / "app" / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
def _startup() -> None:
    init_db()
    # Intake agent: analyse applications that were left waiting (e.g. uploaded while the server was down).
    try:
        from .services.pipeline import analyze_pending

        with Session(db_engine) as s:
            analyze_pending(s)
    except Exception:  # never block the API start
        logging.getLogger(__name__).exception("intake agent failed at startup")


@app.get("/health")
def health():
    return {"ok": True, "llm_mode": "precomputed" if settings.is_precomputed else settings.llm_mode,
            "voice_provider": settings.voice_provider}


# ---------- jobs ----------

class JobIn(BaseModel):
    text: str = ""
    url: str | None = None


@app.post("/jobs")
def create_job(body: JobIn, s: Session = Depends(get_session)):
    text = body.text
    if not text and body.url:
        from .services.web import fetch_text

        text = fetch_text(body.url)
    if not text.strip():
        raise HTTPException(400, "text or url required")
    return pipeline.create_job(s, text, body.url)


@app.get("/jobs")
def list_jobs(s: Session = Depends(get_session)):
    return s.exec(select(Job).order_by(Job.id.desc())).all()


@app.get("/jobs/{job_id}")
def get_job(job_id: int, s: Session = Depends(get_session)):
    job = s.get(Job, job_id)
    if not job:
        raise HTTPException(404)
    return job


# ---------- candidates ----------

@app.post("/jobs/{job_id}/candidates")
async def upload_cv(job_id: int, file: UploadFile = File(...), s: Session = Depends(get_session)):
    data = await file.read()
    try:
        cand = pipeline.add_candidate(s, job_id, data, file.filename or "cv.pdf")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    body = cand.model_dump()
    hint = pipeline.preprocessing_hint(cand)
    if hint:
        body["hint"] = hint
    return body


@app.get("/jobs/{job_id}/candidates")
def list_candidates(job_id: int, s: Session = Depends(get_session)):
    out = []
    for c in s.exec(select(Candidate).where(Candidate.job_id == job_id).order_by(Candidate.id)).all():
        prof = pipeline.latest_profile(s, c.id)
        out.append({
            "id": c.id, "name": c.name, "status": c.status, "retry_count": c.retry_count,
            "updated_at": c.updated_at, "hint": pipeline.preprocessing_hint(c),
            **pipeline.fact_flags(c, prof.profile_json if prof else None),
        })
    return out


@app.get("/candidates/{cid}")
def candidate_detail(cid: int, s: Session = Depends(get_session)):
    c = s.get(Candidate, cid)
    if not c:
        raise HTTPException(404)
    plan = pipeline.latest_plan(s, cid)
    prof = pipeline.latest_profile(s, cid)
    calls = s.exec(select(Call).where(Call.candidate_id == cid).order_by(Call.id.desc())).all()
    last_call = calls[0] if calls else None
    answers = s.exec(select(Answer).where(Answer.call_id == last_call.id)).all() if last_call else []
    decisions = s.exec(select(Decision).where(Decision.candidate_id == cid).order_by(Decision.id)).all()
    job = s.get(Job, c.job_id)
    return {
        "candidate": c.model_dump(exclude={"cv_text"}),
        "cv_text": c.cv_text,
        "job": job.parsed_json,
        "plan": plan.plan_json if plan else None,
        "calls": [
            {**k.model_dump(exclude={"token"}), "link": pipeline.call_link(k) if k.status != "ENDED" else None}
            for k in calls
        ],
        "answers": [a.model_dump() for a in answers],
        "profile": prof.profile_json if prof else None,
        "guardrail_report": prof.guardrail_report if prof else None,
        "profile_trace_url": prof.langfuse_trace_url if prof else None,
        "decisions": decisions,
        "flags": pipeline.fact_flags(c, prof.profile_json if prof else None),
        "hint": pipeline.preprocessing_hint(c),
    }


@app.get("/candidates/{cid}/cv.pdf")
def candidate_pdf(cid: int, s: Session = Depends(get_session)):
    c = s.get(Candidate, cid)
    if not c or not c.cv_pdf_path:
        raise HTTPException(404)
    return FileResponse(c.cv_pdf_path, media_type="application/pdf")


@app.get("/candidates/{cid}/cv_updated.pdf")
def candidate_cv_updated_pdf(cid: int, s: Session = Depends(get_session)):
    path = cv_update.updated_cv_path(cid)
    if not path.exists():
        raise HTTPException(404, "no updated CV yet")
    return FileResponse(path, media_type="application/pdf", filename=f"cv_updated_candidate{cid}.pdf")


@app.post("/candidates/{cid}/rebuild_cv")
def rebuild_cv(cid: int, s: Session = Depends(get_session)):
    call = s.exec(select(Call).where(Call.candidate_id == cid, Call.status == "ENDED").order_by(Call.id.desc())).first()
    if not call:
        raise HTTPException(400, "no finished call")
    try:
        path = cv_update.build_updated_cv(s, call.id)
    except cv_update.CvMismatch as e:
        raise HTTPException(409, str(e)) from e
    return {"ok": path is not None}


@app.post("/candidates/{cid}/replan")
def replan(cid: int, s: Session = Depends(get_session)):
    return pipeline.replan(s, cid)


@app.post("/candidates/{cid}/calls")
def create_call(cid: int, s: Session = Depends(get_session)):
    try:
        call = pipeline.create_call(s, cid)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"call_id": call.id, "link": pipeline.call_link(call)}


@app.post("/candidates/{cid}/no_answer")
def no_answer(cid: int, s: Session = Depends(get_session)):
    return pipeline.mark_no_answer(s, cid)


@app.post("/calls/{call_id}/rebuild_profile")
def rebuild_profile(call_id: int, s: Session = Depends(get_session)):
    return pipeline.build_profile_for_call(s, call_id)


@app.post("/candidates/{cid}/decision")
def decision(cid: int, action: str = Form(...), note: str | None = Form(None), s: Session = Depends(get_session)):
    try:
        return pipeline.decide(s, cid, action, note)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


# ---------- call page + websocket ----------

def _call_by_token(s: Session, token: str) -> Call:
    call = s.exec(select(Call).where(Call.token == token)).first()
    if not call:
        raise HTTPException(404, "call link not found")
    return call


@app.get("/call/{token}")
def call_page(token: str, s: Session = Depends(get_session)):
    _call_by_token(s, token)
    return FileResponse(STATIC / "call" / "index.html")


@app.get("/call/{token}/info")
def call_info(token: str, s: Session = Depends(get_session)):
    call = _call_by_token(s, token)
    cand = s.get(Candidate, call.candidate_id)
    job = s.get(Job, cand.job_id)
    provider = get_provider(call.provider)
    return {"company": job.company, "job_title": job.title, "candidate_first_name": cand.name.split(" ")[0],
            "candidate_name": cand.name,
            "status": call.status, "provider": provider.name, "audio": provider.audio}


@app.get("/call/{token}/cv.pdf")
def call_cv_pdf(token: str, s: Session = Depends(get_session)):
    """The candidate's own CV, shown on the call page next to the conversation."""
    call = _call_by_token(s, token)
    cand = s.get(Candidate, call.candidate_id)
    try:
        path = cv_update.verify_cv_file(cand)  # never show a CV that is not this candidate's
    except cv_update.CvMismatch as e:
        raise HTTPException(409, str(e)) from e
    return FileResponse(path, media_type="application/pdf", headers={"Cache-Control": "no-store"})


@app.get("/call/{token}/highlights")
def call_highlights(token: str, s: Session = Depends(get_session)):
    """All highlight events of this call. The call page uses them to check that the marked passage matches
    the question Percept-1 is actually asking, and corrects it if not."""
    call = _call_by_token(s, token)
    engine = CallEngine(call.id)
    return [engine.highlight_event(q.id) for q in engine.plan.questions]


@app.get("/call/{token}/cv_updated.pdf")
def call_cv_updated_pdf(token: str, s: Session = Depends(get_session)):
    """The CV with the additions from this call (bold, shaded). 404 until the call has ended."""
    call = _call_by_token(s, token)
    path = cv_update.updated_cv_path(call.candidate_id)
    if call.status != "ENDED" or not path.exists():
        raise HTTPException(404, "not ready")
    return FileResponse(path, media_type="application/pdf", headers={"Cache-Control": "no-store"})


@app.websocket("/ws/call/{token}")
async def call_ws(ws: WebSocket, token: str):
    await ws.accept()
    with Session(db_engine) as s:
        call = s.exec(select(Call).where(Call.token == token)).first()
        if not call or call.status == "ENDED":
            await ws.send_json({"type": "error", "message": "This call link is no longer valid."})
            await ws.close()
            return
        call_id, provider_name = call.id, call.provider
    engine = CallEngine(call_id)
    await get_provider(provider_name).run(ws, engine)
