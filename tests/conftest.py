import pytest

from coach_model import Plan, Report, Review, Topic


class ScriptedCoach:
    """Offline test double. All production entry points use ClaudeCoach."""

    def __init__(self):
        self.insist = False
        self.override_quote = None
        self.reviews = 0

    def plan(self, description):
        return Plan(topics=[
            Topic(skill="Performance", question="How did you improve an API?"),
            Topic(skill="Testing", question="How did you test the change?"),
            Topic(skill="Communication", question="How did you explain the rollout?"),
        ])

    def review(self, topic, transcript):
        self.reviews += 1
        ask = self.insist or transcript[-1]["answer"] == "I added caching to our API."
        return Review(needs_follow_up=ask, follow_up="How did you measure the improvement?" if ask else None)

    def feedback(self, description, transcript):
        return Report(
            strength="You gave a concrete example.",
            quote=self.override_quote or transcript[0]["answer"],
            improvement="Name one trade-off you considered.",
            practice_question="How did you balance speed against freshness?",
        )


@pytest.fixture
def coach():
    return ScriptedCoach()
