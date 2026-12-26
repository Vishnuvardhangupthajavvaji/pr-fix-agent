"""Gemini implementation of the provider-neutral LLM client."""

import os
import sys
import time
from typing import Any

from agent.llm.client import ContentBlock, LLMResponse, TokenUsage, ToolCall


class GeminiClient:
    """Call Gemini with bounded retries for transient provider failures."""

    def __init__(self, api_key: str | None = None, retries: int = 3) -> None:
        """Read the API key from the environment and configure retry count.

        Raises: RuntimeError when GEMINI_API_KEY is absent.
        """
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is required")
        self.api_key = key
        self.retries = retries

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        tool_schemas: list[dict[str, Any]],
    ) -> LLMResponse:
        """Generate content, retrying timeouts and transient provider errors.

        Raises: RuntimeError for a safety/refusal response or non-retriable provider error.
        """
        try:
            from google import genai
            from google.genai import types
        except ImportError as error:
            raise RuntimeError("google-genai is not installed") from error
        model = os.environ.get("PR_FIX_MODEL") or model
        client = genai.Client(
            api_key=self.api_key, http_options=types.HttpOptions(timeout=120_000)
        )
        system_messages = [m["content"] for m in messages if m["role"] == "system"]
        contents = [
            types.Content(
                role="model" if message["role"] == "assistant" else message["role"],
                parts=[types.Part(text=message["content"])],
            )
            for message in messages
            if message["role"] != "system"
        ]
        declarations = [types.FunctionDeclaration(**schema) for schema in tool_schemas]
        config = types.GenerateContentConfig(
            system_instruction="\n\n".join(system_messages)
            if system_messages
            else None,
            tools=[types.Tool(function_declarations=declarations)]
            if declarations
            else None,
        )
        attempts = min(self.retries, 3)
        for attempt in range(attempts):
            try:
                response = client.models.generate_content(
                    model=model, contents=contents, config=config
                )
                return self._normalize(response)
            except (
                Exception
            ) as error:  # SDK exposes provider exceptions inconsistently.
                status = getattr(error, "status_code", None)
                if status is None:
                    status = getattr(error, "code", None)
                retriable = (
                    isinstance(error, TimeoutError)
                    or any(
                        base.__name__ == "TimeoutException"
                        and base.__module__.split(".")[0] in {"httpx", "httpx2"}
                        for base in type(error).__mro__
                    )
                    or status in (429, 503, 504)
                )
                if not retriable or attempt + 1 == attempts:
                    raise RuntimeError(
                        f"Gemini request failed ({model}): {error}"
                    ) from error
                delay = 2 ** (attempt + 1)
                print(f"PR-Fix: Gemini retry in {delay}s", file=sys.stderr, flush=True)
                time.sleep(delay)
        raise RuntimeError("Gemini retry loop exhausted")

    def _normalize(self, response: Any) -> LLMResponse:
        """Normalize a Gemini response and reject safety/refusal completions."""
        prompt_feedback = getattr(response, "prompt_feedback", None)
        if prompt_feedback and getattr(prompt_feedback, "block_reason", None):
            raise RuntimeError("Gemini safety block")
        candidate = (getattr(response, "candidates", None) or [None])[0]
        if candidate is None:
            raise RuntimeError("Gemini returned no candidate")
        finish = str(getattr(candidate, "finish_reason", "STOP")).lower()
        if "safety" in finish or "recitation" in finish:
            raise RuntimeError("Gemini refusal or safety block")
        parts = getattr(getattr(candidate, "content", None), "parts", None) or []
        calls = [
            ToolCall(
                name=part.function_call.name,
                arguments=dict(part.function_call.args or {}),
            )
            for part in parts
            if getattr(part, "function_call", None)
        ]
        blocks = [
            ContentBlock(text=part.text)
            for part in parts
            if getattr(part, "text", None)
        ]
        metadata = getattr(response, "usage_metadata", None)
        usage = TokenUsage(
            input_tokens=int(getattr(metadata, "prompt_token_count", 0) or 0),
            output_tokens=int(getattr(metadata, "candidates_token_count", 0) or 0),
        )
        return LLMResponse(
            content=blocks, tool_calls=calls, usage=usage, stop_reason=finish
        )
