"""Building both agents the same way: model, tools, prompt and retry policy."""

from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from agent import api
from agent.middleware import RetryModel, RetryTools


def build_agent(
    tools: list[BaseTool],
    prompt: str,
    llm: BaseChatModel | None = None,
) -> Any:
    """Build an agent with the harness both UnderCover agents share."""
    return create_agent(
        llm or api.model(),
        tools=tools,
        system_prompt=prompt,
        middleware=[RetryModel(), RetryTools()],
    )
