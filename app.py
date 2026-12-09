from html import escape

import streamlit as st

from coach_model import CoachError
from interview import Interview


st.set_page_config(page_title="Interview practice", page_icon="🎙️", layout="centered")
st.html("""
<style>
  h1, h2 { font-family: Georgia, 'Times New Roman', serif !important; font-weight: 500 !important; }
  h1 { letter-spacing: -.04em; }
  .skill-track { display: grid; grid-template-columns: repeat(3, minmax(0,1fr));
    gap: .7rem; padding: 0; margin: 0 0 1.3rem; list-style: none; }
  .skill-track li { border-top: 3px solid #c8cedf; padding-top: .45rem; margin: 0;
    font-size: .88rem; overflow-wrap: anywhere; color: #495572; }
  .skill-track li[aria-current=step] { border-color: #3149a3; color: #263984; font-weight: 650; }
  .spoken { white-space: pre-wrap; overflow-wrap: anywhere; }
  .evidence { padding: .5rem 1rem; margin: .25rem 0 1rem; border-left: 3px solid #7187d3;
    font-family: Georgia,serif; font-size: 1.15rem; }
</style>
""")


def reset():
    st.session_state.clear()


def run_step(action, *args, label="Reading your answers…"):
    try:
        with st.spinner(label):
            action(*args)
        st.session_state.pop("problem", None)
    except CoachError as exc:
        st.session_state.problem = str(exc)
    st.rerun()


def paragraph(text, css_class="spoken"):
    st.html(f'<p class="{css_class}">{escape(text)}</p>')


def transcript(turns):
    with st.expander(f"Transcript ({len(turns)})"):
        if not turns:
            st.caption("Your submitted answers will appear here.")
        for i, turn in enumerate(turns, 1):
            if i > 1:
                st.divider()
            st.caption(f"{i} · {turn['skill']}" + (" · Follow-up" if turn["follow_up"] else ""))
            paragraph(turn["question"])
            paragraph(turn["answer"])


if "interview" not in st.session_state:
    st.session_state.interview = Interview()
interview = st.session_state.interview
snapshot = interview.snapshot()
state = snapshot.values

st.title("Interview practice")
if "problem" in st.session_state:
    st.error(st.session_state.problem)

if not state:
    st.write("Paste a job description to practise three skills for the role. "
             "Answer one question at a time, then review feedback drawn from your answers.")
    with st.form("start"):
        description = st.text_area("Job description", height=220, placeholder="Paste the role and responsibilities here…")
        if st.form_submit_button("Start interview", type="primary"):
            run_step(interview.start, description, label="Preparing your interview…")
    st.stop()

if "topics" not in state:
    st.text_area("Job description", value=state["description"], height=220, disabled=True)
    if st.button("Retry start", type="primary"):
        run_step(interview.retry, label="Preparing your interview…")
elif "report" in state:
    report = state["report"]
    st.caption(f"3 topics completed · {len(state['transcript'])} answers")
    st.header("Your feedback")
    st.subheader("Strength")
    paragraph(report["strength"])
    paragraph(report["quote"], "spoken evidence")
    st.subheader("One improvement")
    paragraph(report["improvement"])
    st.subheader("Practise next")
    paragraph(report["practice_question"])
else:
    index = state["current_topic"]
    st.caption(f"Topic {index + 1} of 3" + (" · Follow-up" if state["follow_up_asked"] else ""))
    items = []
    for i, topic in enumerate(state["topics"]):
        current = ' aria-current="step"' if i == index else ""
        items.append(f'<li{current}>{escape(topic["skill"])}</li>')
    st.html('<ol class="skill-track" aria-label="Interview skills">' + "".join(items) + "</ol>")
    st.html(f'<h2>{escape(state["question"])}</h2>')
    if snapshot.interrupts:
        question_id = snapshot.interrupts[0].id
        with st.form(f"form-{question_id}"):
            answer = st.text_area("Your answer", key=f"draft-{question_id}", height=160)
            if st.form_submit_button("Submit answer", type="primary"):
                run_step(interview.submit, question_id, answer)
    else:
        # The answer is committed even if its review or the final report failed.
        st.text_area("Your answer", value=state["transcript"][-1]["answer"], height=160, disabled=True)
        if st.button("Retry", type="primary"):
            run_step(interview.retry)

if "topics" in state:
    transcript(state["transcript"])
st.button("Start new interview", on_click=reset)
