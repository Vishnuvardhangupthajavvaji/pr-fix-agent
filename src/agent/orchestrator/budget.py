"""Run budget accounting."""

from dataclasses import dataclass, field
from time import monotonic

from agent.llm.client import TokenUsage


class BudgetExceeded(RuntimeError):
    """Raised when a run exceeds its configured resource budget."""


@dataclass
class Budget:
    """Enforce AGENTS.md tool, wall-time, and dollar limits.

    Prices are USD per million input/output tokens keyed by model ID.
    """

    prices: dict[str, tuple[float, float]]
    max_tool_calls: int = 30
    max_wall_seconds: float = 1200.0
    max_usd: float = 1.50
    started_at: float = field(default_factory=monotonic)
    tool_calls: int = 0
    cost_usd: float = 0.0

    def check(self) -> None:
        """Raise if elapsed time or accumulated cost has exceeded a limit."""
        if monotonic() - self.started_at > self.max_wall_seconds:
            raise BudgetExceeded("wall time budget exceeded")
        if self.cost_usd > self.max_usd:
            raise BudgetExceeded("USD budget exceeded")

    def record_tool_call(self) -> None:
        """Count one model-visible tool call and enforce its maximum."""
        self.tool_calls += 1
        if self.tool_calls > self.max_tool_calls:
            raise BudgetExceeded("tool call budget exceeded")
        self.check()

    def record_usage(self, model: str, usage: TokenUsage) -> None:
        """Charge token use at the configured model price.

        Raises: BudgetExceeded if this response crosses the USD limit.
        """
        input_price, output_price = self.prices.get(model, (0.0, 0.0))
        self.cost_usd += (
            usage.input_tokens * input_price + usage.output_tokens * output_price
        ) / 1_000_000
        self.check()
