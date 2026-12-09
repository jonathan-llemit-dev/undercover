"""The shapes the API takes in."""

from typing import Literal

from pydantic import BaseModel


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
