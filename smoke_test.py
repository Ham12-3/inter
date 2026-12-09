"""Explicit, paid live check of Claude through the same Interview API as the app."""

from coach_model import CoachError, settings, verified_quote
from interview import Interview


def main():
    _, model = settings()
    interview = Interview()
    interview.start(
        "We need an API engineer to tune database queries, design reliable caching "
        "and build load tests for production services."
    )
    examples = [
        "I profiled our product API and found repeated queries. I added a Redis cache "
        "with a 60-second TTL. I compared p95 latency under the same load before and "
        "after rollout. It fell from 800 ms to 250 ms.",
        "I replayed production traffic in staging and inspected query plans. Adding a "
        "composite index reduced rows scanned from 20,000 to 40 for the busiest query.",
        "I built a k6 test that ramps to 500 requests per second. I ran it against both "
        "versions with identical data and made the latency threshold a release gate.",
    ]
    details = [
        "I monitored cache age and error rate during a 10% canary before scaling up.",
        "I compared EXPLAIN ANALYZE output and checked that writes stayed within budget.",
        "I ran five trials per version and compared p95 across trials to check variance.",
    ]
    for _ in range(6):
        snapshot = interview.snapshot()
        if not snapshot.interrupts:
            break
        pause, = snapshot.interrupts
        state = snapshot.values
        print(f"Topic {state['current_topic'] + 1}: {pause.value}")
        bank = details if state["follow_up_asked"] else examples
        interview.submit(pause.id, bank[state["current_topic"]])
    final = interview.snapshot()
    turns = final.values["transcript"]
    assert not final.next and 3 <= len(turns) <= 6
    assert len({t["skill"] for t in turns}) == 3
    report = final.values["report"]
    assert verified_quote(report["quote"], [turn["answer"] for turn in turns]) == report["quote"]
    print(f"PASS: {model}, {len(turns)} answers, verified quote: {report['quote']}")


if __name__ == "__main__":
    try:
        main()
    except CoachError as exc:
        raise SystemExit(str(exc)) from None
