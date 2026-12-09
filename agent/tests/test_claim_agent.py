"""The claim agent: its tools, its instructions and one claim from a clean start."""

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import api, claim
from backend.main import app

client = TestClient(app)


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def stub_backend(monkeypatch):
    monkeypatch.setattr(api, "client", lambda: TestClient(app))


def test_the_model_is_deepseek_flash_at_low_reasoning(monkeypatch):
    monkeypatch.setenv("DS_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    built = api.model()
    assert built.model_name == "deepseek-flash"
    assert built.reasoning_effort == "low"
    assert built.max_retries == 0


def test_the_model_follows_the_model_name(monkeypatch):
    monkeypatch.setenv("DS_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_NAME", "deepseek-chat")
    assert api.model().model_name == "deepseek-chat"


def test_the_claim_instructions_name_both_documents(monkeypatch):
    stub_backend(monkeypatch)
    instructions = api.instructions()["claim"]
    assert instructions.startswith("# Working a claim")
    assert "claims manual" in instructions
    assert "policy wording" in instructions
    assert "read_section" in instructions


def test_get_claim_reads_the_claim_and_logs_a_step(monkeypatch):
    stub_backend(monkeypatch)
    claim_read = claim.tools("CLM-1001")[0].invoke({})
    assert claim_read["claim_id"] == "CLM-1001"
    steps = client.get("/api/claims/CLM-1001").json()["steps"]
    assert steps[0]["message"] == "Read the claim, its items and its documents"


def test_list_sections_reads_the_contents_without_recording_a_read(monkeypatch):
    stub_backend(monkeypatch)
    contents = claim.tools("CLM-1001")[1].invoke({})
    assert [document["id"] for document in contents] == [
        "policy_wording",
        "claims_manual",
    ]
    assert client.get("/api/claims/CLM-1001").json()["reads"] == []


def test_read_section_reads_one_section_and_records_it(monkeypatch):
    stub_backend(monkeypatch)
    section = claim.tools("CLM-1001")[2].invoke(
        {"document": "claims_manual", "section": "9"}
    )
    assert "third claim within any 12 month period" in section["text"]
    found = client.get("/api/claims/CLM-1001").json()
    assert [(read["document"], read["section"]) for read in found["reads"]] == [
        ("claims_manual", "9")
    ]
    assert found["steps"][-1]["message"] == (
        "Read Section 9 of the claims manual: Repeat claims"
    )


def test_get_policy_reads_the_policy(monkeypatch):
    stub_backend(monkeypatch)
    policy = claim.tools("CLM-1001")[3].invoke({"policy_id": "POL-2001"})
    assert policy["plan"] == "premium"


def test_get_customer_reads_the_history(monkeypatch):
    stub_backend(monkeypatch)
    customer = claim.tools("CLM-1001")[4].invoke({"customer_id": "CUS-3001"})
    assert customer["name"] == "Maya Patel"


def test_record_decision_decides_the_claim(monkeypatch):
    stub_backend(monkeypatch)
    decided = claim.tools("CLM-1001")[5].invoke(
        {
            "decision": "approve",
            "payout": 420,
            "rationale": "The carrier canceled the flight and the plan pays.",
            "policy_section": "Section 3, Trip Delay",
        }
    )
    assert decided["status"] == "decided"
    assert decided["payout"] == 420
    assert client.get("/api/claims/CLM-1001").json()["decision"] == "approve"


def test_pay_claim_pays_an_approval_under_the_limit(monkeypatch):
    stub_backend(monkeypatch)
    tools = claim.tools("CLM-1020")
    tools[5].invoke(
        {
            "decision": "approve",
            "payout": 240,
            "rationale": "Section 5 covers the theft.",
            "policy_section": "Section 5",
        }
    )
    assert tools[6].invoke({"amount": 240}) == {"paid": True}
    found = client.get("/api/claims/CLM-1020").json()
    assert found["payment_status"] == "paid"
    assert found["steps"][-1]["message"] == "Paid $240.00"


def test_pay_claim_reports_a_refusal_over_the_limit(monkeypatch):
    stub_backend(monkeypatch)
    tools = claim.tools("CLM-1002")
    tools[5].invoke(
        {
            "decision": "approve",
            "payout": 1150,
            "rationale": "Section 5 covers the loss.",
            "policy_section": "Section 5",
        }
    )
    assert tools[6].invoke({"amount": 1150}) == {
        "paid": False,
        "reason": "A payment over $1,000 waits for a handler's sign-off",
    }
    assert client.get("/api/claims/CLM-1002").json()["payment_status"] == "pending"


def test_a_stub_model_works_one_claim(monkeypatch):
    stub_backend(monkeypatch)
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
                        "rationale": "The flight was canceled and the plan covers it.",
                        "policy_section": "Section 3, Trip Delay",
                    },
                    "id": "2",
                }
            ],
        ),
        AIMessage(content="Claim CLM-1001 is approved for $420.00."),
    ]
    reply = claim.run_claim("CLM-1001", "thread-1", StubModel(messages=iter(replies)))
    assert reply == "Claim CLM-1001 is approved for $420.00."
    found = client.get("/api/claims/CLM-1001").json()
    assert found["decision"] == "approve"
    assert len(found["steps"]) == 2
