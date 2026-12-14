"""OpenAI-compatible chat client with tool calling, retries, and token/cost accounting."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]
    raw_arguments: str = ""
    parse_error: Optional[str] = None


@dataclass
class AssistantTurn:
    content: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def to_message(self) -> Dict[str, Any]:
        """The message to append to the conversation history (OpenAI format)."""
        msg: Dict[str, Any] = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            msg["tool_calls"] = [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.name, "arguments": tc.raw_arguments or json.dumps(tc.arguments)}}
                for tc in self.tool_calls
            ]
        return msg


class ChatModel(Protocol):
    def chat(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> AssistantTurn: ...


class OpenAICompatibleLLM:
    """Works with OpenAI, Groq, Together, OpenRouter, Gemini's OpenAI endpoint, Ollama, vLLM ..."""

    def __init__(self, model: str | None = None, base_url: str | None = None, api_key: str | None = None,
                 temperature: float = 0.0, max_tokens: int = 2000):
        from openai import OpenAI

        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        base_url = base_url or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
        api_key = api_key or os.getenv("LLM_API_KEY", "")
        if not api_key and "localhost" not in base_url and "127.0.0.1" not in base_url:
            raise RuntimeError("LLM_API_KEY is not set (copy .env.example to .env)")
        self.client = OpenAI(base_url=base_url, api_key=api_key or "local")
        self.temperature = temperature
        self.max_tokens = max_tokens
        # optional prices in USD per 1M tokens, for cost reporting
        self.price_in = float(os.getenv("PRICE_INPUT_PER_M", "0") or 0)
        self.price_out = float(os.getenv("PRICE_OUTPUT_PER_M", "0") or 0)

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.price_in + completion_tokens * self.price_out) / 1e6

    def chat(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> AssistantTurn:
        delay = 2.0
        for attempt in range(6):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model, messages=messages, tools=tools, tool_choice="auto",
                    temperature=self.temperature, max_tokens=self.max_tokens,
                )
                break
            except Exception as e:  # rate limit / overloaded / network
                if attempt == 5:
                    raise
                print(f"[llm] {type(e).__name__}: {str(e)[:120]} - retry in {delay:.0f}s")
                time.sleep(delay)
                delay = min(delay * 2, 60)
        msg = resp.choices[0].message
        calls = []
        for tc in msg.tool_calls or []:
            raw = tc.function.arguments or "{}"
            try:
                args, err = json.loads(raw), None
                if not isinstance(args, dict):
                    args, err = {}, "arguments must be a JSON object"
            except json.JSONDecodeError as e:
                args, err = {}, f"invalid JSON arguments: {e}"
            calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args, raw_arguments=raw, parse_error=err))
        usage = resp.usage
        return AssistantTurn(
            content=msg.content or "", tool_calls=calls,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )
