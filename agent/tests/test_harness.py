"""The harness: one place that gives every agent the same model, tools and retries."""

from typing import Any, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from agent import harness
from agent.middleware import RetryModel, RetryTools


def test_the_harness_gives_an_agent_the_tools_the_prompt_and_the_retries(
    monkeypatch,
):
    seen: dict[str, Any] = {}

    def fake_create_agent(
        model: Any, *, tools: Any, system_prompt: Any, middleware: Any
    ) -> str:
        seen.update(
            {
                "model": model,
                "tools": tools,
                "prompt": system_prompt,
                "middleware": middleware,
            }
        )
        return "the agent"

    monkeypatch.setattr(harness, "create_agent", fake_create_agent)
    monkeypatch.setattr(harness.api, "model", lambda: "the default model")
    built = harness.build_agent(cast(list[BaseTool], ["a tool"]), "the prompt")
    assert built == "the agent"
    assert seen["model"] == "the default model"
    assert seen["tools"] == ["a tool"]
    assert seen["prompt"] == "the prompt"
    assert [type(middleware) for middleware in seen["middleware"]] == [
        RetryModel,
        RetryTools,
    ]


def test_the_harness_uses_the_model_it_is_given(monkeypatch):
    seen: dict[str, Any] = {}

    def fake_create_agent(model: Any, **options: Any) -> str:
        seen["model"] = model
        return "the agent"

    monkeypatch.setattr(harness, "create_agent", fake_create_agent)
    monkeypatch.setattr(harness.api, "model", lambda: "the default model")
    given = cast(BaseChatModel, "the given model")
    harness.build_agent([], "the prompt", given)
    assert seen["model"] == "the given model"
