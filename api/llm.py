"""LLM answering with grounded, verifiable citations.

The model answers ONLY from numbered excerpts and cites excerpt NUMBERS plus a
short exact quote (CLAUDE.md). After the call, every quote is checked to appear
verbatim in the excerpt it points to (after lowercasing + whitespace collapse);
a covered answer must carry at least one citation. On failure we send one
correction and retry; if still invalid, return None so the endpoint refuses.
"""
import re

from api.clients import CHAT, get_chat_client
from api.retrieval.base import Chunk
from api.schemas import LLMAnswer

SYSTEM = (
    "You are a Jamaican regulatory-compliance assistant. Answer ONLY using the "
    "numbered excerpts provided. Cite your sources by excerpt NUMBER only; never "
    "name documents or page numbers in your answer or citations. Each citation "
    "must include an exact quote, copied verbatim from that excerpt, under 25 "
    "words. If the excerpts do not cover the question, return covered=false with "
    "an empty answer and no citations. Use no outside knowledge. Give no legal "
    "advice. Respond with JSON only, matching: "
    '{"covered": bool, "answer": str, '
    '"citations": [{"chunk": int, "quote": str}], '
    '"confidence": "high"|"medium"|"low"}.'
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _build_user(question: str, chunks: list[Chunk]) -> str:
    lines = [f"Question: {question}", "", "Excerpts:"]
    for n, c in enumerate(chunks, start=1):
        lines.append(f"[{n}] {c.title}, page {c.page}\n{c.content}")
    return "\n\n".join(lines)


def _validate(ans: LLMAnswer, chunks: list[Chunk]) -> str | None:
    """Return an error string if invalid, else None."""
    if ans.covered and not ans.citations:
        return "covered is true but there are no citations"
    for cit in ans.citations:
        if not (1 <= cit.chunk <= len(chunks)):
            return f"citation chunk {cit.chunk} is out of range 1..{len(chunks)}"
        excerpt = _norm(chunks[cit.chunk - 1].content)
        if _norm(cit.quote) not in excerpt:
            return (
                f"quote for excerpt {cit.chunk} is not found verbatim; "
                "copy it exactly from that excerpt or set covered=false"
            )
    return None


def answer(question: str, chunks: list[Chunk]) -> LLMAnswer | None:
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": _build_user(question, chunks)},
    ]

    for attempt in range(2):  # initial + one correction retry
        resp = get_chat_client().chat.completions.create(
            model=CHAT,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0,
        )
        raw = resp.choices[0].message.content
        try:
            ans = LLMAnswer.model_validate_json(raw)
        except Exception as e:
            err = f"response did not match the required schema: {e}"
        else:
            err = _validate(ans, chunks)
            if err is None:
                return ans

        # Append model's reply + a correction, then retry once.
        messages.append({"role": "assistant", "content": raw})
        messages.append({
            "role": "user",
            "content": f"That response was invalid: {err}. Fix it and return JSON only.",
        })

    return None
