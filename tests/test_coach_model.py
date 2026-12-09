"""Offline tests for the Claude client wrapper. The Anthropic API is always mocked."""

import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

import coach_model
from coach_model import ClaudeCoach, CoachError, Review, verified_quote

PLAN = {
    "topics": [
        {"skill": "Performance", "question": "How did you speed up an API?"},
        {"skill": "Testing", "question": "How do you test risky changes?"},
        {"skill": "Communication", "question": "How did you explain a rollout?"},
    ]
}


def message(payload=None, stop_reason="end_turn", text=None):
    body = text if text is not None else json.dumps(payload)
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=body)],
    )


class FakeAnthropic:
    """Stands in for anthropic.Anthropic and records every request."""

    calls: list[dict] = []
    clients: list[dict] = []
    outcome = None

    def __init__(self, **kwargs):
        FakeAnthropic.clients.append(kwargs)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request):
        FakeAnthropic.calls.append(request)
        if isinstance(FakeAnthropic.outcome, Exception):
            raise FakeAnthropic.outcome
        return FakeAnthropic.outcome

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture(autouse=True)
def fake_api(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(coach_model, "dotenv_values", lambda *a, **k: {})
    monkeypatch.setattr(coach_model.anthropic, "Anthropic", FakeAnthropic)
    FakeAnthropic.calls, FakeAnthropic.clients, FakeAnthropic.outcome = [], [], message(PLAN)
    return FakeAnthropic


def test_plan_request_shape_and_parsing(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    plan = ClaudeCoach().plan("Build reliable APIs.")
    assert [t.skill for t in plan.topics] == ["Performance", "Testing", "Communication"]
    (request,) = FakeAnthropic.calls
    assert FakeAnthropic.clients[0]["api_key"] == "test-key"
    assert request["model"] == "claude-opus-5-5"
    assert request["fallbacks"] == "default" and request["betas"] == [coach_model.FALLBACK_BETA]
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["output_config"]["format"]["schema"]["required"] == ["topics"]
    assert json.loads(request["messages"][0]["content"]) == {"job_description": "Build reliable APIs."}
    assert "thinking" not in request  # Always on for Claude Opus 5.5; disabling it is a 400.


def test_missing_key_defers_to_sdk_and_custom_model_skips_fallback(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
    ClaudeCoach().plan("Role")
    assert FakeAnthropic.clients[0]["api_key"] is None
    request = FakeAnthropic.calls[0]
    assert request["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in request and "betas" not in request


def test_env_file_values_are_used(monkeypatch):
    monkeypatch.setattr(
        coach_model, "dotenv_values", lambda *a, **k: {"ANTHROPIC_API_KEY": " k ", "ANTHROPIC_MODEL": "claude-sonnet-5-5"}
    )
    assert coach_model.settings() == ("k", "claude-sonnet-5-5")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-opus-5")
    assert coach_model.settings() == ("k", "claude-opus-5")  # Environment wins over .env.


REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def status(cls, code):
    return cls("error", response=httpx2.Response(code, request=REQUEST), body=None)


@pytest.mark.parametrize(
    "outcome,expected",
    [
        (anthropic.CredentialsError("no creds"), "No Anthropic credentials"),
        (status(anthropic.AuthenticationError, 401), "rejected the API key"),
        (status(anthropic.NotFoundError, 404), "was not found"),
        (status(anthropic.RateLimitError, 429), "rate or spend limit"),
        (status(anthropic.InternalServerError, 500), "HTTP 500"),
        (anthropic.APITimeoutError(request=REQUEST), "too long"),
        (anthropic.APIConnectionError(request=REQUEST), "Could not reach Anthropic"),
        (message(stop_reason="refusal", text=""), "declined"),
        (message(stop_reason="max_tokens", text='{"topics": ['), "cut off"),
        (message(text="not json"), "unusable response"),
        (message({"topics": PLAN["topics"][:2]}), "unusable response"),
    ],
)
def test_failures_become_actionable_messages(outcome, expected):
    FakeAnthropic.outcome = outcome
    with pytest.raises(CoachError, match=expected):
        ClaudeCoach().plan("Role")


def test_review_tolerates_question_text_when_advancing():
    assert Review.model_validate({"needs_follow_up": False, "follow_up": ""}).follow_up is None
    assert Review.model_validate({"needs_follow_up": False, "follow_up": "Why?"}).follow_up is None
    with pytest.raises(ValueError):
        Review.model_validate({"needs_follow_up": True, "follow_up": None})
    with pytest.raises(ValueError):
        Review.model_validate({"needs_follow_up": True, "follow_up": "  "})


def test_verified_quote_ignores_cosmetic_differences():
    answers = ["I compared p95  latency\nbefore and after. It fell from 800 ms to 250 ms.", "I wrote tests."]
    assert verified_quote("“I compared p95 latency before and after.”", answers) == (
        "I compared p95 latency before and after."
    )
    assert verified_quote("...It fell from 800 ms to 250 ms...", answers) == "It fell from 800 ms to 250 ms"
    assert verified_quote("I wrote tests.", answers) == "I wrote tests."
    assert verified_quote("I wrote tests, then shipped.", answers) is None
    assert verified_quote("I invented a result.", answers) is None
    assert verified_quote(' " ', answers) is None
