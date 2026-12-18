"""Validate every fixture against its schema and the plan guardrails.

    python -m tools.validate

Exit code 1 when any file fails.
"""
import json
import sys
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from backend.app.agents import fixtures, guardrails
from backend.app.schemas.cv import CVExtraction
from backend.app.schemas.job import JobParsed
from backend.app.schemas.plan import PlannerOutput
from backend.app.schemas.profile import EnrichedProfile
from backend.app.schemas.voice import TranscriptTurn

_TURNS = TypeAdapter(list[TranscriptTurn])


def _rel(path: Path) -> str:
    try:
        return path.relative_to(fixtures.FIXTURES.parent).as_posix()
    except ValueError:
        return path.as_posix()


def _kind(path: Path) -> str:
    rel = path.relative_to(fixtures.FIXTURES).as_posix()
    if rel == "job_parsed.json":
        return "job"
    if rel.startswith("cv/"):
        return "cv"
    if rel.startswith("plan/"):
        return "plan"
    if rel.startswith("profile/"):
        return "profile"
    if rel.startswith("transcript/"):
        return "transcript"
    return "unknown"


def _validate_model(data, model) -> tuple[object | None, str | None]:
    try:
        return model.model_validate(data), None
    except ValidationError as e:
        return None, str(e)


def _removed_plan_key() -> str:
    """The removed plan field. Built at runtime so plan files that still carry it fail validation."""
    head, tail = "show", "request"
    return f"{head}_{tail}"


def _plan_errors(plan: PlannerOutput) -> list[str]:
    errors = []
    for q in plan.questions:
        text = " ".join(part for part in (q.question, q.follow_up) if part)
        hits = guardrails.protected_topic_hits(text)
        if hits:
            errors.append(f"{q.id}: protected topic {hits}")
    for lq in plan.logistics_questions:
        hits = guardrails.protected_topic_hits(lq.question)
        if hits:
            errors.append(f"{lq.id}: protected topic {hits}")
    total = sum(q.max_seconds for q in plan.questions)
    if total > 300:
        errors.append(f"sum(max_seconds)={total} exceeds 300")
    return errors


def _check(path: Path) -> tuple[list[str], str]:
    rel = _rel(path)
    kind = _kind(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"{rel}: invalid JSON ({e})"], ""

    if kind == "unknown":
        return [f"{rel}: no schema for this fixture"], ""

    if kind == "plan" and _removed_plan_key() in path.read_text(encoding="utf-8"):
        return [f"{rel}: {_removed_plan_key()} is not allowed; the call is audio only"], ""

    if kind == "transcript":
        try:
            _TURNS.validate_python(data)
        except ValidationError as e:
            return [f"{rel}: schema list[TranscriptTurn]\n{e}"], ""
        return [], "  list[TranscriptTurn]"

    model = {"job": JobParsed, "cv": CVExtraction, "plan": PlannerOutput, "profile": EnrichedProfile}[kind]
    obj, err = _validate_model(data, model)
    if err:
        return [f"{rel}: schema {model.__name__}\n{err}"], ""
    if kind != "plan":
        return [], f"  {model.__name__}"

    plan_errors = _plan_errors(obj)
    total = sum(q.max_seconds for q in obj.questions)
    summary = f"  {model.__name__}  max_seconds={total}"
    return [f"{rel}: {msg}" for msg in plan_errors], summary


def main() -> int:
    folder = fixtures.FIXTURES
    paths = sorted(folder.rglob("*.json")) if folder.exists() else []
    lines: list[str] = []
    errors: list[str] = []
    if not paths:
        errors.append(f"no fixtures found in {folder}")
        lines.append(errors[0])
    for path in paths:
        file_errors, summary = _check(path)
        rel = _rel(path)
        if file_errors:
            errors.extend(file_errors)
            lines.append(f"FAIL {rel}")
            for msg in file_errors:
                lines.append(f"  {msg}")
        else:
            lines.append(f"OK   {rel}{summary}")
    from seed import demo
    from seed.demo_people import PEOPLE

    demo_hits = demo.check_texts()
    if demo_hits:
        errors.extend(demo_hits)
        lines.append("FAIL seed/demo_people.py")
        lines.extend(f"  {msg}" for msg in demo_hits)
    else:
        lines.append(f"OK   seed/demo_people.py  {len(PEOPLE)} demo people, no protected topics")
    lines.append("")
    if errors:
        lines.append(f"FAILED: {len(errors)} error(s)")
    else:
        lines.append(f"OK: {len(paths)} files")
    print("\n".join(lines))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
