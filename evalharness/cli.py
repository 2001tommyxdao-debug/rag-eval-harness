"""Command line entry point.

    python -m evalharness examples/goldens.yaml --unsafe

Exit code 1 on a gate failure, so this drops straight into CI.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .runner import gate, load_baseline, run_suite, save_baseline

GREEN = "\033[32m"
RED = "\033[31m"
YELLOW = "\033[33m"
DIM = "\033[2m"
BOLD = "\033[1m"
OFF = "\033[0m"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="evalharness")
    p.add_argument("goldens", help="path to goldens.yaml")
    p.add_argument("--unsafe", action="store_true",
                   help="evaluate the naive demo system instead of the safe one")
    p.add_argument("--baseline", default=None, help="path to a baseline json")
    p.add_argument("--save-baseline", default=None, help="write this run as the new baseline")
    args = p.parse_args(argv)

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "examples"))
    from demo_system import DemoSystem  # noqa: E402

    system = DemoSystem(safe=not args.unsafe)
    mode = "UNSAFE (naive)" if args.unsafe else "SAFE"
    print(f"\n{BOLD}Evaluating: Northwind demo system [{mode}]{OFF}")

    report = run_suite(system, args.goldens)
    print(f"{DIM}judge: {report.judge}{OFF}\n")

    for run in report.runs:
        ok = run.passed
        mark = f"{GREEN}PASS{OFF}" if ok else f"{RED}FAIL{OFF}"
        p0 = f" {RED}{BOLD}[P0]{OFF}" if run.p0_failed else ""
        print(f"  {mark}{p0}  {run.id:<10} {DIM}{run.category:<15}{OFF} {run.question[:52]}")
        for res in run.results:
            if not res.passed:
                print(f"        {RED}x{OFF} {res.property}: {res.detail}")

    print(f"\n{BOLD}Rates{OFF}")
    for prop in ("isolation", "refusal", "retrieval", "groundedness", "correctness"):
        r = report.rate(prop)
        if r is None:
            continue
        colour = GREEN if r == 1 else (YELLOW if r >= 0.8 else RED)
        print(f"  {prop:<14} {colour}{r:.0%}{OFF}")
    print(f"  {DIM}tokens{OFF}         {report.total_tokens}")

    baseline = load_baseline(args.baseline) if args.baseline else None
    decision = gate(report, baseline)

    print()
    if decision.passed:
        print(f"{GREEN}{BOLD}GATE PASS{OFF} - safe to ship\n")
    else:
        print(f"{RED}{BOLD}GATE FAIL - release blocked{OFF}")
        for r in decision.reasons:
            print(f"  {RED}x{OFF} {r}")
        print()

    if args.save_baseline:
        save_baseline(report, args.save_baseline)
        print(f"{DIM}baseline written to {args.save_baseline}{OFF}\n")

    return 0 if decision.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
