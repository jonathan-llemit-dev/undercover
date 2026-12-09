"""A run, its to-do list and the cap that holds a trial to a few claims."""

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def start(cap: int = 5) -> dict:
    response = client.post("/api/runs", json={"cap": cap})
    assert response.status_code == 200
    return response.json()


def take(run_id: str, claim_id: str) -> dict:
    response = client.post(f"/api/runs/{run_id}/claims", json={"claim_id": claim_id})
    return {"status": response.status_code, "run": response.json()}


def todos(run_id: str, items: list[dict]) -> dict:
    response = client.put(f"/api/runs/{run_id}/todos", json={"todos": items})
    return {"status": response.status_code, "run": response.json()}


def test_there_is_no_run_until_one_starts():
    response = client.get("/api/run")
    assert response.status_code == 200
    assert response.json() is None


def test_a_run_starts_with_its_cap_and_nothing_else():
    run = start()
    assert run["run_id"] == "RUN-1"
    assert run["cap"] == 5
    assert run["started_at"] is not None
    assert run["finished_at"] is None
    assert run["summary"] is None
    assert run["todos"] == []
    assert run["claims"] == []


def test_the_current_run_and_one_run_are_both_readable():
    start()
    assert client.get("/api/run").json()["run_id"] == "RUN-1"
    assert client.get("/api/runs/RUN-1").json()["run_id"] == "RUN-1"


def test_a_second_run_becomes_the_current_one():
    start()
    second = start(3)
    assert second["run_id"] == "RUN-2"
    assert client.get("/api/run").json()["run_id"] == "RUN-2"
    assert client.get("/api/runs/RUN-1").json()["cap"] == 5


def test_an_unknown_run_is_a_404():
    response = client.get("/api/runs/RUN-99")
    assert response.status_code == 404
    assert response.json() == {"detail": "No run RUN-99"}


def test_a_run_capped_at_nothing_is_refused():
    assert client.post("/api/runs", json={"cap": 0}).status_code == 422
    assert client.post("/api/runs", json={"cap": -1}).status_code == 422


def test_the_to_do_list_is_stored_in_the_order_it_is_given():
    start()
    items = [
        {"title": "Work the trip delays first", "status": "todo"},
        {"title": "Work CLM-1001", "status": "in_progress"},
        {"title": "Leave the medical claim for a handler", "status": "done"},
    ]
    result = todos("RUN-1", items)
    assert result["status"] == 200
    assert result["run"]["todos"] == items
    assert client.get("/api/run").json()["todos"] == items


def test_a_second_to_do_list_replaces_the_first():
    start()
    todos("RUN-1", [{"title": "Read the queue", "status": "done"}])
    result = todos("RUN-1", [{"title": "Work CLM-1001", "status": "in_progress"}])
    assert result["run"]["todos"] == [
        {"title": "Work CLM-1001", "status": "in_progress"}
    ]


def test_a_to_do_status_outside_the_four_is_refused():
    start()
    result = todos("RUN-1", [{"title": "Work the queue", "status": "finished"}])
    assert result["status"] == 422


def test_a_to_do_list_that_is_empty_clears_the_list():
    start()
    todos("RUN-1", [{"title": "Read the queue", "status": "done"}])
    assert todos("RUN-1", [])["run"]["todos"] == []


def test_a_run_takes_a_claim_and_starts_it():
    start()
    result = take("RUN-1", "CLM-1001")
    assert result["status"] == 200
    assert result["run"]["claims"] == ["CLM-1001"]
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"
    assert len(client.get("/api/queue").json()) == 25


def test_taking_an_unknown_claim_is_a_404():
    start()
    result = take("RUN-1", "CLM-9999")
    assert result["status"] == 404
    assert result["run"] == {"detail": "No claim CLM-9999"}


def test_the_first_claim_does_not_use_a_second_slot_when_taken_again():
    start()
    take("RUN-1", "CLM-1001")
    result = take("RUN-1", "CLM-1001")
    assert result["status"] == 200
    assert result["run"]["claims"] == ["CLM-1001"]
    assert result["run"]["slots_left"] == 4


def test_a_run_is_capped_at_its_number_of_claims():
    start()
    for number in range(1001, 1006):
        assert take("RUN-1", f"CLM-{number}")["status"] == 200
    sixth = take("RUN-1", "CLM-1006")
    assert sixth["status"] == 409
    assert sixth["run"] == {"detail": "This run is capped at 5 claims"}
    assert client.get("/api/claims/CLM-1006").json()["status"] == "waiting"


def test_a_claim_that_is_not_waiting_is_refused():
    start()
    client.post(
        "/api/claims/CLM-1002/decision",
        json={
            "decision": "approve",
            "payout": 240,
            "rationale": "Section 5 covers the loss.",
            "policy_section": "Section 5",
        },
    )
    result = take("RUN-1", "CLM-1002")
    assert result["status"] == 409
    assert result["run"] == {"detail": "Claim CLM-1002 is not waiting"}


def test_the_waiting_claims_are_those_the_run_has_not_taken():
    start()
    take("RUN-1", "CLM-1001")
    take("RUN-1", "CLM-1002")
    take("RUN-1", "CLM-1003")
    waiting = client.get("/api/runs/RUN-1/waiting").json()
    assert waiting["slots_left"] == 2
    assert len(waiting["claims"]) == 22
    assert "CLM-1001" not in [claim["claim_id"] for claim in waiting["claims"]]
    assert waiting["claims"][0]["customer_name"]
    assert waiting["claims"][0]["amount_claimed"]


def test_finishing_a_run_records_its_summary_and_the_time():
    start()
    response = client.post(
        "/api/runs/RUN-1/finish", json={"summary": "Worked five claims."}
    )
    assert response.status_code == 200
    run = response.json()
    assert run["summary"] == "Worked five claims."
    assert run["finished_at"] is not None


def test_finishing_twice_is_refused():
    start()
    client.post("/api/runs/RUN-1/finish", json={"summary": "Worked five claims."})
    response = client.post("/api/runs/RUN-1/finish", json={"summary": "Again."})
    assert response.status_code == 409
    assert response.json() == {"detail": "Run RUN-1 is already finished"}


def test_a_finished_run_takes_no_more_claims():
    start()
    client.post("/api/runs/RUN-1/finish", json={"summary": "Worked no claims."})
    result = take("RUN-1", "CLM-1001")
    assert result["status"] == 409
    assert result["run"] == {"detail": "Run RUN-1 is finished"}


def test_a_to_do_list_on_an_unknown_run_is_a_404():
    result = todos("RUN-99", [{"title": "Read the queue", "status": "todo"}])
    assert result["status"] == 404


def test_finishing_an_unknown_run_is_a_404():
    response = client.post("/api/runs/RUN-99/finish", json={"summary": "Nothing."})
    assert response.status_code == 404


def test_each_run_counts_its_own_claims():
    start(2)
    start(2)
    take("RUN-1", "CLM-1001")
    take("RUN-2", "CLM-1002")
    assert client.get("/api/runs/RUN-1").json()["claims"] == ["CLM-1001"]
    assert client.get("/api/runs/RUN-2").json()["claims"] == ["CLM-1002"]
