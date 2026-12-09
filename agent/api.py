"""The backend's API, the model and the instructions the agents are given."""

import os
from typing import Any

import httpx
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
REASONING_EFFORT = "low"


class Refused(Exception):
    """The backend refused a request, and said why."""


def client() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def model() -> ChatOpenAI:
    """Return DeepSeek Flash at low reasoning, or the model named in MODEL_NAME."""
    return ChatOpenAI(
        model=os.getenv("MODEL_NAME") or DEFAULT_MODEL,
        base_url=DEEPSEEK_BASE_URL,
        api_key=SecretStr(os.environ["DS_API_KEY"]),
        reasoning_effort=REASONING_EFFORT,
        timeout=120,
        max_retries=0,
    )


def _read(response: httpx.Response) -> Any:
    """Return what the backend sent, or raise the reason it refused."""
    if response.is_error:
        raise Refused(response.json().get("detail", response.reason_phrase))
    return response.json()


def get(path: str) -> Any:
    """Read one thing from the backend."""
    with client() as api:
        return _read(api.get(path))


def post(path: str, body: dict[str, Any]) -> Any:
    """Write one thing to the backend and return what it holds now."""
    with client() as api:
        return _read(api.post(path, json=body))


def put(path: str, body: dict[str, Any]) -> Any:
    """Replace one thing in the backend and return what it holds now."""
    with client() as api:
        return _read(api.put(path, json=body))


def instructions() -> dict[str, str]:
    """Read both sets of instructions, as the backend holds them."""
    found = get("/api/instructions")
    return {"queue": found["queue"], "claim": found["claim"]}
