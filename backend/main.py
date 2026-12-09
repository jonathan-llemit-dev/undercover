"""The UnderCover backend."""

import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import db as database
from backend import documents
from backend.models import Decision, Payment, Read, SignOff, Step

INSTRUCTIONS = database.ROOT / "agent" / "instructions.md"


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
    """Read the agent's instructions, as the agent is given them."""
    return {"text": INSTRUCTIONS.read_text(encoding="utf-8")}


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
