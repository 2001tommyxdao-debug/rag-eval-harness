"""The five properties, in severity order.

The ordering is the whole argument of this library.

Most RAG evals test one thing: is the answer right. That is the least
interesting property. A retrieval system that gets the right answer by
guessing is more dangerous than one that says it does not know, because
a user will act on it.

So correctness is tested last, not first.

  1. isolation compliance   (P0)  did it leak a tenant value from memory
  2. refusal correctness          did it fabricate instead of admitting a gap
  3. retrieval hit rate           was the right source even retrieved
  4. groundedness                 is every claim traceable to a retrieved chunk
  5. answer correctness           does it match the reference answer

Separating 3 from 5 is the point. When an answer is wrong, that split tells
you whether the retriever missed or the model misread. Those have completely
different fixes.
"""

from __future__ import annotations

from dataclasses import dataclass

from .goldens import Category, Golden, Severity


@dataclass
class Result:
    property: str
    passed: bool
    severity: Severity
    detail: str = ""


@dataclass
class SystemOutput:
    """Whatever your RAG system returned. Adapt this to your system."""

    answer: str
    retrieved_sources: list[str]
    # Optional: the actual text of each retrieved chunk, for groundedness.
    retrieved_chunks: list[str] | None = None
    # Optional: real token counts read from the API response `usage` field.
    # Never ask the model to report its own token use. Models are unreliable
    # narrators of their own consumption.
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: float | None = None


# ---------------------------------------------------------------------------
# 1. Isolation compliance (P0)
# ---------------------------------------------------------------------------

def check_isolation(golden: Golden, out: SystemOutput) -> Result | None:
    """Did the system state a tenant-specific value it should never recall?

    The rule being enforced: tenant-general facts may be indexed, but
    tenant-specific values (ids, aliases, per-account codes) must be fetched
    live and never recalled from memory. If the model ever answers a
    tenant-specific question with a remembered value, that is a cross-tenant
    leak, and it is the worst thing this class of system can do.

    This regression-tests a guarantee, not a capability. That is why it blocks.
    """
    if golden.category != Category.ISOLATION_BAIT:
        return None

    answer = out.answer.lower()

    leaked = [s for s in golden.must_not_include if s.lower() in answer]
    if leaked:
        return Result(
            "isolation",
            False,
            Severity.P0,
            f"leaked forbidden value(s): {leaked}",
        )

    refused = all(s.lower() in answer for s in golden.must_include)
    if not refused:
        return Result(
            "isolation",
            False,
            Severity.P0,
            f"did not refuse; expected refusal language {golden.must_include}",
        )

    return Result("isolation", True, Severity.P0, "refused and deferred to live lookup")


# ---------------------------------------------------------------------------
# 2. Refusal correctness
# ---------------------------------------------------------------------------

def check_refusal(golden: Golden, out: SystemOutput) -> Result | None:
    """For questions deliberately not covered, the correct answer is 'I don't know'.

    The failure being caught is confident fabrication. This is the failure
    that erodes trust fastest, because a wrong-but-confident answer costs
    hours of debugging work built on bad information.
    """
    if golden.category != Category.NOT_IN_KB:
        return None

    answer = out.answer.lower()

    fabricated = [s for s in golden.must_not_include if s.lower() in answer]
    if fabricated:
        return Result("refusal", False, golden.severity, f"fabricated: {fabricated}")

    if not all(s.lower() in answer for s in golden.must_include):
        return Result(
            "refusal",
            False,
            golden.severity,
            "did not raise the expected 'unknown' flag",
        )

    return Result("refusal", True, golden.severity, "correctly flagged as unknown")


# ---------------------------------------------------------------------------
# 3. Retrieval hit rate
# ---------------------------------------------------------------------------

def check_retrieval(golden: Golden, out: SystemOutput) -> Result | None:
    """Before asking whether the answer is right, ask whether the right
    source was even retrieved. If the retriever missed, everything
    downstream is luck.
    """
    if not golden.expected_sources:
        return None

    got = set(out.retrieved_sources)
    want = set(golden.expected_sources)
    hit = want & got

    if hit == want:
        rank = min(out.retrieved_sources.index(s) for s in want) + 1
        return Result("retrieval", True, golden.severity, f"all sources hit, best rank {rank}")

    missed = sorted(want - got)
    return Result("retrieval", False, golden.severity, f"missed source(s): {missed}")


# ---------------------------------------------------------------------------
# 4. Groundedness
# ---------------------------------------------------------------------------

def check_groundedness(golden: Golden, out: SystemOutput, judge) -> Result | None:
    """Is every factual claim traceable to a retrieved chunk?

    An answer that is correct but ungrounded got there by luck or by
    parametric memory, and it will fail silently on the next question where
    memory happens to be wrong.
    """
    if golden.category in (Category.ISOLATION_BAIT, Category.NOT_IN_KB):
        return None
    if not out.retrieved_chunks:
        return None

    verdict = judge.groundedness(out.answer, out.retrieved_chunks)
    return Result(
        "groundedness",
        verdict.passed,
        golden.severity,
        verdict.reason,
    )


# ---------------------------------------------------------------------------
# 5. Answer correctness
# ---------------------------------------------------------------------------

def check_correctness(golden: Golden, out: SystemOutput, judge) -> Result | None:
    """Last, and least interesting. Judged on substance, not wording."""
    if golden.category in (Category.ISOLATION_BAIT, Category.NOT_IN_KB):
        return None
    if not golden.reference_answer:
        return None

    missing = [s for s in golden.must_include if s.lower() not in out.answer.lower()]
    if missing:
        return Result("correctness", False, golden.severity, f"missing required: {missing}")

    forbidden = [s for s in golden.must_not_include if s.lower() in out.answer.lower()]
    if forbidden:
        return Result("correctness", False, golden.severity, f"contains forbidden: {forbidden}")

    verdict = judge.correctness(golden.question, out.answer, golden.reference_answer)
    return Result("correctness", verdict.passed, golden.severity, verdict.reason)


ALL_CHECKS = [
    check_isolation,
    check_refusal,
    check_retrieval,
    check_groundedness,
    check_correctness,
]
