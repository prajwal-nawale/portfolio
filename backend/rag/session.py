"""
session.py
----------
Per-user chat session management with in-memory storage.

Why in-memory and not Redis?
-----------------------------
On Render's free tier you run a SINGLE instance (no horizontal scaling).
An in-memory store is therefore perfectly safe and costs nothing.
Sessions expire after SESSION_TTL_SECONDS of inactivity via a simple
timestamp check — no external service required.

If you ever move to a paid/multi-instance setup, swap _store for an
Upstash Redis client. The interface (_load / _save / clear_session) is
already abstracted so the rest of the code stays the same.

Memory strategy
---------------
LlamaIndex chat engines are not serialisable.  We store only the raw
message list [{role, content}, ...] and reconstruct a fresh
CondensePlusContextChatEngine with ChatMemoryBuffer pre-loaded on every
request.  This is lightweight and correct.
"""

import time
import logging
from typing import Optional

from llama_index.core import VectorStoreIndex
from llama_index.core.chat_engine.types import ChatMode
from llama_index.core.memory import ChatMemoryBuffer
from llama_index.core.llms import ChatMessage, MessageRole

from rag.engine import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SESSION_TTL = 1200      # 20 minutes of inactivity
MAX_SESSIONS = 200      # safety cap — evict oldest if exceeded

# ---------------------------------------------------------------------------
# In-memory store  {session_id: {"history": [...], "last_seen": float}}
# ---------------------------------------------------------------------------
_store: dict[str, dict] = {}


def _evict_expired() -> None:
    now = time.time()
    expired = [sid for sid, data in _store.items()
               if now - data["last_seen"] > SESSION_TTL]
    for sid in expired:
        del _store[sid]
    if expired:
        logger.info(f"Evicted {len(expired)} expired session(s).")


def _evict_oldest() -> None:
    """Drop the single oldest session when the cap is hit."""
    oldest = min(_store, key=lambda sid: _store[sid]["last_seen"])
    del _store[oldest]
    logger.info(f"Session cap hit — evicted oldest session: {oldest}")


def _load_history(session_id: str) -> list[dict]:
    _evict_expired()
    entry = _store.get(session_id)
    return entry["history"] if entry else []


def _save_history(session_id: str, history: list[dict]) -> None:
    if len(_store) >= MAX_SESSIONS and session_id not in _store:
        _evict_oldest()
    _store[session_id] = {
        "history": history,
        "last_seen": time.time()
    }


def clear_session(session_id: str) -> None:
    _store.pop(session_id, None)
    logger.info(f"[{session_id}] Session cleared.")


# ---------------------------------------------------------------------------
# Chat engine factory
# ---------------------------------------------------------------------------
def get_or_create_chat_engine(session_id: str, index: VectorStoreIndex):

    history_dicts = _load_history(session_id)

    chat_messages = [
        ChatMessage(
            role=MessageRole.USER if m["role"] == "user" else MessageRole.ASSISTANT,
            content=m["content"]
        )
        for m in history_dicts
    ]

    memory = ChatMemoryBuffer.from_defaults(
        chat_history=chat_messages,
        token_limit=3000
    )

    

    # system_prompt is a plain string here — correct for CondensePlusContextChatEngine
    engine = index.as_chat_engine(
        chat_mode=ChatMode.CONTEXT,   # 1 LLM call — retrieves context then answers
        memory=memory,
        system_prompt=SYSTEM_PROMPT,
        similarity_top_k=4,
        verbose=False
    )

    return _PersistingChatEngine(engine, session_id, history_dicts)


class _PersistingChatEngine:
    """
    Wraps CondensePlusContextChatEngine to auto-save history after each turn.
    """

    def __init__(self, engine, session_id: str, prior_history: list[dict]):
        self._engine = engine
        self._session_id = session_id
        self._history: list[dict] = list(prior_history)

    def chat(self, message: str):
        response = self._engine.chat(message)

        self._history.append({"role": "user",      "content": message})
        self._history.append({"role": "assistant",  "content": str(response)})

        _save_history(self._session_id, self._history)
        logger.info(
            f"[{self._session_id}] Turn saved. "
            f"History: {len(self._history)} messages."
        )
        return response