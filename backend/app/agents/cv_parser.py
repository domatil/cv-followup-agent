from pathlib import Path

from ..schemas.cv import CVExtraction, CVProfile
from ..services.dates import find_gaps
from . import fixtures, llm
from .tracing import observe

PROMPT = (Path(__file__).parent / "prompts" / "cv_parser.md").read_text(encoding="utf-8")


@observe(name="cv_parser")
def parse_cv(cv_text: str) -> CVProfile:
    key = fixtures.key_for_text("cv", cv_text)
    if not key:
        raise RuntimeError("Needs preprocessing: python -m tools.agent_task cv <path>")

    def mock() -> CVExtraction:
        return CVExtraction.model_validate(fixtures.load("cv", key))

    extraction = llm.structured(
        name="cv_parser",
        system=PROMPT,
        user=f"CV text:\n\n{cv_text}",
        schema=CVExtraction,
        mock=mock,
    )
    return CVProfile(**extraction.model_dump(), gaps=find_gaps(extraction))
