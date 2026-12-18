"""HR dashboard: candidates with status and fact-based filters. No scores, no ranking."""
from datetime import date

import streamlit as st

from api import STATUS_LABEL, get, post

st.set_page_config(page_title="Dashboard", layout="wide")
st.title("Candidates")
st.caption("Sorted by upload order. Filters only use facts from the CV and the call.")

jobs = get("/jobs")
if not jobs:
    st.info("No jobs yet.")
    st.stop()
default = next((i for i, j in enumerate(jobs) if j["id"] == st.session_state.get("job_id")), 0)
job = st.selectbox("Job", jobs, index=default, format_func=lambda j: f"#{j['id']} · {j['title']}")
cands = get(f"/jobs/{job['id']}/candidates")

f1, f2, f3, f4 = st.columns(4)
start_by = f1.date_input("Can start by", value=None, help="Uses the start date the candidate stated in the call")
german = f2.checkbox("Part of the call held in German")
diffs = f3.checkbox("Has differences to CV")
status = f4.multiselect("Status", list(STATUS_LABEL), format_func=STATUS_LABEL.get)


def keep(c: dict) -> bool:
    if start_by and not (c["earliest_start_date"] and date.fromisoformat(c["earliest_start_date"]) <= start_by):
        return False
    if german and not c["german_segment_in_call"]:
        return False
    if diffs and not c["has_cv_differences"]:
        return False
    if status and c["status"] not in status:
        return False
    return True


shown = [c for c in cands if keep(c)]
st.write(f"{len(shown)} of {len(cands)} candidates")

for c in shown:
    with st.container(border=True):
        a, b, c3, d, e = st.columns([2, 1.3, 1.3, 1.6, 1.6])
        a.markdown(f"**{c['name']}**  \n:gray[CV German: {c['cv_german_level'] or 'not stated'} · gaps in CV: {c['cv_gaps']}]")
        b.markdown(f":blue-badge[{STATUS_LABEL.get(c['status'], c['status'])}]")
        c3.markdown(f"Start: **{c['earliest_start_date'] or '-'}**")
        tags = []
        if c["german_segment_in_call"]:
            tags.append(":green-badge[German in call]")
        if c["has_cv_differences"]:
            tags.append(":orange-badge[Differs from CV]")
        d.markdown(" ".join(tags) or ":gray[-]")
        with e:
            st.page_link("pages/2_Candidate.py", label="Open", query_params={"id": c["id"]})
            if c["status"] in ("PLANNED", "CALL_SENT", "NO_ANSWER"):
                if st.button("Create call link", key=f"call{c['id']}"):
                    res = post(f"/candidates/{c['id']}/calls")
                    st.session_state[f"link{c['id']}"] = res["link"]
            if st.session_state.get(f"link{c['id']}"):
                st.code(st.session_state[f"link{c['id']}"], language=None)

if st.button("Refresh"):
    st.rerun()
