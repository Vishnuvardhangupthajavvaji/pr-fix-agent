"""Provider-neutral language-model contracts."""

from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class ContentBlock(BaseModel):
    """A typed piece of model output.

    Inputs: text and an optional MIME type. Errors: validation errors for invalid data.
    """

    type: Literal["text"] = "text"
    text: str


class ToolCall(BaseModel):
    """A model-requested tool invocation.

    Inputs: a tool name and JSON object arguments. Errors: validation errors for bad args.
    """

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class TokenUsage(BaseModel):
    """Token counts reported by a provider.

    Inputs: non-negative input and output token counts. Errors: validation errors.
    """

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class LLMResponse(BaseModel):
    """Normalized response returned by an LLM provider.

    Inputs: content, tool calls, usage, and a stop reason. Errors: validation errors.
    """

    content: list[ContentBlock] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    stop_reason: str = "stop"

    @property
    def text(self) -> str:
        """Return all textual blocks joined in their provider order."""
        return "".join(block.text for block in self.content)


class LLMClient(Protocol):
    """Request a completion without exposing provider-specific objects."""

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        tool_schemas: list[dict[str, Any]],
    ) -> LLMResponse:
        """Return a normalized completion for messages and JSON tool schemas."""
