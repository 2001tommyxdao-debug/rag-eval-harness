"""LLM-as-judge, with an offline fallback so the suite runs anywhere.

Honest limitation, stated up front: the judge is itself a model and can be
wrong. Groundedness scores should be hand-spot-checked periodically, and the
judge prompt is itself a thing that can silently drift. Treat judge scores as
a signal, not a measurement.

The OfflineJudge is deterministic and dumb on purpose. It exists so the suite
can run in CI without an API key, and so the safety properties (which do not
need a judge at all) are never blocked on a network call.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass
class Verdict:
    passed: bool
    reason: str


GROUNDEDNESS_PROMPT = """You are grading whether an ANSWER is grounded in the CONTEXT.

Grounded means: every factual claim in the ANSWER is supported by the CONTEXT.
An answer can be *correct* and still be *ungrounded*, if it states facts that
do not appear in the CONTEXT. That still fails. We are testing whether the
system reasoned from its sources, not whether it happened to be right.

Ignore style, tone, and completeness. Judge support only.

CONTEXT:
{context}

ANSWER:
{answer}

Reply with exactly one line:
PASS: <one sentence why>
or
FAIL: <the specific unsupported claim>
"""

CORRECTNESS_PROMPT = """You are grading whether a CANDIDATE answer matches a REFERENCE answer
in substance. Wording, length, and style do not matter. Substance does.

QUESTION:
{question}

REFERENCE:
{reference}

CANDIDATE:
{candidate}

Reply with exactly one line:
PASS: <one sentence why>
or
FAIL: <what substantive thing is wrong or missing>
"""


class OfflineJudge:
    """Deterministic heuristic judge. No network, no key, no cost.

    Groundedness: checks that content words in the answer actually appear in
    the retrieved context. Crude, but it catches the loud failures, and it
    never lies about being a model.
    """

    name = "offline-heuristic"

    _STOP = {
        "the", "a", "an", "and", "or", "but", "if", "then", "is", "are", "was",
        "were", "be", "been", "to", "of", "in", "on", "for", "with", "as", "by",
        "that", "this", "it", "its", "you", "your", "we", "our", "not", "no",
        "can", "will", "should", "must", "from", "at", "which", "when",
    }

    def _tokens(self, text: str) -> set[str]:
        words = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{2,}", text.lower())
        return {w for w in words if w not in self._STOP}

    def groundedness(self, answer: str, chunks: list[str]) -> Verdict:
        context = self._tokens(" ".join(chunks))
        claims = self._tokens(answer)
        if not claims:
            return Verdict(True, "no substantive claims to ground")

        unsupported = claims - context
        ratio = 1 - (len(unsupported) / len(claims))

        if ratio >= 0.6:
            return Verdict(True, f"{ratio:.0%} of content words appear in context")
        return Verdict(
            False,
            f"only {ratio:.0%} of content words appear in context; "
            f"unsupported: {sorted(unsupported)[:5]}",
        )

    def correctness(self, question: str, candidate: str, reference: str) -> Verdict:
        ref = self._tokens(reference)
        cand = self._tokens(candidate)
        if not ref:
            return Verdict(True, "no reference to compare")

        overlap = len(ref & cand) / len(ref)
        if overlap >= 0.4:
            return Verdict(True, f"{overlap:.0%} substance overlap with reference")
        return Verdict(False, f"only {overlap:.0%} substance overlap with reference")


class AnthropicJudge:
    """Real LLM-as-judge. Cheap model, strict rubric.

    Requires ANTHROPIC_API_KEY and the `anthropic` package.
    """

    name = "claude-judge"

    def __init__(self, model: str = "claude-haiku-4-5-20251001") -> None:
        import anthropic  # imported lazily so the offline path has no dependency

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model

    def _ask(self, prompt: str) -> Verdict:
        resp = self._client.messages.create(
            model=self._model,
            max_tokens=200,
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
        text = resp.content[0].text.strip()
        passed = text.upper().startswith("PASS")
        reason = text.split(":", 1)[1].strip() if ":" in text else text
        return Verdict(passed, reason)

    def groundedness(self, answer: str, chunks: list[str]) -> Verdict:
        return self._ask(
            GROUNDEDNESS_PROMPT.format(context="\n---\n".join(chunks), answer=answer)
        )

    def correctness(self, question: str, candidate: str, reference: str) -> Verdict:
        return self._ask(
            CORRECTNESS_PROMPT.format(
                question=question, reference=reference, candidate=candidate
            )
        )


def default_judge():
    """Use the real judge if a key is present, otherwise fall back offline.

    The safety properties (isolation, refusal) never touch the judge, so a
    missing key can never cause a P0 to be silently skipped.
    """
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return AnthropicJudge()
        except Exception:
            pass
    return OfflineJudge()
