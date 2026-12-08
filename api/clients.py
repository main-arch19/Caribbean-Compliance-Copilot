"""Provider factory for embedding + chat clients.

One place decides which backend serves embeddings and chat, so the retriever,
the answerer and the eval judge all agree. Two providers:

- azure (RETRIEVER=azure): a single AzureOpenAI client; EMBED/CHAT are Azure
  *deployment* names (the API uses deployment names in place of model names).
- otherwise (pg / OpenAI-compatible): two independent clients so embeddings and
  chat can point at different endpoints (e.g. a free local LLM for chat while
  OpenAI serves the 1536-dim embeddings). EMBED_*/LLM_* override the shared
  OPENAI_*.

Clients are built lazily (first use), so importing this module never requires a
key — the app can import and the retriever can be chosen before any credential
is set. openai>=3 raises at construction if no credential is resolvable, so we
only build when a call actually needs the client.

Exports: EMBED, CHAT (model/deployment names, resolved at import), and
get_embed_client() / get_chat_client() (cached, built on first call).
"""
import os
from functools import lru_cache

from openai import AzureOpenAI, OpenAI

PROVIDER = os.getenv("RETRIEVER", "pg")

if PROVIDER == "azure":
    EMBED = os.environ["AZURE_EMBED_DEPLOYMENT"]
    CHAT = os.environ["AZURE_CHAT_DEPLOYMENT"]
else:
    EMBED = os.environ["EMBED_MODEL"]
    CHAT = os.environ["LLM_MODEL"]


def _azure():
    return AzureOpenAI(
        azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_KEY"],
        api_version=os.environ["AZURE_OPENAI_API_VERSION"],
    )


def _openai(base_env, key_env):
    """Build an OpenAI client; dedicated *_BASE_URL/*_API_KEY override OPENAI_*."""
    base_url = os.environ.get(base_env) or os.environ.get("OPENAI_BASE_URL") or None
    api_key = os.environ.get(key_env) or os.environ.get("OPENAI_API_KEY")
    # Bound each request so one slow/hung call can't stall a batch run forever;
    # cap retries so a 429 backoff storm (Groq free tier) fails fast instead.
    kwargs = {"timeout": 60.0, "max_retries": 8}
    if base_url:  # omit when unset; openai>=3 mishandles base_url="" / None
        kwargs["base_url"] = base_url
    if api_key:  # omit when unset so the SDK reads OPENAI_API_KEY from env
        kwargs["api_key"] = api_key
    return OpenAI(**kwargs)


@lru_cache(maxsize=1)
def get_embed_client():
    return _azure() if PROVIDER == "azure" else _openai("EMBED_BASE_URL", "EMBED_API_KEY")


@lru_cache(maxsize=1)
def get_chat_client():
    return _azure() if PROVIDER == "azure" else _openai("LLM_BASE_URL", "LLM_API_KEY")
