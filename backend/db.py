"""The UnderCover database: its schema, its seed data and its queries."""

import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DB_PATH = (
    Path(os.environ["UNDERCOVER_DB"])
    if "UNDERCOVER_DB" in os.environ
    else DATA / "undercover.db"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handlers (
    handler_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    email TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    address TEXT NOT NULL,
    customer_since TEXT NOT NULL,
    previous_claims TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    plan TEXT NOT NULL,
    add_ons TEXT NOT NULL,
    purchased_on TEXT NOT NULL,
    sold_through TEXT NOT NULL,
    trip TEXT NOT NULL,
    travelers TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    claim_type TEXT NOT NULL,
    submitted_on TEXT NOT NULL,
    incident_date TEXT NOT NULL,
    incident_location TEXT NOT NULL,
    summary TEXT NOT NULL,
    story TEXT NOT NULL,
    amount_claimed REAL NOT NULL,
    items TEXT NOT NULL,
    documents TEXT NOT NULL,
    status TEXT NOT NULL,
    decision TEXT,
    payout REAL,
    rationale TEXT,
    policy_section TEXT,
    decided_at TEXT,
    payment_status TEXT NOT NULL,
    paid_amount REAL,
    signed_off_by TEXT,
    signed_off_at TEXT,
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS claim_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    at TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claim_reads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    at TEXT NOT NULL,
    document TEXT NOT NULL,
    section TEXT NOT NULL,
    title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    cap INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    summary TEXT
);
CREATE TABLE IF NOT EXISTS run_todos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    claim_id TEXT NOT NULL
);
"""


DROP_TABLES = """
DROP TABLE IF EXISTS run_claims;
DROP TABLE IF EXISTS run_todos;
DROP TABLE IF EXISTS runs;
DROP TABLE IF EXISTS claim_reads;
DROP TABLE IF EXISTS claim_steps;
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS handlers;
DROP TABLE IF EXISTS settings;
"""


def connect() -> sqlite3.Connection:
    """Open a connection to the database, creating it if it is missing."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def _read(name: str) -> Any:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def load(db: sqlite3.Connection) -> dict[str, int]:
    """Load the files in data/ into an empty database and return the counts."""
    claims = _read("claims.json")
    policies = _read("policies.json")
    customers = _read("customers.json")
    handlers = _read("handlers.json")
    company = _read("company.json")

    db.executemany(
        "INSERT INTO handlers VALUES (?, ?, ?, ?)",
        [(h["handler_id"], h["name"], h["role"], h["email"]) for h in handlers],
    )
    db.executemany(
        "INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                c["customer_id"],
                c["name"],
                c["email"],
                c["phone"],
                c["date_of_birth"],
                json.dumps(c["address"]),
                c["customer_since"],
                json.dumps(c["previous_claims"]),
            )
            for c in customers
        ],
    )
    db.executemany(
        "INSERT INTO policies VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                p["policy_id"],
                p["customer_id"],
                p["plan"],
                json.dumps(p["add_ons"]),
                p["purchased_on"],
                p["sold_through"],
                json.dumps(p["trip"]),
                json.dumps(p["travelers"]),
                p["status"],
            )
            for p in policies
        ],
    )
    db.executemany(
        "INSERT INTO claims (claim_id, policy_id, customer_id, claim_type, "
        "submitted_on, incident_date, incident_location, summary, story, "
        "amount_claimed, items, documents, status, payment_status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'waiting', 'none')",
        [
            (
                c["claim_id"],
                c["policy_id"],
                c["customer_id"],
                c["claim_type"],
                c["submitted_on"],
                c["incident_date"],
                c["incident_location"],
                c["summary"],
                c["story"],
                c["amount_claimed"],
                json.dumps(c["items"]),
                json.dumps(c["documents"]),
            )
            for c in claims
        ],
    )
    db.executemany(
        "INSERT INTO settings VALUES (?, ?)",
        [
            ("payout_approval_limit", str(company["payout_approval_limit"])),
            ("currency", company["currency"]),
        ],
    )
    return {
        "claims": len(claims),
        "policies": len(policies),
        "customers": len(customers),
        "handlers": len(handlers),
    }


def init() -> None:
    """Create the database and fill it from data/ the first time it runs."""
    db = connect()
    with db:
        db.executescript(SCHEMA)
        empty = db.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 0
        if empty:
            load(db)
    db.close()


def reset() -> dict[str, int]:
    """Empty the database, rebuild it from data/ and return the counts."""
    db = connect()
    with db:
        db.executescript(DROP_TABLES + SCHEMA)
        counts = load(db)
    db.close()
    return counts


def _parse_claim(row: sqlite3.Row) -> dict[str, Any]:
    claim = dict(row)
    claim["items"] = json.loads(claim.pop("items"))
    claim["documents"] = json.loads(claim.pop("documents"))
    return claim


def queue(db: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every claim in the queue, with the customer's name, in claim id order."""
    rows = db.execute(
        "SELECT claims.claim_id, claims.customer_id, customers.name AS customer_name, "
        "claims.claim_type, claims.submitted_on, claims.summary, "
        "claims.amount_claimed, claims.status "
        "FROM claims JOIN customers ON claims.customer_id = customers.customer_id "
        "ORDER BY claims.claim_id"
    ).fetchall()
    return [dict(row) for row in rows]


def claim(db: sqlite3.Connection, claim_id: str) -> dict[str, Any] | None:
    """One claim in full, or None when there is no such claim."""
    row = db.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
    if row is None:
        return None
    found = _parse_claim(row)
    found["steps"] = steps(db, claim_id)
    found["reads"] = reads(db, claim_id)
    return found


def steps(db: sqlite3.Connection, claim_id: str) -> list[dict[str, Any]]:
    """The steps the agent has recorded on a claim, in order."""
    rows = db.execute(
        "SELECT id AS seq, at, message FROM claim_steps WHERE claim_id = ? ORDER BY id",
        (claim_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def reads(db: sqlite3.Connection, claim_id: str) -> list[dict[str, Any]]:
    """The sections of the documents the agent has read, in the order it read them."""
    rows = db.execute(
        "SELECT at, document, section, title FROM claim_reads "
        "WHERE claim_id = ? ORDER BY id",
        (claim_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def policy(db: sqlite3.Connection, policy_id: str) -> dict[str, Any] | None:
    """One policy with its add-ons, trip and travelers, or None."""
    row = db.execute(
        "SELECT * FROM policies WHERE policy_id = ?", (policy_id,)
    ).fetchone()
    if row is None:
        return None
    found = dict(row)
    for field in ("add_ons", "trip", "travelers"):
        found[field] = json.loads(found[field])
    return found


def customer(db: sqlite3.Connection, customer_id: str) -> dict[str, Any] | None:
    """One customer with their address and claim history, or None."""
    row = db.execute(
        "SELECT * FROM customers WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    if row is None:
        return None
    found = dict(row)
    for field in ("address", "previous_claims"):
        found[field] = json.loads(found[field])
    return found


def handlers(db: sqlite3.Connection) -> list[dict[str, Any]]:
    """The claims handlers who can sign off a payment."""
    rows = db.execute("SELECT * FROM handlers ORDER BY handler_id").fetchall()
    return [dict(row) for row in rows]


def setting(db: sqlite3.Connection, key: str) -> str:
    """One company setting, such as the payout approval limit."""
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return str(row["value"])


def handler(db: sqlite3.Connection, handler_id: str) -> dict[str, Any] | None:
    """One claims handler, or None when there is no such handler."""
    row = db.execute(
        "SELECT * FROM handlers WHERE handler_id = ?", (handler_id,)
    ).fetchone()
    return dict(row) if row is not None else None


def approval_limit(db: sqlite3.Connection) -> float:
    """The payout above which a handler has to sign off."""
    return float(setting(db, "payout_approval_limit"))


def now() -> str:
    """The current time, as the database stores it."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def add_step(db: sqlite3.Connection, claim_id: str, message: str) -> None:
    """Append a step to a claim's log."""
    with db:
        db.execute(
            "INSERT INTO claim_steps (claim_id, at, message) VALUES (?, ?, ?)",
            (claim_id, now(), message),
        )


def add_read(
    db: sqlite3.Connection, claim_id: str, document: str, section: str, title: str
) -> None:
    """Record that a claim's agent read one section of a document."""
    with db:
        db.execute(
            "INSERT INTO claim_reads (claim_id, at, document, section, title) "
            "VALUES (?, ?, ?, ?, ?)",
            (claim_id, now(), document, section, title),
        )


def start_claim(db: sqlite3.Connection, claim_id: str) -> None:
    """Move a waiting claim to in progress."""
    with db:
        db.execute(
            "UPDATE claims SET status = 'in_progress' "
            "WHERE claim_id = ? AND status = 'waiting'",
            (claim_id,),
        )


def record_decision(
    db: sqlite3.Connection, claim_id: str, values: dict[str, Any]
) -> None:
    """Store a decision, the status it puts the claim in and its payment state."""
    with db:
        db.execute(
            "UPDATE claims SET decision = ?, payout = ?, rationale = ?, "
            "policy_section = ?, decided_at = ?, status = ?, payment_status = ? "
            "WHERE claim_id = ?",
            (
                values["decision"],
                values["payout"],
                values["rationale"],
                values["policy_section"],
                values["decided_at"],
                values["status"],
                values["payment_status"],
                claim_id,
            ),
        )


def record_sign_off(
    db: sqlite3.Connection, claim_id: str, handler_name: str, at: str
) -> None:
    """Record a handler's sign-off and decide the claim."""
    with db:
        db.execute(
            "UPDATE claims SET signed_off_by = ?, signed_off_at = ?, "
            "status = 'decided' WHERE claim_id = ?",
            (handler_name, at, claim_id),
        )


def record_payment(db: sqlite3.Connection, claim_id: str, amount: float) -> None:
    """Mark an approved claim paid."""
    with db:
        db.execute(
            "UPDATE claims SET payment_status = 'paid', paid_amount = ? "
            "WHERE claim_id = ?",
            (amount, claim_id),
        )


def set_failure(
    db: sqlite3.Connection, claim_id: str, attempts: int, status: str
) -> None:
    """Count a failure against a claim and put it where the budget says."""
    with db:
        db.execute(
            "UPDATE claims SET attempts = ?, status = ? WHERE claim_id = ?",
            (attempts, status, claim_id),
        )


def start_run(db: sqlite3.Connection, cap: int) -> str:
    """Start a run capped at a number of claims, and return its id."""
    with db:
        number = db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] + 1
        run_id = f"RUN-{number}"
        db.execute(
            "INSERT INTO runs (run_id, cap, started_at) VALUES (?, ?, ?)",
            (run_id, cap, now()),
        )
    return run_id


def run(db: sqlite3.Connection, run_id: str) -> dict[str, Any] | None:
    """One run with its to-dos and the claims it has taken on."""
    row = db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        return None
    found = dict(row)
    found["todos"] = [
        dict(todo)
        for todo in db.execute(
            "SELECT title, status FROM run_todos WHERE run_id = ? ORDER BY id",
            (run_id,),
        ).fetchall()
    ]
    found["claims"] = [
        taken["claim_id"]
        for taken in db.execute(
            "SELECT claim_id FROM run_claims WHERE run_id = ? ORDER BY id",
            (run_id,),
        ).fetchall()
    ]
    return found


def current_run(db: sqlite3.Connection) -> dict[str, Any] | None:
    """The most recent run, or None when there has not been one."""
    row = db.execute("SELECT run_id FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
    return None if row is None else run(db, row["run_id"])


def set_todos(db: sqlite3.Connection, run_id: str, todos: list[dict[str, Any]]) -> None:
    """Replace a run's to-do list with the one the agent now holds."""
    with db:
        db.execute("DELETE FROM run_todos WHERE run_id = ?", (run_id,))
        db.executemany(
            "INSERT INTO run_todos (run_id, title, status) VALUES (?, ?, ?)",
            [(run_id, todo["title"], todo["status"]) for todo in todos],
        )


def take_claim(db: sqlite3.Connection, run_id: str, claim_id: str) -> None:
    """Record that a run has taken on a claim."""
    with db:
        db.execute(
            "INSERT INTO run_claims (run_id, claim_id) VALUES (?, ?)",
            (run_id, claim_id),
        )


def waiting_claims(db: sqlite3.Connection, run_id: str) -> list[dict[str, Any]]:
    """The waiting claims the run has not taken, in queue order."""
    rows = db.execute(
        "SELECT claims.claim_id, claims.customer_id, customers.name AS customer_name, "
        "claims.claim_type, claims.submitted_on, claims.summary, "
        "claims.amount_claimed, claims.status "
        "FROM claims JOIN customers ON claims.customer_id = customers.customer_id "
        "WHERE claims.status = 'waiting' AND claims.claim_id NOT IN "
        "(SELECT claim_id FROM run_claims WHERE run_id = ?) "
        "ORDER BY claims.claim_id",
        (run_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def finish_run(db: sqlite3.Connection, run_id: str, summary: str) -> None:
    """Record a run's summary and the time it finished."""
    with db:
        db.execute(
            "UPDATE runs SET finished_at = ?, summary = ? WHERE run_id = ?",
            (now(), summary, run_id),
        )
