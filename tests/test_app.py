from pathlib import Path

from streamlit.testing.v1 import AppTest

import interview
from coach_model import CoachError


def button(app, label):
    return next(button for button in app.button if button.label == label)


def test_submit_retry_finish_and_reset(monkeypatch, coach):
    monkeypatch.setattr(interview, "ClaudeCoach", lambda: coach)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=20).run()
    app.text_area[0].set_value("Design, test and ship reliable APIs.")
    button(app, "Start interview").click().run()
    assert "Topic 1 of 3" in app.caption[0].value
    button(app, "Submit answer").click().run()
    assert "Enter an answer" in app.error[0].value
    review = coach.review

    def outage(*args):
        raise CoachError("Could not reach Anthropic. Check your connection and retry.")

    monkeypatch.setattr(coach, "review", outage)
    app.text_area[0].set_value("I added caching to our API.")
    button(app, "Submit answer").click().run()
    assert "Could not reach Anthropic" in app.error[0].value
    assert app.text_area[0].value == "I added caching to our API."
    assert app.session_state.interview.snapshot().values["question"] == "How did you improve an API?"
    monkeypatch.setattr(coach, "review", review)
    button(app, "Retry").click().run()
    assert "Follow-up" in app.caption[0].value
    for text in ("I compared the p95 timings.", "I used load tests.", "I demoed the change."):
        app.text_area[0].set_value(text)
        button(app, "Submit answer").click().run()
    assert app.header[0].value == "Your feedback"
    assert len(app.session_state.interview.snapshot().values["transcript"]) == 4
    first_id = app.session_state.interview.config
    button(app, "Start new interview").click().run()
    assert app.text_area[0].label == "Job description" and not app.text_area[0].value
    app.text_area[0].set_value("Another role")
    button(app, "Start interview").click().run()
    assert app.session_state.interview.config != first_id
    assert app.session_state.interview.snapshot().values["transcript"] == []
    assert not app.exception
