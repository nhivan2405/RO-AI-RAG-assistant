"""Enforce per-request limits for hierarchical summary generation."""
from __future__ import annotations

from dataclasses import dataclass, field
from time import monotonic
from typing import Callable

from src.prompts.context_builder import ContextBundle


class SummaryBudgetExhausted(RuntimeError):
    """Signal that a summary request reached one of its configured limits."""


@dataclass
class SummaryBudget:
    max_calls: int
    max_seconds: int
    max_context_chars: int
    clock: Callable[[], float] | None = None
    calls: int = 0
    citation_repair_used: bool = False
    started_at: float = field(init=False)

    def __post_init__(self) -> None:
        self.started_at = self._now()

    def _now(self) -> float:
        return (self.clock or monotonic)()

    def ensure_time(self) -> int:
        remaining = self.max_seconds - (self._now() - self.started_at)
        if remaining < 1:
            raise SummaryBudgetExhausted("time_limit")
        return int(remaining)

    def start_call(self, context: ContextBundle, call_timeout: int) -> int:
        if self.calls >= self.max_calls:
            raise SummaryBudgetExhausted("call_limit")
        if len(context.text) > self.max_context_chars:
            raise SummaryBudgetExhausted("context_limit")
        remaining = self.ensure_time()
        self.calls += 1
        return min(call_timeout, remaining)

    def start_citation_repair(self, context: ContextBundle, call_timeout: int) -> int:
        if self.citation_repair_used:
            raise SummaryBudgetExhausted("citation_repair_limit")
        self.citation_repair_used = True
        return self.start_call(context, call_timeout)
