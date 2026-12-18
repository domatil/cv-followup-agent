from pathlib import Path

from ..schemas.job import JobParsed
from . import fixtures, llm
from .tracing import observe

PROMPT = (Path(__file__).parent / "prompts" / "job_parser.md").read_text(encoding="utf-8")


def _mock() -> JobParsed:
    return JobParsed.model_validate(fixtures.load("job_parsed"))


@observe(name="job_parser")
def parse_job(text: str) -> JobParsed:
    return llm.structured(
        name="job_parser",
        system=PROMPT,
        user=f"Job posting:\n\n{text}",
        schema=JobParsed,
        mock=_mock,
    )
