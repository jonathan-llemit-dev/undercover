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


def test_policy_wording_and_manual_are_listed_as_documents():
    response = client.get("/api/documents")
    assert response.status_code == 200
    contents = response.json()
    assert [document["id"] for document in contents] == [
        "policy_wording",
        "claims_manual",
    ]
    assert [len(document["sections"]) for document in contents] == [12, 14]
    assert contents[0]["sections"][2] == {"section": "3", "title": "Trip Delay"}
    assert contents[1]["sections"][8] == {"section": "9", "title": "Repeat claims"}


def test_one_document_is_listed_on_its_own():
    response = client.get("/api/documents/claims_manual")
    assert response.status_code == 200
    manual = response.json()
    assert manual["id"] == "claims_manual"
    assert manual["title"] == "Claims manual"
    assert len(manual["sections"]) == 14


def test_a_section_of_the_manual_is_read_on_its_own():
    response = client.get("/api/documents/claims_manual/sections/10")
    assert response.status_code == 200
    section = response.json()
    assert section["document"] == "claims_manual"
    assert section["section"] == "10"
    assert section["title"] == "Meals without receipts"
    assert section["text"].startswith("## 10. Meals without receipts")
    assert "$35 per traveler" in section["text"]


def test_a_section_of_the_wording_stops_at_the_next_heading():
    section = client.get("/api/documents/policy_wording/sections/3").json()
    assert section["text"].startswith("## 3. Trip Delay")
    assert "## 4. " not in section["text"]


def test_an_unknown_document_is_a_404():
    response = client.get("/api/documents/claims_manual_v2")
    assert response.status_code == 404
    assert response.json() == {"detail": "No document claims_manual_v2"}


def test_an_unknown_section_is_a_404():
    response = client.get("/api/documents/claims_manual/sections/99")
    assert response.status_code == 404
    assert response.json() == {"detail": "No section 99 of claims_manual"}


def test_a_claim_starts_with_no_reads():
    assert client.get("/api/claims/CLM-1001").json()["reads"] == []


def test_the_agent_has_two_sets_of_instructions():
    response = client.get("/api/instructions")
    assert response.status_code == 200
    instructions = response.json()
    assert instructions["queue"].startswith("# Running the queue")
    assert instructions["claim"].startswith("# Working a claim")
    assert "claims manual" in instructions["claim"]


def test_the_read_operations_are_listed():
    paths = app.openapi()["paths"]
    operations = {
        operation["operationId"]
        for methods in paths.values()
        for operation in methods.values()
    }
    assert {
        "health",
        "get_queue",
        "get_claim",
        "get_policy",
        "get_customer",
        "get_handlers",
        "get_documents",
        "get_document",
        "get_document_section",
    } <= operations
