"""Run the intake agent once: analyse every waiting application and prepare document requests.

    python -m tools.analyze_pending

Precomputed Grok Build analysis is used when it exists, otherwise the rule-based CV reader and
planner. No LLM API is called and nothing is decided.
"""
import json

from sqlmodel import Session

from backend.app.db import engine, init_db
from backend.app.services.pipeline import analyze_pending

if __name__ == "__main__":
    init_db()
    with Session(engine) as s:
        print(json.dumps(analyze_pending(s), ensure_ascii=False, indent=2))
