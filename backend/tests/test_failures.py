"""A failed claim: one retry, then a handler, and never a second decision."""

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def fail(claim_id: str, message: str = "Timed out waiting for the model") -> dict:
    response = client.post(f"/api/claims/{claim_id}/fail", json={"message": message})
    return {"status": response.status_code, "body": response.json()}


def decide(claim_id: str = "CLM-1020") -> None:
    client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": "approve",
            "payout": 240,
            "rationale": "Section 5 covers the theft.",
            "policy_section": "Section 5",
        },
    )


def test_a_claim_that_fails_once_goes_back_in_the_queue():
    result = fail("CLM-1001")
    assert result["status"] == 200
    assert result["body"] == {
        "outcome": "requeued",
        "attempts": 1,
        "status": "waiting",
    }
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["steps"][-1]["message"] == "Timed out waiting for the model"


def test_a_claim_that_fails_twice_is_left_for_a_handler():
    fail("CLM-1001")
    result = fail("CLM-1001")
    assert result["body"] == {
        "outcome": "left_for_handler",
        "attempts": 2,
        "status": "needs_handler",
    }
    assert client.get("/api/claims/CLM-1001").json()["status"] == "needs_handler"


def test_a_claim_left_for_a_handler_is_visible_and_out_of_the_runs_way():
    client.post("/api/runs", json={"cap": 5})
    fail("CLM-1001")
    fail("CLM-1001")
    queue = client.get("/api/queue").json()
    assert {claim["status"] for claim in queue if claim["claim_id"] == "CLM-1001"} == {
        "needs_handler"
    }
    waiting = client.get("/api/runs/RUN-1/waiting").json()["claims"]
    assert "CLM-1001" not in [claim["claim_id"] for claim in waiting]
    assert len(waiting) == 24


def test_a_claim_left_in_progress_by_a_dead_process_comes_back():
    client.post("/api/claims/CLM-1001/steps", json={"message": "Read the claim"})
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"
    result = fail("CLM-1001")
    assert result["body"]["status"] == "waiting"
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_a_decided_claim_is_left_alone():
    decide()
    result = fail("CLM-1020")
    assert result["status"] == 200
    assert result["body"] == {
        "outcome": "already_decided",
        "attempts": 0,
        "status": "decided",
    }
    claim = client.get("/api/claims/CLM-1020").json()
    assert claim["status"] == "decided"
    assert claim["decision"] == "approve"
    assert claim["payout"] == 240
    assert claim["payment_status"] == "pending"
    assert claim["steps"][-1]["message"] == "Timed out waiting for the model"


def test_a_decided_claim_cannot_be_decided_again_or_paid_twice():
    decide()
    second = client.post(
        "/api/claims/CLM-1020/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "rationale": "The wording excludes it.",
            "policy_section": "Section 9",
        },
    )
    assert second.status_code == 409
    assert (
        client.post("/api/claims/CLM-1020/pay", json={"amount": 240}).status_code == 200
    )
    assert (
        client.post("/api/claims/CLM-1020/pay", json={"amount": 240}).status_code == 409
    )


def test_a_failure_on_an_unknown_claim_is_a_404():
    result = fail("CLM-9999")
    assert result["status"] == 404
    assert result["body"] == {"detail": "No claim CLM-9999"}


def test_the_attempts_are_not_forgotten_by_a_later_run():
    fail("CLM-1001")
    client.post("/api/runs", json={"cap": 5})
    fail("CLM-1001")
    assert client.get("/api/claims/CLM-1001").json()["status"] == "needs_handler"
