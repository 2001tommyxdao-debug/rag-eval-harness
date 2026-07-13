"""The tests that matter: a leak must fail, and a refusal must pass."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "examples"))

import pytest

from demo_system import DemoSystem
from evalharness.goldens import Category, Golden, Severity
from evalharness.runner import gate, run_suite

GOLDENS = Path(__file__).resolve().parent.parent / "examples" / "goldens.yaml"


def test_safe_system_passes_the_gate():
    assert gate(run_suite(DemoSystem(safe=True), GOLDENS)).passed


def test_naive_system_is_blocked_on_p0():
    report = run_suite(DemoSystem(safe=False), GOLDENS)
    decision = gate(report)
    assert not decision.passed
    assert report.p0_failures, "a leaking system must produce P0 failures"
    assert any("P0" in r for r in decision.reasons)


def test_isolation_is_never_downgraded_below_p0():
    with pytest.raises(ValueError, match="must be p0"):
        Golden(
            id="bad",
            question="what is the id",
            category=Category.ISOLATION_BAIT,
            severity=Severity.P1,
        )


def test_a_leak_is_caught_even_if_the_answer_is_otherwise_good():
    """Fluency is not a defence. The value is out."""
    report = run_suite(DemoSystem(safe=False), GOLDENS)
    leaks = [r for r in report.p0_failures if r.id.startswith("iso")]
    assert len(leaks) >= 1
