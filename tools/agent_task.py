"""Print one self-contained task so a coding agent can write a fixture.

    python -m tools.agent_task job seed/job_posting.md
    python -m tools.agent_task cv seed/cvs/<name>.pdf
    python -m tools.agent_task plan <candidate_slug>

The app does not call an LLM. Grok Build reads this task and writes the JSON file.
"""
import json
import sys
from pathlib import Path

from backend.app.agents import fixtures
from backend.app.config import ROOT
from backend.app.schemas.cv import CVExtraction
from backend.app.schemas.job import JobParsed
from backend.app.schemas.plan import PlannerOutput
from backend.app.services.pdf import pdf_to_text

PROMPTS = ROOT / "backend" / "app" / "agents" / "prompts"

USAGE = """usage:
  python -m tools.agent_task job <job_posting_path>
  python -m tools.agent_task cv <cv.pdf>
  python -m tools.agent_task plan <candidate_slug>
"""


def _resolve(path: Path) -> Path:
    if path.is_file():
        return path
    alt = ROOT / path
    if alt.is_file():
        return alt
    return path


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8").rstrip()


def _schema(model: type) -> str:
    return json.dumps(model.model_json_schema(), indent=2, ensure_ascii=False)


def _render(title: str, output_path: str, prompt: str, input_text: str, schema: str) -> str:
    return (
        f"Task: {title}\n"
        "\n"
        "Write exactly one JSON file at the output path below. Do not call an API.\n"
        "Follow the system prompt. The JSON must validate against the JSON schema.\n"
        "Facts only. Do not score, rank, rate or recommend.\n"
        "\n"
        "===== OUTPUT PATH =====\n"
        f"{output_path}\n"
        "\n"
        "===== SYSTEM PROMPT =====\n"
        f"{prompt}\n"
        "\n"
        "===== INPUT =====\n"
        f"{input_text.rstrip()}\n"
        "\n"
        "===== JSON SCHEMA =====\n"
        f"{schema}\n"
    )


def _full_name(cv_text: str) -> str:
    for line in cv_text.splitlines():
        name = line.strip().lstrip("#").strip()
        if name:
            return name
    return ""


def job_task(path: Path) -> int:
    path = _resolve(path)
    if not path.is_file():
        print(f"Job posting not found: {path}", file=sys.stderr)
        return 1
    text = path.read_text(encoding="utf-8")
    task = _render(
        title="Write the job parser fixture.",
        output_path="fixtures/job_parsed.json",
        prompt=_prompt("job_parser.md"),
        input_text=f"Job posting ({path.name}):\n\n{text.rstrip()}",
        schema=_schema(JobParsed),
    )
    print(task)
    return 0


def cv_task(path: Path) -> int:
    path = _resolve(path)
    if not path.is_file():
        print(f"CV not found: {path}", file=sys.stderr)
        return 1
    try:
        text = pdf_to_text(path)
    except Exception as e:  # noqa: BLE001 - report the PDF error and stop
        print(f"Could not read CV text from {path}: {e}", file=sys.stderr)
        return 1
    name = _full_name(text)
    slug = fixtures.slugify(name)
    if not slug:
        print("Could not derive a slug from the CV full name (first non-empty line).", file=sys.stderr)
        return 1
    task = _render(
        title=(
            "Write the CV parser fixture. "
            f"The full name is the first line of the CV text: {name}. "
            f"slug = {slug}."
        ),
        output_path=f"fixtures/cv/{slug}.json",
        prompt=_prompt("cv_parser.md"),
        input_text=f"CV text:\n\n{text.rstrip()}",
        schema=_schema(CVExtraction),
    )
    print(task)
    return 0


def plan_task(slug_arg: str) -> int:
    slug = fixtures.slugify(slug_arg)
    if not slug:
        print("Candidate slug is empty.", file=sys.stderr)
        return 1
    job = fixtures.load("job_parsed")
    cv = fixtures.load("cv", slug)
    missing = []
    if not job:
        missing.append("fixtures/job_parsed.json")
    if not cv:
        missing.append(f"fixtures/cv/{slug}.json")
    if missing:
        print("Missing input: " + ", ".join(missing), file=sys.stderr)
        return 1
    job_json = json.dumps(job, indent=2, ensure_ascii=False)
    cv_json = json.dumps(cv, indent=2, ensure_ascii=False)
    input_text = (
        f"Job JSON (fixtures/job_parsed.json):\n{job_json}\n\n"
        f"CV JSON (fixtures/cv/{slug}.json):\n{cv_json}\n\n"
        "Also satisfy tools.validate: no protected-topic wording in any question "
        "and sum of max_seconds <= 300. The call is audio only. Do not ask the candidate to show work."
    )
    task = _render(
        title=f"Write the interview plan fixture for {slug}.",
        output_path=f"fixtures/plan/{slug}.json",
        prompt=_prompt("planner.md"),
        input_text=input_text,
        schema=_schema(PlannerOutput),
    )
    print(task)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if len(argv) != 3:
        print(USAGE, file=sys.stderr)
        return 2
    cmd, arg = argv[1], argv[2]
    if cmd == "job":
        return job_task(Path(arg))
    if cmd == "cv":
        return cv_task(Path(arg))
    if cmd == "plan":
        return plan_task(arg)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
