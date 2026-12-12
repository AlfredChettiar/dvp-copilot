"""Replays a fixed list of turns. Used by tests so CI never calls an LLM."""

from __future__ import annotations

from . import AssistantTurn


class ScriptedBackend:
    name = "scripted"

    def __init__(self, turns: list[AssistantTurn]):
        self.turns = list(turns)
        self.seen: list[list[dict]] = []

    def chat(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        self.seen.append(list(messages))
        return self.turns.pop(0) if self.turns else AssistantTurn(content="(script ended)")
