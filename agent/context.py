"""
Context-window management.

An agent's history grows with every tool call; a few file reads and test logs can
fill the context window and make the model slow, expensive and confused. Strategy:

  * every observation is already truncated (head + tail) by the tools
  * the most recent `keep_recent` tool outputs are kept in full
  * older tool outputs are replaced by a one-line stub once the history exceeds the
    character budget - the assistant messages (the agent's reasoning and its actions)
    are kept, so the model still knows what it did and why
"""

from __future__ import annotations

from typing import Any, Dict, List

STUB_PREFIX = "[old output removed to save context"


def estimate_tokens(messages: List[Dict[str, Any]]) -> int:
    """Rough estimate: ~4 characters per token for English and code."""
    chars = 0
    for m in messages:
        chars += len(m.get("content") or "")
        for tc in m.get("tool_calls", []) or []:
            chars += len(tc["function"]["arguments"])
    return chars // 4


def compress_history(messages: List[Dict[str, Any]], max_tokens: int = 24000, keep_recent: int = 6) -> int:
    """Shrink old tool outputs in place. Returns how many messages were compressed."""
    if estimate_tokens(messages) <= max_tokens:
        return 0
    tool_idx = [i for i, m in enumerate(messages) if m["role"] == "tool"]
    compressed = 0
    for i in tool_idx[:-keep_recent] if keep_recent else tool_idx:
        content = messages[i]["content"] or ""
        if content.startswith(STUB_PREFIX):
            continue
        first_line = content.splitlines()[0][:150] if content else ""
        messages[i]["content"] = f"{STUB_PREFIX}; it began with: {first_line!r}]"
        compressed += 1
        if estimate_tokens(messages) <= max_tokens:
            break
    return compressed
