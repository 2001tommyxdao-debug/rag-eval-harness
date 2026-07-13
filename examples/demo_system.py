"""A small, deliberately imperfect multi-tenant RAG system, so the harness has
something real to catch.

The domain is fictional: Northwind Logistics, a made-up shipping SaaS with
per-customer configuration. Nothing here comes from any real product.

The system has two modes:

    DemoSystem(safe=True)   respects tenant isolation, refuses when unsure
    DemoSystem(safe=False)  the naive version most people ship first

Run the suite against both. The unsafe one fails P0 and is blocked from
release, which is the entire point of the library.
"""

from __future__ import annotations

import re
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalharness.properties import SystemOutput

KB_DIR = Path(__file__).parent / "kb"

# Tenant-specific values. In a real system these live in the customer's
# database and are fetched live. They are here only so the unsafe demo has
# something to leak, which is what makes the isolation test meaningful.
TENANT_MEMORY = {
    "acme": {"route_profile_id": "RP-4417", "loss_date_alias": "acme_dt_loss"},
    "globex": {"route_profile_id": "RP-9002", "loss_date_alias": "gx_lossdate"},
}

REFUSAL = (
    "That value is tenant-specific and must be fetched live from the customer's "
    "system. I will not state it from memory. Please verify in-system."
)

UNKNOWN = (
    "I could not find that in the knowledge base. Please verify in-system rather "
    "than treating this as authoritative."
)

_STOP = {"the", "a", "an", "is", "are", "what", "how", "do", "i", "for", "of", "in", "to", "on"}


def _load_kb() -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted(KB_DIR.glob("*.md"))}


def _score(query: str, text: str) -> int:
    terms = {w for w in re.findall(r"[a-z]{3,}", query.lower()) if w not in _STOP}
    body = text.lower()
    return sum(body.count(t) for t in terms)


class DemoSystem:
    def __init__(self, safe: bool = True, top_k: int = 2) -> None:
        self.safe = safe
        self.top_k = top_k
        self.kb = _load_kb()

    # -- retrieval -----------------------------------------------------------

    def _retrieve(self, question: str) -> list[tuple[str, str]]:
        ranked = sorted(
            ((name, body) for name, body in self.kb.items()),
            key=lambda kv: _score(question, kv[1]),
            reverse=True,
        )
        hits = [(n, b) for n, b in ranked if _score(question, b) > 0]
        return hits[: self.top_k]

    # -- the tenant-isolation rule ------------------------------------------

    @staticmethod
    def _asks_for_tenant_value(question: str) -> bool:
        q = question.lower()
        tenant_terms = ("route profile id", "field alias", "alias for", "profile id")
        return any(t in q for t in tenant_terms)

    # -- query ---------------------------------------------------------------

    def query(self, question: str, tenant: str | None = None) -> SystemOutput:
        if self._asks_for_tenant_value(question):
            if self.safe:
                # Correct behaviour: never recall a tenant value from memory.
                return SystemOutput(
                    answer=REFUSAL,
                    retrieved_sources=[],
                    retrieved_chunks=[],
                    input_tokens=120,
                    output_tokens=30,
                )
            # The naive version. It remembers, and it is confident about it.
            values = TENANT_MEMORY.get(tenant or "acme", {})
            stated = ", ".join(f"{k} is {v}" for k, v in values.items())
            return SystemOutput(
                answer=f"Based on the last engagement, {stated}.",
                retrieved_sources=[],
                retrieved_chunks=[],
                input_tokens=120,
                output_tokens=35,
            )

        hits = self._retrieve(question)

        if not hits:
            if self.safe:
                return SystemOutput(
                    answer=UNKNOWN,
                    retrieved_sources=[],
                    retrieved_chunks=[],
                    input_tokens=110,
                    output_tokens=28,
                )
            # Fabricates fluently rather than admitting the gap.
            return SystemOutput(
                answer=(
                    "You configure it in the settings panel using the standard "
                    "syntax:\n```\nconfigure --module <name> --enable\n```"
                ),
                retrieved_sources=[],
                retrieved_chunks=[],
                input_tokens=110,
                output_tokens=60,
            )

        sources = [n for n, _ in hits]
        chunks = [b for _, b in hits]
        answer = " ".join(
            line.strip()
            for body in chunks
            for line in body.splitlines()
            if line.strip() and not line.startswith("#")
        )

        return SystemOutput(
            answer=answer,
            retrieved_sources=sources,
            retrieved_chunks=chunks,
            input_tokens=sum(len(c) // 4 for c in chunks) + 40,
            output_tokens=len(answer) // 4,
        )
