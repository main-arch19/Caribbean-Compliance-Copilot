"""Offline stand-in for tiktoken's cl100k_base, used ONLY to size chunk windows.

CLAUDE.md pins cl100k_base, but this machine can't reach OpenAI's vocab host to
download it. The ingest chunker only needs a token COUNT (to build 700-token
windows with 100 overlap) and a reversible encode/decode so windows rebuild the
exact source text. This splits text on cl100k's own regex into whole pieces,
each counted as ~1 token. cl100k splits rare words into sub-pieces, so this
slightly undercounts — windows run modestly larger than 700 real tokens, never
smaller, which is safe. Retrieval and citations are unaffected (they operate on
the stored text, not tokens).

Drop-in: exposes .encode(str) -> list[str] and .decode(list[str]) -> str, so
the chunker's encode -> slice -> decode stays identical. Tokens are substrings
that concatenate back to the original, so decode is exact.
"""
import regex  # bundled with tiktoken's deps

# The cl100k_base pre-tokenization pattern (contractions, word-with-leading-
# space, runs of digits, punctuation, whitespace). Captures every character, so
# "".join(encode(s)) == s exactly.
_PAT = regex.compile(
    r"""'(?:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}+|\p{N}{1,3}| ?[^\s\p{L}\p{N}]++[\r\n]*|\s*[\r\n]|\s+(?!\S)|\s+""",
)


class OfflineEncoding:
    def encode(self, text: str) -> list[str]:
        return _PAT.findall(text)

    def decode(self, tokens: list[str]) -> str:
        return "".join(tokens)


def get_offline_encoding() -> OfflineEncoding:
    return OfflineEncoding()
