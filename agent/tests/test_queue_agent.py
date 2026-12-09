"""The queue agent: the plan, the helper for each claim and the cap end to end."""

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import api, queue
from backend.main import app

client = TestClient(app)

DECISION = {
    "decision": "approve",
    "payout": 240,
    "rationale": "Section 5 covers the theft.",
    "policy_section": "Section 5",
}


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def stub_backend(monkeypatch):
    monkeypatch.setattr(api, "client", lambda: TestClient(app))


def call(name: str, args: dict, number: int) -> AIMessage:
    """One scripted tool call."""
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": str(number)}]
    )


def decide(claim_id: str, thread_id: str, llm=None) -> str:
    """A stand-in claim agent that approves a claim under the limit."""
    client.post(f"/api/claims/{claim_id}/decision", json=DECISION)
    return f"{claim_id} approved"


def test_the_queue_instructions_open_with_running_the_queue(monkeypatch):
    stub_backend(monkeypatch)
    instructions = api.instructions()["queue"]
    assert instructions.startswith("# Running the queue")
    assert "check_missed_claims" in instructions
    assert "finish_run" in instructions


def test_get_run_shows_the_cap_the_to_dos_and_what_is_waiting(monkeypatch):
    stub_backend(monkeypatch)
    client.post("/api/runs", json={"cap": 4})
    client.put(
        "/api/runs/RUN-1/todos",
        json={"todos": [{"title": "Work CLM-1001", "status": "todo"}]},
    )
    found = queue.tools("RUN-1", [])[0].invoke({})
    assert found["cap"] == 4
    assert found["todos"] == [{"title": "Work CLM-1001", "status": "todo"}]
    assert len(found["waiting"]) == 25
    assert found["slots_left"] == 4


def test_a_stub_model_stores_the_runs_to_do_list(monkeypatch):
    stub_backend(monkeypatch)
    replies = [
        call(
            "update_todos",
            {
                "todos": [
                    {"title": "Work the trip delays", "status": "todo"},
                    {"title": "Work CLM-1001", "status": "in_progress"},
                ]
            },
            1,
        ),
        call("finish_run", {"summary": "Planned two claims."}, 2),
        AIMessage(content="Done."),
    ]
    worked = queue.run(5, StubModel(messages=iter(replies)))
    assert client.get("/api/run").json()["todos"] == [
        {"title": "Work the trip delays", "status": "todo"},
        {"title": "Work CLM-1001", "status": "in_progress"},
    ]
    assert worked.summary == "Planned two claims."


def test_one_stub_model_drives_both_agents(monkeypatch):
    stub_backend(monkeypatch)
    replies = [
        call(
            "update_todos",
            {"todos": [{"title": "Work CLM-1001", "status": "in_progress"}]},
            1,
        ),
        call("work_claim", {"claim_id": "CLM-1001"}, 2),
        call("read_section", {"document": "claims_manual", "section": "9"}, 3),
        call(
            "record_decision",
            {
                "decision": "approve",
                "payout": 420,
                "rationale": "The flight was canceled and section 3 covers it.",
                "policy_section": "Section 3, Trip Delay",
            },
            4,
        ),
        AIMessage(content="CLM-1001 approved for $420.00."),
        call("finish_run", {"summary": "Worked one claim and approved it."}, 5),
        AIMessage(content="Done."),
    ]
    worked = queue.run(5, StubModel(messages=iter(replies)))
    found = client.get("/api/claims/CLM-1001").json()
    assert found["decision"] == "approve"
    assert [(read["document"], read["section"]) for read in found["reads"]] == [
        ("claims_manual", "9")
    ]
    assert client.get("/api/run").json()["summary"] == (
        "Worked one claim and approved it."
    )
    assert len(worked.lines) == 1


def test_a_failing_claim_does_not_stop_the_run(monkeypatch):
    stub_backend(monkeypatch)

    def failing(claim_id: str, thread_id: str, llm=None) -> str:
        if claim_id == "CLM-1001":
            raise RuntimeError("The model timed out")
        return decide(claim_id, thread_id)

    monkeypatch.setattr(queue, "run_claim", failing)
    replies = [
        call("work_claim", {"claim_id": "CLM-1001"}, 1),
        call("work_claim", {"claim_id": "CLM-1002"}, 2),
        call("finish_run", {"summary": "Worked two claims."}, 3),
        AIMessage(content="Done."),
    ]
    worked = queue.run(5, StubModel(messages=iter(replies)))
    failed = client.get("/api/claims/CLM-1001").json()
    assert failed["status"] == "waiting"
    assert failed["attempts"] == 1
    assert client.get("/api/claims/CLM-1002").json()["decision"] == "approve"
    assert len(worked.lines) == 2


def test_a_claim_that_fails_twice_is_left_for_a_handler(monkeypatch):
    stub_backend(monkeypatch)

    def failing(claim_id: str, thread_id: str, llm=None) -> str:
        raise RuntimeError("The model timed out")

    monkeypatch.setattr(queue, "run_claim", failing)
    replies = [
        call("work_claim", {"claim_id": "CLM-1001"}, 1),
        call("work_claim", {"claim_id": "CLM-1001"}, 2),
        call("work_claim", {"claim_id": "CLM-1001"}, 3),
        call("finish_run", {"summary": "One claim left for a handler."}, 4),
        AIMessage(content="Done."),
    ]
    worked = queue.run(5, StubModel(messages=iter(replies)))
    found = client.get("/api/claims/CLM-1001").json()
    assert found["status"] == "needs_handler"
    assert found["attempts"] == 2
    assert "not waiting" in worked.lines[2]


def test_working_a_claim_twice_does_not_use_a_second_slot(monkeypatch):
    stub_backend(monkeypatch)

    def undecided(claim_id: str, thread_id: str, llm=None) -> str:
        return "I could not decide this claim."

    monkeypatch.setattr(queue, "run_claim", undecided)
    replies = [
        call("work_claim", {"claim_id": "CLM-1001"}, 1),
        call("work_claim", {"claim_id": "CLM-1001"}, 2),
        call("finish_run", {"summary": "One claim tried twice."}, 3),
        AIMessage(content="Done."),
    ]
    queue.run(5, StubModel(messages=iter(replies)))
    found = client.get("/api/run").json()
    assert found["claims"] == ["CLM-1001"]
    assert found["slots_left"] == 4
    assert client.get("/api/claims/CLM-1001").json()["attempts"] == 2


def test_the_cap_holds_end_to_end(monkeypatch):
    stub_backend(monkeypatch)
    monkeypatch.setattr(queue, "run_claim", decide)
    replies = [
        call("work_claim", {"claim_id": f"CLM-{number}"}, number)
        for number in range(1001, 1007)
    ]
    replies += [
        call("finish_run", {"summary": "Worked five claims."}, 7),
        AIMessage(content="Done."),
    ]
    worked = queue.run(5, StubModel(messages=iter(replies)))
    found = client.get("/api/run").json()
    assert len(found["claims"]) == 5
    assert found["claims"] == [f"CLM-{number}" for number in range(1001, 1006)]
    assert "capped at 5 claims" in worked.lines[5]
    assert client.get("/api/claims/CLM-1006").json()["status"] == "waiting"
    assert client.get("/api/claims/CLM-1005").json()["decision"] == "approve"


def test_a_skipped_claim_is_found_and_worked(monkeypatch):
    stub_backend(monkeypatch)
    client.post("/api/runs", json={"cap": 5})
    client.post("/api/runs/RUN-1/claims", json={"claim_id": "CLM-1001"})
    missed = queue.tools("RUN-1", [])[3].invoke({})
    assert "CLM-1005" in [claim["claim_id"] for claim in missed["claims"]]
    assert missed["slots_left"] == 4

    monkeypatch.setattr(queue, "run_claim", decide)
    replies = [
        call("check_missed_claims", {}, 1),
        call("work_claim", {"claim_id": "CLM-1005"}, 2),
        call("finish_run", {"summary": "Worked the claim the run missed."}, 3),
        AIMessage(content="Done."),
    ]
    worked = queue.run(5, StubModel(messages=iter(replies)))
    assert client.get("/api/claims/CLM-1005").json()["decision"] == "approve"
    assert "CLM-1005" in worked.lines[0]
