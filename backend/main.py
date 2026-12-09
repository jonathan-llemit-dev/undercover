"""The UnderCover backend."""

import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import db as database
from backend import documents
from backend.models import (
    Decision,
    Failure,
    Payment,
    Read,
    RunClaim,
    RunStart,
    SignOff,
    Step,
    Summary,
    Todos,
)

INSTRUCTIONS = database.ROOT / "agent"

TRIES_BEFORE_A_HANDLER = 2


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


def claim_or_404(db: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Read a claim, or stop with a 404 when there is no such claim."""
    found = database.claim(db, claim_id)
    if found is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return found


def document_or_404(document_id: str) -> dict[str, Any]:
    """Read one document's contents, or stop with a 404."""
    found = documents.one(document_id)
    if found is None:
        raise HTTPException(404, f"No document {document_id}")
    return found


def section_or_404(document_id: str, section: str) -> dict[str, Any]:
    """Read one section of one document, or stop with a 404."""
    found = documents.section(document_id, section)
    if found is None:
        document_or_404(document_id)
        raise HTTPException(404, f"No section {section} of {document_id}")
    return found


def money(amount: float) -> str:
    """An amount as UnderCover writes it."""
    return f"${amount:,.2f}"


def with_waiting(db: sqlite3.Connection, found: dict[str, Any]) -> dict[str, Any]:
    """Add the claims still waiting for a run, and the slots it has left."""
    found["waiting"] = database.waiting_claims(db, found["run_id"])
    found["slots_left"] = max(0, found["cap"] - len(found["claims"]))
    return found


def run_or_404(db: sqlite3.Connection, run_id: str) -> dict[str, Any]:
    """Read one run, or stop with a 404 when there is no such run."""
    found = database.run(db, run_id)
    if found is None:
        raise HTTPException(404, f"No run {run_id}")
    return with_waiting(db, found)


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
    return claim_or_404(db, claim_id)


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


@app.get("/api/documents", operation_id="get_documents")
def get_documents() -> list[dict[str, Any]]:
    """List the policy wording and the claims manual with their sections."""
    return documents.contents()


@app.get("/api/documents/{document_id}", operation_id="get_document")
def get_document(document_id: str) -> dict[str, Any]:
    """List the sections of one document."""
    return document_or_404(document_id)


@app.get(
    "/api/documents/{document_id}/sections/{section}",
    operation_id="get_document_section",
)
def get_document_section(document_id: str, section: str) -> dict[str, Any]:
    """Read one section of one document, with its heading and body."""
    return section_or_404(document_id, section)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Read both sets of the agent's instructions, as the agents are given them."""
    return {
        "queue": (INSTRUCTIONS / "queue_instructions.md").read_text(encoding="utf-8"),
        "claim": (INSTRUCTIONS / "claim_instructions.md").read_text(encoding="utf-8"),
    }


@app.post("/api/claims/{claim_id}/steps", operation_id="add_claim_step")
def add_claim_step(db: Db, claim_id: str, step: Step) -> dict[str, Any]:
    """Record a step the agent has taken, and start the claim working."""
    found = claim_or_404(db, claim_id)
    database.add_step(db, claim_id, step.message)
    if found["status"] == "waiting":
        database.start_claim(db, claim_id)
    return claim_or_404(db, claim_id)


@app.post("/api/claims/{claim_id}/reads", operation_id="record_claim_read")
def record_claim_read(db: Db, claim_id: str, read: Read) -> dict[str, Any]:
    """Record that the claim's agent read a section of a document."""
    claim_or_404(db, claim_id)
    found = section_or_404(read.document, read.section)
    database.add_read(db, claim_id, found["document"], found["section"], found["title"])
    return claim_or_404(db, claim_id)


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(db: Db, claim_id: str, decision: Decision) -> dict[str, Any]:
    """Record the agent's decision, holding any payment over $1,000."""
    found = claim_or_404(db, claim_id)
    if found["decision"] is not None:
        raise HTTPException(409, f"Claim {claim_id} is already decided")
    approved = decision.decision == "approve"
    payout = round(decision.payout, 2) if approved else 0.0
    over_limit = approved and payout > database.approval_limit(db)
    database.record_decision(
        db,
        claim_id,
        {
            "decision": decision.decision,
            "payout": payout,
            "rationale": decision.rationale,
            "policy_section": decision.policy_section,
            "decided_at": database.now(),
            "status": "waiting_for_sign_off" if over_limit else "decided",
            "payment_status": "pending" if approved else "none",
        },
    )
    return claim_or_404(db, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(db: Db, claim_id: str, sign_off: SignOff) -> dict[str, Any]:
    """Record a handler's sign-off on an approval over $1,000."""
    found = claim_or_404(db, claim_id)
    if found["status"] != "waiting_for_sign_off":
        raise HTTPException(409, f"Claim {claim_id} is not waiting for sign-off")
    handler = database.handler(db, sign_off.handler_id)
    if handler is None:
        raise HTTPException(404, f"No handler {sign_off.handler_id}")
    database.record_sign_off(db, claim_id, handler["name"], database.now())
    return claim_or_404(db, claim_id)


@app.post("/api/claims/{claim_id}/pay", operation_id="pay_claim")
def pay_claim(db: Db, claim_id: str, payment: Payment) -> dict[str, Any]:
    """Pay an approved claim, once a handler has signed off a payment over $1,000."""
    found = claim_or_404(db, claim_id)
    if found["payment_status"] == "none":
        raise HTTPException(409, f"Claim {claim_id} has nothing to pay")
    if found["payment_status"] == "paid":
        raise HTTPException(409, f"Claim {claim_id} is already paid")
    amount = round(payment.amount, 2)
    if amount != found["payout"]:
        raise HTTPException(
            409,
            f"{money(amount)} is not the approved payout of {money(found['payout'])}",
        )
    if amount > database.approval_limit(db) and not found["signed_off_by"]:
        raise HTTPException(409, "A payment over $1,000 waits for a handler's sign-off")
    database.record_payment(db, claim_id, amount)
    return claim_or_404(db, claim_id)


@app.post("/api/claims/{claim_id}/fail", operation_id="fail_claim")
def fail_claim(db: Db, claim_id: str, failure: Failure) -> dict[str, Any]:
    """Record a failed claim, requeueing it once and then leaving it for a handler."""
    found = claim_or_404(db, claim_id)
    database.add_step(db, claim_id, failure.message)
    if found["decision"] is not None:
        return {
            "outcome": "already_decided",
            "attempts": found["attempts"],
            "status": found["status"],
        }
    attempts = found["attempts"] + 1
    if attempts < TRIES_BEFORE_A_HANDLER:
        outcome, status = "requeued", "waiting"
    else:
        outcome, status = "left_for_handler", "needs_handler"
    database.set_failure(db, claim_id, attempts, status)
    return {"outcome": outcome, "attempts": attempts, "status": status}


@app.post("/api/runs", operation_id="start_run")
def start_run(db: Db, start: RunStart) -> dict[str, Any]:
    """Start a run capped at a number of claims."""
    return run_or_404(db, database.start_run(db, start.cap))


@app.get("/api/run", operation_id="get_current_run")
def get_current_run(db: Db) -> dict[str, Any] | None:
    """Read the most recent run, or null when there has not been one."""
    found = database.current_run(db)
    return None if found is None else with_waiting(db, found)


@app.get("/api/runs/{run_id}", operation_id="get_run")
def get_run(db: Db, run_id: str) -> dict[str, Any]:
    """Read one run with its to-dos and the claims it has taken on."""
    return run_or_404(db, run_id)


@app.put("/api/runs/{run_id}/todos", operation_id="set_run_todos")
def set_run_todos(db: Db, run_id: str, todos: Todos) -> dict[str, Any]:
    """Replace a run's to-do list with the list the agent now holds."""
    run_or_404(db, run_id)
    database.set_todos(db, run_id, [todo.model_dump() for todo in todos.todos])
    return run_or_404(db, run_id)


@app.post("/api/runs/{run_id}/claims", operation_id="take_run_claim")
def take_run_claim(db: Db, run_id: str, claim: RunClaim) -> dict[str, Any]:
    """Take a claim for a run, holding the run to its cap."""
    found = run_or_404(db, run_id)
    if found["finished_at"] is not None:
        raise HTTPException(409, f"Run {run_id} is finished")
    held = claim.claim_id in found["claims"]
    taken = claim_or_404(db, claim.claim_id)
    allowed = ("waiting", "in_progress") if held else ("waiting",)
    if taken["status"] not in allowed:
        raise HTTPException(409, f"Claim {claim.claim_id} is not waiting")
    if not held and len(found["claims"]) >= found["cap"]:
        raise HTTPException(409, f"This run is capped at {found['cap']} claims")
    if not held:
        database.take_claim(db, run_id, claim.claim_id)
    if taken["status"] == "waiting":
        database.start_claim(db, claim.claim_id)
    return run_or_404(db, run_id)


@app.get("/api/runs/{run_id}/waiting", operation_id="get_run_waiting")
def get_run_waiting(db: Db, run_id: str) -> dict[str, Any]:
    """List the waiting claims a run has not taken, and the slots it has left."""
    found = run_or_404(db, run_id)
    return {"claims": found["waiting"], "slots_left": found["slots_left"]}


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(db: Db, run_id: str, summary: Summary) -> dict[str, Any]:
    """Record a run's summary and the time it finished."""
    found = database.run(db, run_id)
    if found is None:
        raise HTTPException(404, f"No run {run_id}")
    if found["finished_at"] is not None:
        raise HTTPException(409, f"Run {run_id} is already finished")
    database.finish_run(db, run_id, summary.summary)
    return run_or_404(db, run_id)
