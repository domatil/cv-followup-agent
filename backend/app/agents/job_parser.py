from pathlib import Path

from ..schemas.job import JobParsed
from . import fixtures, llm
from .tracing import observe

PROMPT = (Path(__file__).parent / "prompts" / "job_parser.md").read_text(encoding="utf-8")


@observe(name="job_parser")
def parse_job(text: str) -> JobParsed:
    """Grok Build fixture only for the exact demo posting, then the AI API (if configured), then rules."""
    if fixtures.job_fixture_matches(text):
        return llm.structured(
            name="job_parser",
            system=PROMPT,
            user=f"Job posting:\n\n{text}",
            schema=JobParsed,
            mock=lambda: JobParsed.model_validate(fixtures.load("job_parsed")),
        )
    from . import llm_api
    from .rule_job import parse_job_text

    parsed = llm_api.structured(PROMPT, f"Job posting:\n\n{text}", JobParsed) if llm_api.enabled() else None
    return parsed or parse_job_text(text)
