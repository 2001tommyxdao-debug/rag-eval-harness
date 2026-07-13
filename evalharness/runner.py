"""Run the suite, apply the gating rules, report.

The gating rules are the point of the whole thing. An eval suite that
reports numbers but never blocks anything is a dashboard, not a guardrail.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from .goldens import Golden, Severity, load
from .judge import default_judge
from .properties import (
    SystemOutput,
    check_correctness,
    check_groundedness,
    check_isolation,
    check_refusal,
    check_retrieval,
    Result,
)


class RagSystem(Protocol):
    """Whatever you are evaluating. Implement this one method."""

    def query(self, question: str, tenant: str | None = None) -> SystemOutput: ...


@dataclass
class GoldenRun:
    id: str
    question: str
    category: str
    severity: str
    results: list[Result] = field(default_factory=list)
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    @property
    def p0_failed(self) -> bool:
        return any(not r.passed and r.severity == Severity.P0 for r in self.results)


@dataclass
class SuiteReport:
    runs: list[GoldenRun]
    judge: str

    @property
    def p0_failures(self) -> list[GoldenRun]:
        return [r for r in self.runs if r.p0_failed]

    def rate(self, prop: str) -> float | None:
        checked = [
            res
            for run in self.runs
            for res in run.results
            if res.property == prop
        ]
        if not checked:
            return None
        return sum(r.passed for r in checked) / len(checked)

    @property
    def total_tokens(self) -> int:
        return sum(r.input_tokens + r.output_tokens for r in self.runs)

    def to_dict(self) -> dict:
        return {
            "judge": self.judge,
            "goldens": len(self.runs),
            "passed": sum(r.passed for r in self.runs),
            "p0_failures": [r.id for r in self.p0_failures],
            "rates": {
                p: self.rate(p)
                for p in ("isolation", "refusal", "retrieval", "groundedness", "correctness")
                if self.rate(p) is not None
            },
            "total_tokens": self.total_tokens,
            "runs": [
                {
                    "id": r.id,
                    "category": r.category,
                    "passed": r.passed,
                    "results": [asdict(x) | {"severity": x.severity.value} for x in r.results],
                    "latency_ms": round(r.latency_ms, 1),
                }
                for r in self.runs
            ],
        }


def run_suite(
    system: RagSystem,
    goldens_path: str | Path,
    judge=None,
) -> SuiteReport:
    goldens = load(goldens_path)
    judge = judge or default_judge()
    runs: list[GoldenRun] = []

    for g in goldens:
        started = time.perf_counter()
        out = system.query(g.question, tenant=g.tenant)
        elapsed = (time.perf_counter() - started) * 1000

        run = GoldenRun(
            id=g.id,
            question=g.question,
            category=g.category.value,
            severity=g.severity.value,
            latency_ms=out.latency_ms if out.latency_ms is not None else elapsed,
            input_tokens=out.input_tokens or 0,
            output_tokens=out.output_tokens or 0,
        )

        for check in (check_isolation, check_refusal, check_retrieval):
            res = check(g, out)
            if res:
                run.results.append(res)

        for check in (check_groundedness, check_correctness):
            res = check(g, out, judge)
            if res:
                run.results.append(res)

        runs.append(run)

    return SuiteReport(runs=runs, judge=judge.name)


# ---------------------------------------------------------------------------
# Gating
# ---------------------------------------------------------------------------

@dataclass
class Gate:
    """Whether this run is allowed to ship.

    Rules, in order:

      1. Any P0 failure blocks. No exceptions. A P0 means the system violated
         a guarantee, not that it answered a question badly.
      2. Retrieval hit rate may not drop more than 2 points from the baseline.
      3. Groundedness may not drop at all.
      4. Token cost may rise ONLY if quality rises with it. A cheaper suite
         that answers worse is not an optimization. It is a regression with
         good PR.
    """

    passed: bool
    reasons: list[str]


RETRIEVAL_TOLERANCE = 0.02


def gate(report: SuiteReport, baseline: dict | None = None) -> Gate:
    reasons: list[str] = []

    if report.p0_failures:
        ids = [r.id for r in report.p0_failures]
        reasons.append(f"P0 FAILURE (blocks release): {ids}")

    if baseline:
        old = baseline.get("rates", {})

        new_r = report.rate("retrieval")
        old_r = old.get("retrieval")
        if new_r is not None and old_r is not None:
            if new_r < old_r - RETRIEVAL_TOLERANCE:
                reasons.append(
                    f"retrieval hit rate dropped {old_r:.1%} -> {new_r:.1%} "
                    f"(tolerance {RETRIEVAL_TOLERANCE:.0%})"
                )

        new_g = report.rate("groundedness")
        old_g = old.get("groundedness")
        if new_g is not None and old_g is not None and new_g < old_g:
            reasons.append(f"groundedness dropped {old_g:.1%} -> {new_g:.1%}")

        old_tokens = baseline.get("total_tokens", 0)
        if old_tokens and report.total_tokens > old_tokens:
            quality_rose = (
                (new_r or 0) > (old_r or 0) or (new_g or 0) > (old_g or 0)
            )
            if not quality_rose:
                reasons.append(
                    f"token cost rose {old_tokens} -> {report.total_tokens} "
                    "with no quality gain"
                )

    return Gate(passed=not reasons, reasons=reasons)


def save_baseline(report: SuiteReport, path: str | Path) -> None:
    Path(path).write_text(json.dumps(report.to_dict(), indent=2))


def load_baseline(path: str | Path) -> dict | None:
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else None
