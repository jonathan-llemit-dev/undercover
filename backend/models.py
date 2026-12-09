"""The shapes the API takes in."""

from typing import Literal

from pydantic import BaseModel, Field

TodoStatus = Literal["todo", "in_progress", "done", "left_for_handler"]


class Step(BaseModel):
    """One line of what the agent is doing on a claim."""

    message: str


class Read(BaseModel):
    """One section of a document the agent read while working a claim."""

    document: str
    section: str


class Decision(BaseModel):
    """The agent's decision on a claim."""

    decision: Literal["approve", "decline", "refer"]
    payout: float
    rationale: str
    policy_section: str


class SignOff(BaseModel):
    """A handler's sign-off on a payment over $1,000."""

    handler_id: str


class Payment(BaseModel):
    """The amount to pay on a claim."""

    amount: float


class RunStart(BaseModel):
    """The most claims a run may work."""

    cap: int = Field(gt=0)


class Failure(BaseModel):
    """What went wrong on a claim."""

    message: str


class Todo(BaseModel):
    """One item of a run's plan."""

    title: str
    status: TodoStatus


class Todos(BaseModel):
    """A run's to-do list, as the agent now sees it."""

    todos: list[Todo]


class RunClaim(BaseModel):
    """The claim a run is asked to take on."""

    claim_id: str


class Summary(BaseModel):
    """What a run did, for the handlers."""

    summary: str
