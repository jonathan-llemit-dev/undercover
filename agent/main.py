"""The UnderCover Agent."""

import os
from typing import Any
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
REASONING_EFFORT = "medium"

DOCUMENT_NAMES = {
    "policy_wording": "policy wording",
    "claims_manual": "claims manual",
}


def client() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def model() -> ChatOpenAI:
    """Return DeepSeek Flash at medium reasoning, or the model named in MODEL_NAME."""
    return ChatOpenAI(
        model=os.getenv("MODEL_NAME") or DEFAULT_MODEL,
        base_url=DEEPSEEK_BASE_URL,
        api_key=SecretStr(os.environ["DS_API_KEY"]),
        reasoning_effort=REASONING_EFFORT,
        timeout=120,
        max_retries=5,
    )


def get(path: str) -> Any:
    """Read one thing from the backend."""
    with client() as api:
        response = api.get(path)
    response.raise_for_status()
    return response.json()


def instructions() -> str:
    """Read the agent's instructions, as the backend holds them."""
    return get("/api/instructions")["text"]


def step(claim_id: str, message: str) -> None:
    """Record what the agent is doing on a claim."""
    with client() as api:
        response = api.post(f"/api/claims/{claim_id}/steps", json={"message": message})
    response.raise_for_status()


def tools(claim_id: str) -> list[BaseTool]:
    """The tools for one claim, with its id bound in."""

    @tool
    def get_claim() -> dict[str, Any]:
        """Read this claim: the story, the items claimed and the documents."""
        claim = get(f"/api/claims/{claim_id}")
        step(claim_id, "Read the claim, its items and its documents")
        return claim

    @tool
    def get_policy(policy_id: str) -> dict[str, Any]:
        """Read one policy: its plan, its add-ons and the trip it covers."""
        policy = get(f"/api/policies/{policy_id}")
        step(claim_id, f"Read policy {policy_id}")
        return policy

    @tool
    def get_customer(customer_id: str) -> dict[str, Any]:
        """Read one customer: their details and the claims they have made before."""
        customer = get(f"/api/customers/{customer_id}")
        step(claim_id, f"Read the claim history for {customer_id}")
        return customer

    @tool
    def list_sections() -> list[dict[str, Any]]:
        """List the sections of the policy wording and the claims manual."""
        return get("/api/documents")

    @tool
    def read_section(document: str, section: str) -> dict[str, Any]:
        """Read one section of the policy wording or the claims manual."""
        found = get(f"/api/documents/{document}/sections/{section}")
        with client() as api:
            response = api.post(
                f"/api/claims/{claim_id}/reads",
                json={"document": document, "section": section},
            )
        response.raise_for_status()
        name = DOCUMENT_NAMES.get(document, document)
        step(claim_id, f"Read Section {section} of the {name}: {found['title']}")
        return found

    @tool
    def record_decision(
        decision: str, payout: float, rationale: str, policy_section: str
    ) -> dict[str, Any]:
        """Record the decision, the payout, the reasoning and the policy section."""
        with client() as api:
            response = api.post(
                f"/api/claims/{claim_id}/decision",
                json={
                    "decision": decision,
                    "payout": payout,
                    "rationale": rationale,
                    "policy_section": policy_section,
                },
            )
        response.raise_for_status()
        step(claim_id, f"Recorded the decision: {decision}")
        return response.json()

    @tool
    def pay_claim(amount: float) -> dict[str, Any]:
        """Pay the claim you approved; over $1,000 waits for a handler's sign-off."""
        with client() as api:
            response = api.post(f"/api/claims/{claim_id}/pay", json={"amount": amount})
        if not response.is_success:
            return {"paid": False, "reason": response.json()["detail"]}
        step(claim_id, f"Paid ${amount:,.2f}")
        return {"paid": True}

    return [
        get_claim,
        list_sections,
        read_section,
        get_policy,
        get_customer,
        record_decision,
        pay_claim,
    ]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    agent = create_agent(
        llm or model(),
        tools=tools(claim_id),
        system_prompt=instructions(),
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    return str(result["messages"][-1].text)


def waiting_claim_ids() -> list[str]:
    """The claims still waiting, in queue order."""
    queue = get("/api/queue")
    return [claim["claim_id"] for claim in queue if claim["status"] == "waiting"]


def claim_line(claim_id: str) -> str:
    """One line saying where a claim got to, read back from the backend."""
    claim = get(f"/api/claims/{claim_id}")
    decision = claim["decision"] or "no decision"
    payout = f"${claim['payout']:,.2f}" if claim["payout"] is not None else "-"
    return f"{claim_id}  {decision}  {payout}  {claim['status']}"


def work(claim_id: str) -> int:
    """Work one claim and print where it got to."""
    if claim_id not in [claim["claim_id"] for claim in get("/api/queue")]:
        print(f"No claim {claim_id}")
        return 1
    run(claim_id, f"thread-{claim_id}-{uuid4().hex}")
    print(claim_line(claim_id))
    return 0


def work_queue() -> int:
    """Work every waiting claim in queue order and print where each got to."""
    claim_ids = waiting_claim_ids()
    for claim_id in claim_ids:
        run(claim_id, f"thread-{claim_id}-{uuid4().hex}")
        print(claim_line(claim_id))
    print(f"Worked {len(claim_ids)} claims.")
    return 0


def cli(argv: list[str]) -> int:
    """Work one claim when one is named, and the whole queue otherwise."""
    return work(argv[0]) if argv else work_queue()
