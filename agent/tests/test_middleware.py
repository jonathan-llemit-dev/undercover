"""The retry policy for model calls and tool calls."""

from types import SimpleNamespace
from typing import Any, cast

import pytest
from langchain.agents.middleware import ModelRequest, ToolCallRequest
from langchain_core.messages import ToolMessage

from agent.middleware import RetryModel, RetryTools

REQUEST = cast(ModelRequest[Any], object())


def test_the_model_is_tried_three_times_before_it_succeeds():
    calls: list[Any] = []

    def handler(request: Any) -> Any:
        calls.append(request)
        if len(calls) < 3:
            raise RuntimeError("The provider timed out")
        return "the reply"

    assert RetryModel().wrap_model_call(REQUEST, handler) == "the reply"
    assert len(calls) == 3


def test_the_model_is_given_up_on_after_three_failures():
    calls: list[Any] = []

    def handler(request: Any) -> Any:
        calls.append(request)
        raise RuntimeError("The provider timed out")

    with pytest.raises(RuntimeError):
        RetryModel().wrap_model_call(REQUEST, handler)
    assert len(calls) == 3


def tool_request(call_id: str) -> ToolCallRequest:
    """A tool call, as the middleware sees it."""
    return cast(
        ToolCallRequest,
        SimpleNamespace(tool_call={"name": "get_claim", "args": {}, "id": call_id}),
    )


def test_a_tool_that_fails_once_is_tried_again():
    calls: list[Any] = []

    def handler(request: Any) -> Any:
        calls.append(request)
        if len(calls) == 1:
            raise RuntimeError("The backend is down")
        return "the claim"

    assert RetryTools().wrap_tool_call(tool_request("7"), handler) == "the claim"
    assert len(calls) == 2


def test_a_tool_that_fails_twice_gives_its_error_to_the_model():
    calls: list[Any] = []

    def handler(request: Any) -> Any:
        calls.append(request)
        raise RuntimeError("The backend is down")

    message = RetryTools().wrap_tool_call(tool_request("7"), handler)
    assert isinstance(message, ToolMessage)
    assert message.tool_call_id == "7"
    assert message.content == "The tool failed: The backend is down"
    assert message.status == "error"
    assert len(calls) == 2
