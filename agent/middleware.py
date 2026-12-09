"""The retry policy for model calls and tool calls, in one place."""

import time
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage

ATTEMPTS = 3
BACKOFF_SECONDS = 0.2


class RetryModel(AgentMiddleware):
    """Retry a model call that raises, and give up after three attempts."""

    def wrap_model_call(self, request, handler) -> Any:
        """Try the model again after a timeout or a provider error."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return handler(request)
            except Exception:
                if attempt == ATTEMPTS:
                    raise
                time.sleep(BACKOFF_SECONDS)


class RetryTools(AgentMiddleware):
    """Try a tool twice, then give the error back to the model."""

    def wrap_tool_call(self, request, handler):
        """Retry a failed tool once, then return its error as a tool message."""
        try:
            return handler(request)
        except Exception:
            try:
                return handler(request)
            except Exception as error:
                return ToolMessage(
                    content=f"The tool failed: {error}",
                    tool_call_id=request.tool_call["id"],
                    status="error",
                )
