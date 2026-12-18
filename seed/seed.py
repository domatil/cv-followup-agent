"""Load the demo job and the 3 CVs into the database (parses + plans everything up front).

    python -m seed.seed            # keeps existing data, adds a new job
    python -m seed.seed --reset    # wipes data/app.db first
    python -m seed.seed --reset --minimal   # only the original job and 3 CVs, no demo desk
"""
import sys

from sqlmodel import Session

from backend.app.config import ROOT
from backend.app.db import engine, init_db
from backend.app.services import pipeline

SEED = ROOT / "seed"


def main(reset: bool = False, demo: bool = False) -> None:
    if reset:
        from sqlmodel import SQLModel

        from backend.app import models  # noqa: F401

        SQLModel.metadata.drop_all(engine)
    init_db()
    with Session(engine) as s:
        job = pipeline.create_job(s, (SEED / "job_posting.md").read_text(encoding="utf-8"))
        print(f"job {job.id}: {job.title}")
        for pdf in sorted((SEED / "cvs").glob("*.pdf")):
            cand = pipeline.add_candidate(s, job.id, pdf.read_bytes(), pdf.name)
            plan = pipeline.latest_plan(s, cand.id)
            print(f"  candidate {cand.id}: {cand.name} -> {cand.status}, {len(plan.plan_json['questions'])} questions")
        if demo:
            from . import demo as demo_desk

            people = demo_desk.load(s, job)
            print(f"demo desk: 2 more jobs, {len(people)} fictional candidates")
            done = pipeline.analyze_pending(s)
            print(f"intake agent: analysed {len(done['analysed'])}, document requests {len(done['documentsRequested'])}")


if __name__ == "__main__":
    main(reset="--reset" in sys.argv, demo="--minimal" not in sys.argv)
