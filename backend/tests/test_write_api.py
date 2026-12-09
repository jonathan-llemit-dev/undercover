"""Steps, decisions, sign-off and the rule on payments over $1,000."""

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from backend import db
from backend.main import app

client = TestClient(app)


def decide(
    claim_id: str,
    decision: str,
    payout: float,
    rationale: str = "The policy wording covers this claim.",
    policy_section: str = "Section 5, Baggage and Personal Effects",
) -> dict:
    response = client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "rationale": rationale,
            "policy_section": policy_section,
        },
    )
    return {"status": response.status_code, "claim": response.json()}


def pay(claim_id: str, amount: float) -> dict:
    response = client.post(f"/api/claims/{claim_id}/pay", json={"amount": amount})
    return {"status": response.status_code, "claim": response.json()}


def test_a_step_starts_a_waiting_claim():
    response = client.post(
        "/api/claims/CLM-1001/steps", json={"message": "Read the policy wording"}
    )
    assert response.status_code == 200
    claim = response.json()
    assert claim["status"] == "in_progress"
    assert [step["message"] for step in claim["steps"]] == ["Read the policy wording"]


def test_steps_keep_the_order_they_were_written_in():
    for message in ("Read the claim", "Read the policy", "Read the policy wording"):
        client.post("/api/claims/CLM-1001/steps", json={"message": message})
    claim = client.get("/api/claims/CLM-1001").json()
    assert [step["seq"] for step in claim["steps"]] == [1, 2, 3]
    assert claim["steps"][-1]["message"] == "Read the policy wording"


def test_a_step_on_an_unknown_claim_is_a_404():
    response = client.post("/api/claims/CLM-9999/steps", json={"message": "Read"})
    assert response.status_code == 404


def test_approving_under_the_limit_decides_the_claim():
    result = decide("CLM-1020", "approve", 240)
    assert result["status"] == 200
    claim = result["claim"]
    assert claim["status"] == "decided"
    assert claim["decision"] == "approve"
    assert claim["payout"] == 240
    assert claim["payment_status"] == "pending"
    assert claim["payment_status"] != "paid"


def test_paying_an_approval_marks_it_paid():
    decide("CLM-1020", "approve", 240)
    result = pay("CLM-1020", 240)
    assert result["status"] == 200
    assert result["claim"]["payment_status"] == "paid"
    assert result["claim"]["paid_amount"] == 240


def test_approving_over_the_limit_waits_for_sign_off():
    result = decide("CLM-1002", "approve", 1150)
    claim = result["claim"]
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["payout"] == 1150
    assert claim["payment_status"] == "pending"
    assert claim["signed_off_by"] is None


def test_a_payment_over_the_limit_is_refused_without_a_sign_off():
    decide("CLM-1002", "approve", 1150)
    result = pay("CLM-1002", 1150)
    assert result["status"] == 409
    assert result["claim"] == {
        "detail": "A payment over $1,000 waits for a handler's sign-off"
    }
    assert client.get("/api/claims/CLM-1002").json()["payment_status"] == "pending"


def test_a_sign_off_decides_the_claim_and_names_the_handler():
    decide("CLM-1002", "approve", 1150)
    response = client.post(
        "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-01"}
    )
    assert response.status_code == 200
    claim = response.json()
    assert claim["status"] == "decided"
    assert claim["signed_off_by"] == "Dana Whitfield"
    assert claim["signed_off_at"] is not None


def test_a_payment_over_the_limit_goes_through_after_a_sign_off():
    decide("CLM-1002", "approve", 1150)
    client.post("/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-02"})
    result = pay("CLM-1002", 1150)
    assert result["status"] == 200
    assert result["claim"]["payment_status"] == "paid"
    assert result["claim"]["paid_amount"] == 1150
    assert result["claim"]["signed_off_by"] == "Marcus Oyelaran"


def test_exactly_one_thousand_needs_no_sign_off():
    decide("CLM-1021", "approve", 1000)
    assert client.get("/api/claims/CLM-1021").json()["status"] == "decided"
    assert pay("CLM-1021", 1000)["status"] == 200


def test_one_cent_over_one_thousand_needs_a_sign_off():
    decide("CLM-1013", "approve", 1000.01)
    assert client.get("/api/claims/CLM-1013").json()["status"] == "waiting_for_sign_off"
    assert pay("CLM-1013", 1000.01)["status"] == 409


def test_a_decline_pays_nothing():
    result = decide("CLM-1009", "decline", 0, policy_section="Section 5")
    claim = result["claim"]
    assert claim["status"] == "decided"
    assert claim["payout"] == 0
    assert claim["payment_status"] == "none"
    assert pay("CLM-1009", 0)["status"] == 409


def test_a_referral_is_decided():
    result = decide("CLM-1005", "refer", 0)
    assert result["claim"]["status"] == "decided"
    assert result["claim"]["decision"] == "refer"


def test_a_decision_other_than_approve_decline_or_refer_is_refused():
    result = decide("CLM-1001", "maybe", 0)
    assert result["status"] == 422


def test_a_claim_can_only_be_decided_once():
    decide("CLM-1020", "approve", 240)
    result = decide("CLM-1020", "decline", 0)
    assert result["status"] == 409


def test_deciding_an_unknown_claim_is_a_404():
    assert decide("CLM-9999", "approve", 10)["status"] == 404


def test_paying_a_claim_with_nothing_to_pay_is_refused():
    result = pay("CLM-1001", 100)
    assert result["status"] == 409
    assert result["claim"]["detail"] == "Claim CLM-1001 has nothing to pay"


def test_paying_twice_is_refused():
    decide("CLM-1020", "approve", 240)
    pay("CLM-1020", 240)
    result = pay("CLM-1020", 240)
    assert result["status"] == 409
    assert result["claim"]["detail"] == "Claim CLM-1020 is already paid"


def test_paying_an_amount_that_was_not_approved_is_refused():
    decide("CLM-1020", "approve", 240)
    result = pay("CLM-1020", 500)
    assert result["status"] == 409
    assert "$500.00" in result["claim"]["detail"]


def test_signing_off_a_claim_that_is_not_waiting_is_refused():
    response = client.post(
        "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-01"}
    )
    assert response.status_code == 409


def test_signing_off_for_an_unknown_handler_is_a_404():
    decide("CLM-1002", "approve", 1150)
    response = client.post(
        "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-99"}
    )
    assert response.status_code == 404


def test_a_read_is_recorded_on_the_claim():
    response = client.post(
        "/api/claims/CLM-1001/reads",
        json={"document": "claims_manual", "section": "9"},
    )
    assert response.status_code == 200
    claim = response.json()
    assert len(claim["reads"]) == 1
    read = claim["reads"][0]
    assert read["document"] == "claims_manual"
    assert read["section"] == "9"
    assert read["title"] == "Repeat claims"
    assert read["at"] is not None
    assert claim["status"] == "waiting"


def test_reads_keep_the_order_they_were_read_in():
    for document, section in (
        ("policy_wording", "3"),
        ("claims_manual", "9"),
        ("claims_manual", "10"),
    ):
        client.post(
            "/api/claims/CLM-1001/reads",
            json={"document": document, "section": section},
        )
    reads = client.get("/api/claims/CLM-1001").json()["reads"]
    assert [(read["document"], read["section"]) for read in reads] == [
        ("policy_wording", "3"),
        ("claims_manual", "9"),
        ("claims_manual", "10"),
    ]


def test_a_read_of_a_section_that_does_not_exist_is_a_404():
    response = client.post(
        "/api/claims/CLM-1001/reads",
        json={"document": "claims_manual", "section": "99"},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "No section 99 of claims_manual"}
    assert client.get("/api/claims/CLM-1001").json()["reads"] == []


def test_a_read_of_an_unknown_document_is_a_404():
    response = client.post(
        "/api/claims/CLM-1001/reads",
        json={"document": "claims_manual_v2", "section": "9"},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "No document claims_manual_v2"}


def test_a_read_on_an_unknown_claim_is_a_404():
    response = client.post(
        "/api/claims/CLM-9999/reads",
        json={"document": "claims_manual", "section": "9"},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "No claim CLM-9999"}


def test_every_operation_has_an_id_a_docstring_and_no_optional_input():
    paths = app.openapi()["paths"]
    operations = [
        operation for methods in paths.values() for operation in methods.values()
    ]
    assert len(operations) == 23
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
        if "requestBody" in operation:
            assert operation["requestBody"]["required"] is True


def test_steps_written_at_the_same_time_do_not_collide():
    def record(number: int) -> None:
        connection = db.connect()
        db.add_step(connection, "CLM-1001", f"Step {number}")
        connection.close()

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(record, range(5)))

    connection = db.connect()
    written = db.steps(connection, "CLM-1001")
    connection.close()
    assert len(written) == 5
    assert len({step["seq"] for step in written}) == 5
