"""The read operations the agent and the dashboard use."""

import json

from fastapi.testclient import TestClient

from backend import db
from backend.main import app

client = TestClient(app)


def test_queue_lists_every_claim():
    response = client.get("/api/queue")
    assert response.status_code == 200
    claims = response.json()
    assert len(claims) == 25
    assert claims[0]["claim_id"] == "CLM-1001"
    assert claims[0]["customer_name"] == "Maya Patel"
    assert {claim["status"] for claim in claims} == {"waiting"}


def test_queue_holds_the_claims_in_the_file_and_nothing_else():
    file_ids = [
        claim["claim_id"]
        for claim in json.loads((db.DATA / "claims.json").read_text(encoding="utf-8"))
    ]
    claims = client.get("/api/queue").json()
    assert [claim["claim_id"] for claim in claims] == file_ids


def test_claim_comes_back_in_full():
    response = client.get("/api/claims/CLM-1001")
    assert response.status_code == 200
    claim = response.json()
    assert claim["claim_type"] == "trip_delay"
    assert claim["amount_claimed"] == 420.0
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["story"].startswith("My flight home from Rome")
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["steps"] == []


def test_unknown_claim_is_a_404():
    response = client.get("/api/claims/CLM-9999")
    assert response.status_code == 404
    assert response.json() == {"detail": "No claim CLM-9999"}


def test_policy_comes_back_with_its_trip():
    response = client.get("/api/policies/POL-2001")
    assert response.status_code == 200
    policy = response.json()
    assert policy["plan"] == "premium"
    assert policy["trip"]["destination"] == "Rome, Italy"
    assert policy["trip"]["returns_on"] == "2026-06-18"
    assert policy["travelers"] == ["Maya Patel"]


def test_unknown_policy_is_a_404():
    response = client.get("/api/policies/POL-9999")
    assert response.status_code == 404
    assert response.json() == {"detail": "No policy POL-9999"}


def test_customer_comes_back_with_claim_history():
    response = client.get("/api/customers/CUS-3001")
    assert response.status_code == 200
    customer = response.json()
    assert customer["name"] == "Maya Patel"
    assert len(customer["previous_claims"]) == 1
    assert customer["previous_claims"][0]["claim_id"] == "CLM-0412"


def test_unknown_customer_is_a_404():
    response = client.get("/api/customers/CUS-9999")
    assert response.status_code == 404
    assert response.json() == {"detail": "No customer CUS-9999"}


def test_handlers_are_listed():
    response = client.get("/api/handlers")
    assert response.status_code == 200
    handlers = response.json()
    assert len(handlers) == 3
    assert handlers[0]["name"] == "Dana Whitfield"


def test_policy_wording_is_served():
    response = client.get("/api/policy-wording")
    assert response.status_code == 200
    assert response.json()["text"].startswith(
        "# UnderCover Travel Insurance: Policy Wording"
    )


def test_every_operation_has_an_id_a_docstring_and_no_optional_inputs():
    paths = app.openapi()["paths"]
    operations = [
        operation for methods in paths.values() for operation in methods.values()
    ]
    assert len(operations) == 7
    for operation in operations:
        assert operation["operationId"]
        assert operation["description"].endswith(".")
        assert "\n" not in operation["description"]
        query = [
            parameter
            for parameter in operation.get("parameters", [])
            if parameter["in"] == "query"
        ]
        assert query == []
