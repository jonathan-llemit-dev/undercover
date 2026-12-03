"""The UnderCover backend."""

import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import db as database


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepare the database when the backend starts."""
    database.init()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def connection() -> Iterator[sqlite3.Connection]:
    """Open a database connection for one request."""
    db = database.connect()
    try:
        yield db
    finally:
        db.close()


Db = Annotated[sqlite3.Connection, Depends(connection)]


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/queue", operation_id="get_queue")
def get_queue(db: Db) -> list[dict[str, Any]]:
    """List every claim in the queue with where it stands."""
    return database.queue(db)


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(db: Db, claim_id: str) -> dict[str, Any]:
    """Read one claim in full, with its decision and its steps."""
    found = database.claim(db, claim_id)
    if found is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return found


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(db: Db, policy_id: str) -> dict[str, Any]:
    """Read one policy with its add-ons, trip and travelers."""
    found = database.policy(db, policy_id)
    if found is None:
        raise HTTPException(404, f"No policy {policy_id}")
    return found


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(db: Db, customer_id: str) -> dict[str, Any]:
    """Read one customer with their address and claim history."""
    found = database.customer(db, customer_id)
    if found is None:
        raise HTTPException(404, f"No customer {customer_id}")
    return found


@app.get("/api/handlers", operation_id="get_handlers")
def get_handlers(db: Db) -> list[dict[str, Any]]:
    """List the claims handlers who can sign off a payment."""
    return database.handlers(db)


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Read the policy wording the agent decides from."""
    wording = database.DATA / "policy_wording.md"
    return {"text": wording.read_text(encoding="utf-8")}
