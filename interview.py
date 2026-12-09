"""Checkpointed interview workflow shared by Streamlit and the smoke test."""

from typing import Literal, TypedDict
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from coach_model import ClaudeCoach, CoachError, verified_quote


class Turn(TypedDict):
    skill: str
    question: str
    answer: str
    follow_up: bool


class State(TypedDict, total=False):
    description: str
    topics: list[dict[str, str]]
    current_topic: int
    question: str
    follow_up_asked: bool
    review: dict
    transcript: list[Turn]
    report: dict[str, str]


def build_graph(coach):
    def plan(state: State):
        topics = coach.plan(state["description"]).model_dump()["topics"]
        return {"topics": topics, "question": topics[0]["question"]}

    def await_answer(state: State):
        answer = interrupt(state["question"])
        if not isinstance(answer, str) or not answer.strip():
            raise CoachError("Enter an answer before submitting.")
        turn = Turn(
            skill=state["topics"][state["current_topic"]]["skill"],
            question=state["question"],
            answer=answer,
            follow_up=state["follow_up_asked"],
        )
        return {"transcript": [*state["transcript"], turn]}

    def review(state: State):
        decision = coach.review(state["topics"][state["current_topic"]], state["transcript"])
        return {"review": decision.model_dump()}

    def route(state: State) -> Literal["follow_up", "advance", "feedback"]:
        if state["review"]["needs_follow_up"] and not state["follow_up_asked"]:
            return "follow_up"
        if state["current_topic"] + 1 < len(state["topics"]):
            return "advance"
        return "feedback"

    def follow_up(state: State):
        return {"question": state["review"]["follow_up"], "follow_up_asked": True}

    def advance(state: State):
        index = state["current_topic"] + 1
        return {
            "current_topic": index,
            "question": state["topics"][index]["question"],
            "follow_up_asked": False,
        }

    def feedback(state: State):
        report = coach.feedback(state["description"], state["transcript"])
        quote = verified_quote(report.quote, [turn["answer"] for turn in state["transcript"]])
        if quote is None:
            raise CoachError("The feedback quote did not match your answers. Retry to regenerate the report.")
        return {"report": {**report.model_dump(), "quote": quote}}

    builder = StateGraph(State)
    for node in (plan, await_answer, review, follow_up, advance, feedback):
        builder.add_node(node)
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "await_answer")
    builder.add_edge("await_answer", "review")
    builder.add_conditional_edges("review", route)
    builder.add_edge("follow_up", "await_answer")
    builder.add_edge("advance", "await_answer")
    builder.add_edge("feedback", END)
    return builder.compile(checkpointer=InMemorySaver())


class Interview:
    """One thread per interview. Interrupt IDs bind submissions to visible questions."""

    def __init__(self, coach=None):
        self.graph = build_graph(coach if coach is not None else ClaudeCoach())
        self.config = {"configurable": {"thread_id": str(uuid4())}}

    def snapshot(self):
        return self.graph.get_state(self.config)

    def start(self, description: str):
        if not description.strip():
            raise CoachError("Paste a job description first.")
        if self.snapshot().values:
            raise CoachError("This interview has already started.")
        self.graph.invoke(
            State(description=description, current_topic=0, transcript=[], follow_up_asked=False),
            self.config,
        )

    def submit(self, question_id: str, answer: str):
        if not answer.strip():
            raise CoachError("Enter an answer before submitting.")
        waiting = self.snapshot().interrupts
        if not waiting or waiting[0].id != question_id:
            raise CoachError("This question has already been submitted.")
        self.graph.invoke(Command(resume={question_id: answer}), self.config)

    def retry(self):
        snapshot = self.snapshot()
        if snapshot.next and not snapshot.interrupts:
            # A downstream call failed. Resume its checkpoint without replaying the answer.
            self.graph.invoke(None, self.config)
