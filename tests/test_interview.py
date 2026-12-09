import pytest

from coach_model import CoachError
from interview import Interview


JD = "Build reliable APIs, test performance changes and explain rollouts."
DETAIL = "I measured p95 latency before and after the change, and it fell from 800 ms to 250 ms."


def answer(interview, text):
    pause, = interview.snapshot().interrupts
    interview.submit(pause.id, text)
    return interview.snapshot()


@pytest.mark.parametrize("ask,expected_count", [(False, 3), (True, 6)])
def test_routing_completion_and_python_cap(coach, ask, expected_count):
    coach.insist = ask  # Keep requesting follow-ups even after the first.
    interview = Interview(coach)
    interview.start(JD)
    for i in range(expected_count):
        snapshot = interview.snapshot()
        state = snapshot.values
        assert state["current_topic"] == (i // 2 if ask else i)
        assert state["follow_up_asked"] == (ask and i % 2 == 1)
        assert snapshot.interrupts[0].value == state["question"]
        if state["follow_up_asked"]:
            assert state["question"] == "How did you measure the improvement?"
        else:
            assert state["question"] == state["topics"][state["current_topic"]]["question"]
        text = DETAIL if not ask or state["follow_up_asked"] else "I added caching to our API."
        result = answer(interview, text)
        assert result.values["transcript"][-1]["question"] == state["question"]
        assert result.values["transcript"][-1]["answer"] == text
    assert not result.next and not result.interrupts
    turns = result.values["transcript"]
    assert len(turns) == coach.reviews == expected_count
    assert any(result.values["report"]["quote"] in t["answer"] for t in turns)


def test_blank_stale_and_duplicate_submissions(coach):
    interview = Interview(coach)
    interview.start(JD)
    original = interview.snapshot().interrupts[0]
    with pytest.raises(CoachError, match="Enter an answer"):
        interview.submit(original.id, "  \n")
    assert interview.snapshot().interrupts[0] == original
    interview.submit(original.id, "I added caching to our API.")
    with pytest.raises(CoachError, match="already been submitted"):
        interview.submit(original.id, "I added caching to our API.")
    assert len(interview.snapshot().values["transcript"]) == 1
    state = answer(interview, DETAIL).values
    assert state["current_topic"] == 1 and not state["follow_up_asked"]


def test_new_interview_is_isolated(coach):
    first = Interview(coach)
    first.start(JD)
    answer(first, DETAIL)
    second = Interview(coach)
    second.start("A different role")
    assert second.config != first.config
    assert second.snapshot().values["current_topic"] == 0
    assert second.snapshot().values["transcript"] == []
    assert len(first.snapshot().values["transcript"]) == 1


def test_unverified_quote_retries_feedback_only(coach):
    interview = Interview(coach)
    interview.start(JD)
    answer(interview, DETAIL)
    answer(interview, "I ran integration tests.")
    coach.override_quote = "How did you improve an API?"  # Found only in an interviewer question.
    with pytest.raises(CoachError, match="quote did not match"):
        answer(interview, "I presented a demo.")
    state = interview.snapshot().values
    assert "report" not in state and len(state["transcript"]) == 3
    coach.override_quote = None
    interview.retry()
    assert interview.snapshot().values["report"]["quote"] == DETAIL
    assert interview.snapshot().values["transcript"] == state["transcript"]
    assert coach.reviews == 3
