"""The seed data lands in the database once, and once only."""

import json

from backend import db


def test_reset_loads_the_seed_data():
    counts = db.reset()
    assert counts == {
        "claims": 25,
        "policies": 50,
        "customers": 49,
        "handlers": 3,
    }


def test_reset_replaces_a_database_that_is_already_seeded():
    connection = db.connect()
    connection.execute("UPDATE claims SET status = 'decided'")
    connection.commit()
    connection.close()

    db.reset()

    connection = db.connect()
    statuses = {
        row["status"] for row in connection.execute("SELECT status FROM claims")
    }
    connection.close()
    assert statuses == {"waiting"}


def test_init_leaves_a_seeded_database_alone():
    connection = db.connect()
    before = connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    connection.close()

    db.init()

    connection = db.connect()
    after = connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    connection.close()
    assert after == before


def test_init_seeds_a_database_that_does_not_exist_yet():
    db.DB_PATH.unlink()

    db.init()

    connection = db.connect()
    claims = connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    connection.close()
    assert claims == 25


def test_the_seed_holds_the_claims_in_the_file():
    file_ids = [
        claim["claim_id"]
        for claim in json.loads((db.DATA / "claims.json").read_text(encoding="utf-8"))
    ]
    connection = db.connect()
    rows = connection.execute(
        "SELECT claim_id FROM claims ORDER BY claim_id"
    ).fetchall()
    connection.close()
    assert [row["claim_id"] for row in rows] == file_ids


def test_reset_runs_while_the_backend_holds_a_connection():
    held = db.connect()

    counts = db.reset()

    assert counts["claims"] == 25
    assert len(db.queue(held)) == 25
    held.close()
