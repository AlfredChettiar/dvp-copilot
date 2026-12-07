"""Local model through Ollama's native tool calling. No API key."""

from __future__ import annotations

import os

import ollama

from . import AssistantTurn, ToolCall

DEFAULT_MODEL = os.environ.get("DVP_OLLAMA_MODEL", "qwen3:8b")


class OllamaBackend:
    def __init__(self, model: str = DEFAULT_MODEL, think: bool = False):
        self.model, self.think = model, think
        self.name = f"ollama:{model}"

    def chat(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        r = ollama.chat(
            model=self.model, messages=messages, tools=tools, think=self.think, options={"temperature": 0}
        )
        calls = [
            ToolCall(c.function.name, dict(c.function.arguments or {})) for c in r.message.tool_calls or []
        ]
        return AssistantTurn(content=r.message.content or "", tool_calls=calls)
