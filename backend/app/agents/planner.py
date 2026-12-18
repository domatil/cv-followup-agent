from pathlib import Path

from ..schemas.cv import CVProfile
from ..schemas.job import JobParsed
from ..schemas.plan import InterviewPlan, PlannerOutput
from . import fixtures, guardrails, llm
from .tracing import observe

PROMPT = (Path(__file__).parent / "prompts" / "planner.md").read_text(encoding="utf-8")


def opening_line(company: str) -> str:
    return (f"Hello, I'm an AI assistant from {company}. I'd like to clarify a few details from your CV, "
            "it will take about 5 minutes.")


CONSENT = ("This call is recorded and transcribed for our HR team. If you choose to share your screen, we save a "
           "screenshot of it. I don't make any decisions, people in our HR team do. Is that okay for you?")

CLOSING = ("Thank you, that was everything. Our HR team will look at your CV together with this conversation and get "
           "back to you. Have a nice day!")


@observe(name="planner")
def plan_interview(job: JobParsed, cv: CVProfile, company: str) -> InterviewPlan:
    def mock() -> PlannerOutput:
        key = fixtures.slugify(cv.candidate.full_name)
        data = fixtures.load("plan", key)
        if not data:
            raise RuntimeError(f"Needs preprocessing: python -m tools.agent_task plan {key}")
        return PlannerOutput.model_validate(data)

    user = (
        f"Job requirements:\n{job.model_dump_json(indent=1)}\n\n"
        f"CV profile:\n{cv.model_dump_json(indent=1)}"
    )
    out = llm.structured(name="planner", system=PROMPT, user=user, schema=PlannerOutput, mock=mock,
                         temperature=0.3)
    plan = InterviewPlan(**out.model_dump(), opening=opening_line(company), consent_question=CONSENT,
                         closing=CLOSING)
    return guardrails.filter_plan(plan)
