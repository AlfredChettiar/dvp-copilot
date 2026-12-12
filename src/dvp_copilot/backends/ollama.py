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


def problem(model: str = DEFAULT_MODEL) -> str | None:
    """Why the model cannot be used right now, in words an engineer can act on, or None when it is ready."""
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    try:
        names = {m.model for m in ollama.list().models}
    except ConnectionError:
        return (f"Ollama is not running (nothing answers at {host}). Start it from the Start menu (Ollama), or run "
                "`ollama serve` in a terminal, then reload this page.")  # fmt: skip
    if model not in names and f"{model}:latest" not in names:
        return f"Ollama is running, but the model {model} is not installed. Run `ollama pull {model}`, then reload."
    return None
