"""Candidate page: CV on the left, what the call clarified on the right. HR decides manually."""
import html

import streamlit as st

from api import API, REQ_STATUS, STATUS_LABEL, get, post

st.set_page_config(page_title="Candidate", layout="wide")

cid = st.query_params.get("id")
if not cid:
    jobs = get("/jobs")
    if not jobs:
        st.stop()
    cands = get(f"/jobs/{st.session_state.get('job_id', jobs[0]['id'])}/candidates")
    pick = st.selectbox("Candidate", cands, format_func=lambda c: c["name"])
    if not pick:
        st.stop()
    cid = pick["id"]

d = get(f"/candidates/{cid}")
cand, cv, profile, plan = d["candidate"], d["candidate"]["cv_json"] or {}, d["profile"], d["plan"]
job = d["job"]
last_call = d["calls"][0] if d["calls"] else None

head, status_col = st.columns([3, 1])
head.title(cand["name"])
head.caption(f"{job['title']} · {cand.get('email') or ''} · {cand.get('phone') or ''}")
status_col.markdown(f"### :blue-badge[{STATUS_LABEL.get(cand['status'], cand['status'])}]")


def quote_html(q: dict) -> str:
    return (f"<blockquote style='margin:4px 0;color:#444'>\u201c{html.escape(q['text'])}\u201d "
            f"<a href='#turn-{q['turn_id']}' target='_self' style='font-size:12px'>{q['turn_id']}</a></blockquote>")


left, right = st.columns(2, gap="large")

# ---------- left: CV ----------
with left:
    st.subheader("CV")
    st.link_button("Open PDF", f"{API}/candidates/{cid}/cv.pdf")
    for e in cv.get("experience", []):
        st.markdown(f"**{e['role']}**, {e['company']}  \n:gray[{e['start'] or '?'} to {e['end'] or '?'}]  \n{e['description']}")
    for g in cv.get("gaps", []):
        st.markdown(f":orange-badge[Gap] {g['start']} to {g['end']} ({g['months']} months)")
    st.markdown("**Education**")
    for ed in cv.get("education", []):
        st.markdown(f"- {ed['degree']} {ed.get('field') or ''}, {ed['institution']} ({ed['start'] or '?'} to {ed['end'] or '?'})")
    st.markdown("**Languages:** " + ", ".join(f"{l['language']} {l.get('stated_level') or ''}" for l in cv.get("languages", [])))
    st.markdown("**Skills:** " + ", ".join(s["name"] for s in cv.get("skills", [])))
    if cv.get("vague_claims"):
        st.markdown("**Unclear in CV**")
        for v in cv["vague_claims"]:
            st.markdown(f"- \u201c{v['text']}\u201d :gray[{v['why_unclear']}]")
    for i in cv.get("inconsistencies", []):
        st.markdown(f":orange-badge[CV inconsistency] {i['description']}")
    with st.expander("CV text"):
        st.text(d["cv_text"])

# ---------- right: clarified ----------
with right:
    st.subheader("Clarified in the call")
    if not profile:
        if cand["status"] in ("COMPLETED", "IN_CALL"):
            st.info("Call finished, profile is being built…")
            if st.button("Refresh"):
                st.rerun()
        else:
            st.info("No call yet. Create a call link on the dashboard.")
            if plan:
                st.markdown("**Planned questions**")
                for q in plan["questions"] + plan["logistics_questions"]:
                    st.markdown(f"- **{q['id']}** {q['question']}")
    else:
        lg = profile["logistics"]
        seg = lg.get("language_segment") or {}
        st.markdown(
            f"**Earliest start:** {lg.get('earliest_start_text') or '-'}"
            f"{' (' + lg['earliest_start_date'] + ')' if lg.get('earliest_start_date') else ''}  \n"
            f"**Hours:** {lg.get('hours_per_week') or '-'} · **Work format:** {lg.get('work_format_note') or '-'}  \n"
            f"**Languages used in call:** {', '.join(lg.get('languages_used_in_call', [])) or '-'}"
            + (f" · {seg['questions_answered']} question(s) answered in {seg['language'].upper()}" if seg.get("took_place") else "")
        )
        if profile["differences_from_cv"]:
            st.markdown("#### Differences to CV")
            for diff in profile["differences_from_cv"]:
                with st.container(border=True):
                    st.markdown(f"**{diff['topic']}**  \nCV: {diff['cv_says']}  \nIn call: {diff['candidate_said']}")
                    st.markdown("".join(quote_html(q) for q in diff["quotes"]), unsafe_allow_html=True)
        if profile["gaps_clarified"]:
            st.markdown("#### Gaps")
            for g in profile["gaps_clarified"]:
                st.markdown(f"**{g['gap_id']}** {g['explanation']}")
                st.markdown("".join(quote_html(q) for q in g["quotes"]), unsafe_allow_html=True)

        st.markdown("#### Requirements")
        req_type = {r["id"]: r["type"] for r in job["requirements"]}
        for r in profile["requirements"]:
            label, color = REQ_STATUS[r["status"]]
            with st.container(border=True):
                st.markdown(f":{color}-badge[{label}] :gray-badge[{req_type.get(r['requirement_id'], '')}] "
                            f"**{r['requirement_id']}** {r['requirement_text']}")
                for f in r["facts"]:
                    st.markdown(f"- {f}")
                if r["quotes"]:
                    st.markdown("".join(quote_html(q) for q in r["quotes"]), unsafe_allow_html=True)
                for ve in r.get("visual_evidence", []):
                    st.markdown(f"🖥️ **Shown on screen:** {ve['description']}")
                    if ve.get("snapshot_url"):
                        st.image(f"{API}{ve['snapshot_url']}", width=420)
                if r.get("cv_note"):
                    st.caption(f"CV: {r['cv_note']}")
        if profile["open_points"]:
            st.markdown("#### Open points for HR")
            for p in profile["open_points"]:
                st.markdown(f"- {p}")

        rep = d.get("guardrail_report") or {}
        if rep.get("dropped_quotes") or rep.get("evaluative_language"):
            with st.expander("Guardrail report"):
                st.json(rep)
        if d.get("profile_trace_url"):
            st.link_button("Langfuse trace: profile", d["profile_trace_url"])
        if last_call and last_call.get("langfuse_trace_url"):
            st.link_button("Langfuse trace: call", last_call["langfuse_trace_url"])

    # ---------- HR decision (manual only) ----------
    st.divider()
    st.markdown("#### HR decision")
    st.caption("Manual decision by HR. The assistant does not recommend or decide.")
    for dec in d["decisions"]:
        st.markdown(f"- **{dec['action']}** by {dec['decided_by']} {('· ' + dec['note']) if dec.get('note') else ''}")
    if cand["status"] == "PROFILE_READY":
        note = st.text_input("Note (optional)")
        b1, b2 = st.columns(2)
        if b1.button("Invite", type="primary", use_container_width=True):
            post(f"/candidates/{cid}/decision", data={"action": "invite", "note": note})
            st.rerun()
        if b2.button("Reject", use_container_width=True):
            post(f"/candidates/{cid}/decision", data={"action": "reject", "note": note})
            st.rerun()

# ---------- transcript ----------
if last_call and last_call.get("transcript_json"):
    st.divider()
    dur = last_call.get("duration_s")
    st.subheader(f"Transcript{f' · {int(dur // 60)}:{int(dur % 60):02d} min' if dur else ''}")
    rows = []
    for t in last_call["transcript_json"]:
        who = "AI assistant" if t["speaker"] == "agent" else cand["name"].split(" ")[0]
        bg = "#eef2ff" if t["speaker"] == "agent" else "#f4f4f4"
        rows.append(
            f"<div id='turn-{t['turn_id']}' style='background:{bg};padding:8px 12px;border-radius:8px;margin:6px 0'>"
            f"<span style='font-size:12px;color:#666'>{t['turn_id']} · {who} · {t.get('lang') or ''}</span><br>"
            f"{html.escape(t['text'])}</div>"
        )
    st.markdown("".join(rows), unsafe_allow_html=True)
