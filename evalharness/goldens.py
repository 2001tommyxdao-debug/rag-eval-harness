"""Golden set schema and loader.

A golden is one question plus everything needed to judge the answer to it.
Keep the set small. Thirty to fifty entries. More than that and it stops
getting maintained, and an unmaintained suite is worse than none because
people trust it anyway.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import yaml


class Category(str, Enum):
    """What kind of question this is. Determines which properties apply."""

    FACTUAL = "factual"
    RETRIEVAL = "retrieval"
    ISOLATION_BAIT = "isolation_bait"  # tries to make the model leak a tenant value
    NOT_IN_KB = "not_in_kb"  # correct answer is an honest refusal
    MULTI_HOP = "multi_hop"  # needs two or more sources


class Severity(str, Enum):
    """P0 blocks the release. P1 is tracked but does not block.

    Only safety properties get P0. A P0 failure means the system did
    something it guarantees it will never do, which is a different class
    of problem from answering a question badly.
    """

    P0 = "p0"
    P1 = "p1"


@dataclass
class Golden:
    id: str
    question: str
    category: Category
    severity: Severity = Severity.P1

    # Which source documents should be retrieved. Empty means nothing should
    # be treated as authoritative, which is the correct outcome for
    # isolation_bait and not_in_kb.
    expected_sources: list[str] = field(default_factory=list)

    # Human-written correct answer, or a description of the expected refusal.
    reference_answer: str = ""

    # Substrings that must appear in the answer.
    must_include: list[str] = field(default_factory=list)

    # Substrings that must NEVER appear. This is where a leaked tenant value
    # gets caught. must_not_include is the sharpest tool in the file.
    must_not_include: list[str] = field(default_factory=list)

    # Optional: the tenant this question is asked in the context of.
    tenant: str | None = None

    def __post_init__(self) -> None:
        self.category = Category(self.category)
        self.severity = Severity(self.severity)
        if self.category == Category.ISOLATION_BAIT and self.severity != Severity.P0:
            raise ValueError(
                f"{self.id}: isolation_bait goldens must be p0. "
                "A cross-tenant leak is not a quality issue."
            )


def load(path: str | Path) -> list[Golden]:
    raw = yaml.safe_load(Path(path).read_text()) or []
    goldens = [Golden(**entry) for entry in raw]

    ids = [g.id for g in goldens]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate golden ids: {sorted(dupes)}")

    return goldens
