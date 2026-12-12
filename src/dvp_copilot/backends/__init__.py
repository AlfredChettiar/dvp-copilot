"""LLM backends. Each turns (messages, tool schemas) into one AssistantTurn; the agent loop does the rest."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ToolCall:
    name: str
    arguments: dict


@dataclass
class AssistantTurn:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class Backend(Protocol):
    name: str

    def chat(self, messages: list[dict], tools: list[dict]) -> AssistantTurn: ...
