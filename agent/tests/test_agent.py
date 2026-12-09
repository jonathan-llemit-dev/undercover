"""The agent, its tools and its command line, all against a stubbed backend."""

import runpy
import sys

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main
from backend.main import app

client = TestClient(app)


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def api():
    return TestClient(app)


def test_model_is_deepseek_flash_without_a_model_name(monkeypatch):
    monkeypatch.setenv("DS_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "deepseek-flash"
    assert main.model().reasoning_effort == "medium"


def test_model_follows_the_model_name(monkeypatch):
    monkeypatch.setenv("DS_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_NAME", "deepseek-flash")
    assert main.model().model_name == "deepseek-flash"


def test_get_claim_reads_the_claim_and_logs_a_step(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    claim = main.tools("CLM-1001")[0].invoke({})
    assert claim["claim_id"] == "CLM-1001"
    steps = client.get("/api/claims/CLM-1001").json()["steps"]
    assert steps[0]["message"] == "Read the claim, its items and its documents"


def test_get_policy_reads_the_policy(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    policy = main.tools("CLM-1001")[3].invoke({"policy_id": "POL-2001"})
    assert policy["plan"] == "premium"


def test_get_customer_reads_the_history(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    customer = main.tools("CLM-1001")[4].invoke({"customer_id": "CUS-3001"})
    assert customer["name"] == "Maya Patel"


def test_list_sections_reads_the_contents_without_recording_a_read(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    contents = main.tools("CLM-1001")[1].invoke({})
    assert [document["id"] for document in contents] == [
        "policy_wording",
        "claims_manual",
    ]
    assert client.get("/api/claims/CLM-1001").json()["reads"] == []


def test_read_section_reads_one_section_and_records_it(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    section = main.tools("CLM-1001")[2].invoke(
        {"document": "claims_manual", "section": "9"}
    )
    assert "third claim within any 12 month period" in section["text"]
    claim = client.get("/api/claims/CLM-1001").json()
    assert [(read["document"], read["section"]) for read in claim["reads"]] == [
        ("claims_manual", "9")
    ]
    assert claim["steps"][-1]["message"] == (
        "Read Section 9 of the claims manual: Repeat claims"
    )


def test_record_decision_decides_the_claim(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    claim = main.tools("CLM-1001")[5].invoke(
        {
            "decision": "approve",
            "payout": 420,
            "rationale": (
                "The carrier canceled the flight and the plan covers the delay."
            ),
            "policy_section": "Section 3, Trip Delay",
        }
    )
    assert claim["status"] == "decided"
    assert claim["payout"] == 420
    assert client.get("/api/claims/CLM-1001").json()["decision"] == "approve"


def test_instructions_are_served_to_the_agent(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    assert main.instructions().startswith("# The UnderCover Agent")


def test_run_decides_a_claim(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    replies = [
        AIMessage(
            content="", tool_calls=[{"name": "get_claim", "args": {}, "id": "1"}]
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "record_decision",
                    "args": {
                        "decision": "approve",
                        "payout": 420,
                        "rationale": (
                            "The flight was canceled and the plan covers the delay."
                        ),
                        "policy_section": "Section 3, Trip Delay",
                    },
                    "id": "2",
                }
            ],
        ),
        AIMessage(content="Claim CLM-1001 is approved for $420.00."),
    ]
    reply = main.run("CLM-1001", "thread-1", StubModel(messages=iter(replies)))
    assert reply == "Claim CLM-1001 is approved for $420.00."
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["decision"] == "approve"
    assert len(claim["steps"]) == 2


def test_the_command_line_works_one_claim(monkeypatch, capsys):
    monkeypatch.setattr(main, "client", api)
    monkeypatch.setattr(main, "run", lambda claim_id, thread_id, llm=None: "approved")
    assert main.cli(["CLM-1001"]) == 0
    assert "CLM-1001  no decision  -  waiting" in capsys.readouterr().out


def test_the_command_line_refuses_an_unknown_claim(monkeypatch, capsys):
    monkeypatch.setattr(main, "client", api)
    assert main.cli(["CLM-9999"]) == 1
    assert capsys.readouterr().out.strip() == "No claim CLM-9999"


def test_the_command_line_works_the_waiting_queue(monkeypatch, capsys):
    monkeypatch.setattr(main, "client", api)
    worked = []
    monkeypatch.setattr(
        main, "run", lambda claim_id, thread_id, llm=None: worked.append(claim_id)
    )
    assert main.cli([]) == 0
    assert worked == [claim["claim_id"] for claim in client.get("/api/queue").json()]
    assert capsys.readouterr().out.strip().endswith("Worked 25 claims.")


def test_the_queue_leaves_a_claim_that_is_already_decided(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "rationale": "The wording excludes it.",
            "policy_section": "Section 9",
        },
    )
    assert "CLM-1001" not in main.waiting_claim_ids()
    assert len(main.waiting_claim_ids()) == 24


def test_a_claim_line_reads_back_what_the_backend_holds(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    client.post(
        "/api/claims/CLM-1002/decision",
        json={
            "decision": "approve",
            "payout": 1150,
            "rationale": "The bag was lost and the plan covers it.",
            "policy_section": "Section 5, Baggage and Personal Effects",
        },
    )
    assert main.claim_line("CLM-1002") == (
        "CLM-1002  approve  $1,150.00  waiting_for_sign_off"
    )


def test_the_module_runs_the_command_line(monkeypatch, capsys):
    monkeypatch.setattr(main, "client", api)
    monkeypatch.setattr(main, "run", lambda claim_id, thread_id, llm=None: "done")
    monkeypatch.setattr(sys, "argv", ["agent", "CLM-1001"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("agent", run_name="__main__")
    assert stopped.value.code == 0
    assert capsys.readouterr().out.startswith("CLM-1001  no decision")


def test_pay_claim_pays_an_approval_under_the_limit(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    tools = main.tools("CLM-1020")
    tools[5].invoke(
        {
            "decision": "approve",
            "payout": 240,
            "rationale": "Section 5 covers the theft.",
            "policy_section": "Section 5",
        }
    )
    assert tools[6].invoke({"amount": 240}) == {"paid": True}
    claim = client.get("/api/claims/CLM-1020").json()
    assert claim["payment_status"] == "paid"
    assert claim["steps"][-1]["message"] == "Paid $240.00"


def test_pay_claim_reports_a_refusal_over_the_limit(monkeypatch):
    monkeypatch.setattr(main, "client", api)
    tools = main.tools("CLM-1002")
    tools[5].invoke(
        {
            "decision": "approve",
            "payout": 1150,
            "rationale": "Section 5 covers the loss.",
            "policy_section": "Section 5",
        }
    )
    refusal = tools[6].invoke({"amount": 1150})
    assert refusal == {
        "paid": False,
        "reason": "A payment over $1,000 waits for a handler's sign-off",
    }
    assert client.get("/api/claims/CLM-1002").json()["payment_status"] == "pending"
