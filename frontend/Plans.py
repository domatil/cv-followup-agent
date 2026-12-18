"""Step 1: job + CV upload and the personalized interview plans."""
import streamlit as st

from api import CV_STATUS, STATUS_LABEL, get, post

st.set_page_config(page_title="CV Follow-Up Agent", layout="wide")
st.title("CV Follow-Up Agent")
st.caption("Clarifies facts from CVs in a short AI call. No scores, no rankings: every decision stays with HR.")

try:
    health = get("/health")
    st.sidebar.success(f"API ok · LLM {health['llm_mode']} · voice {health['voice_provider']}")
except Exception as e:  # noqa: BLE001
    st.error(f"Backend not reachable: {e}")
    st.stop()

jobs = get("/jobs")

with st.expander("Add a job posting", expanded=not jobs):
    tab_text, tab_url = st.tabs(["Paste text", "From URL"])
    with tab_text:
        text = st.text_area("Job posting", height=220)
        if st.button("Parse job", key="parse_text", type="primary", disabled=not text.strip()):
            with st.spinner("Parsing job posting…"):
                post("/jobs", json={"text": text})
            st.rerun()
    with tab_url:
        url = st.text_input("Job posting URL")
        if st.button("Fetch and parse", key="parse_url", disabled=not url.strip()):
            with st.spinner("Fetching and parsing…"):
                post("/jobs", json={"url": url})
            st.rerun()

if not jobs:
    st.info("Add a job posting to start, or run `python -m seed.seed` for demo data.")
    st.stop()

job = st.selectbox("Job", jobs, format_func=lambda j: f"#{j['id']} · {j['title']} · {j['company']}")
st.session_state["job_id"] = job["id"]
parsed = job["parsed_json"]
req_text = {r["id"]: r["text"] for r in parsed["requirements"]}

left, right = st.columns([1, 2])
with left:
    st.subheader("Requirements")
    for r in parsed["requirements"]:
        badge = ":violet-badge[must]" if r["type"] == "must" else ":gray-badge[nice]"
        st.markdown(f"{badge} **{r['id']}** {r['text']}")
    lg = parsed["logistics"]
    st.subheader("Logistics")
    st.markdown(
        f"- Start: {lg.get('start_date') or '-'}\n- Hours: {lg.get('hours_per_week') or '-'}\n"
        f"- Format: {lg.get('work_format') or '-'}\n- Location: {lg.get('location') or '-'}\n"
        f"- Languages: {', '.join(f'{l['language']} {l.get('level') or ''}' for l in lg.get('required_languages', []))}"
    )
    if job.get("langfuse_trace_url"):
        st.link_button("Langfuse trace", job["langfuse_trace_url"])

    st.subheader("Upload CVs")
    files = st.file_uploader("PDF CVs", type=["pdf"], accept_multiple_files=True)
    if st.button("Parse CVs and plan calls", type="primary", disabled=not files):
        for f in files:
            with st.spinner(f"{f.name}: parsing CV and planning questions…"):
                post(f"/jobs/{job['id']}/candidates", files={"file": (f.name, f.getvalue(), "application/pdf")})
        st.rerun()

with right:
    st.subheader("Personalized call plans")
    cands = get(f"/jobs/{job['id']}/candidates")
    if not cands:
        st.info("No candidates yet.")
    for c in cands:
        detail = get(f"/candidates/{c['id']}")
        plan = detail["plan"]
        cv = detail["candidate"]["cv_json"] or {}
        with st.container(border=True):
            h1, h2 = st.columns([3, 1])
            h1.markdown(f"### {c['name']}")
            h2.markdown(f":blue-badge[{STATUS_LABEL.get(c['status'], c['status'])}]")
            if not plan:
                st.write("No plan yet.")
                continue
            notes = []
            if cv.get("gaps"):
                notes += [f"Gap {g['start']} to {g['end']} ({g['months']} months)" for g in cv["gaps"]]
            notes += [f"Vague: \u201c{v['text']}\u201d" for v in cv.get("vague_claims", [])][:3]
            notes += [f"Inconsistency: {i['description']}" for i in cv.get("inconsistencies", [])]
            if notes:
                st.caption(" · ".join(notes))

            cov = " ".join(
                f":{CV_STATUS[x['cv_status']][1]}-badge[{x['requirement_id']} {CV_STATUS[x['cv_status']][0]}]"
                for x in plan["requirement_coverage"]
            )
            st.markdown(cov)
            lc = plan.get("language_check")
            for q in plan["questions"]:
                if lc and q["id"] == lc["switch_before_question_id"]:
                    st.markdown(f"🇦🇹 *Switch to {lc['language'].upper()}: {lc['transition_line']}*")
                ref = q.get("requirement_id") or q.get("source_ref") or ""
                why = f"{q['source'].replace('_', ' ')} {ref}".strip()
                st.markdown(f"**{q['id']}** {q['question']}  \n:gray[{why} · max {q['max_seconds']}s]")
                if q.get("show_request"):
                    st.markdown(f"🖥️ :blue[Show-and-tell (optional): {q['show_request']['prompt']}]")
            for lq in plan["logistics_questions"]:
                st.markdown(f"**{lq['id']}** {lq['question']}  \n:gray[logistics · {lq['topic']}]")
            if plan.get("removed_by_guardrail"):
                st.warning(f"Guardrail removed {len(plan['removed_by_guardrail'])} question(s) on protected topics.")
            st.page_link("pages/2_Candidate.py", label="Open candidate", query_params={"id": c["id"]})
