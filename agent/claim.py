"""The claim agent: one claim, worked from a clean start."""

from typing import Any
from uuid import uuid4

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, tool

from agent import api
from agent.middleware import RetryModel, RetryTools

DOCUMENT_NAMES = {
    "policy_wording": "policy wording",
    "claims_manual": "claims manual",
}


def step(claim_id: str, message: str) -> None:
    """Record what the agent is doing on a claim."""
    api.post(f"/api/claims/{claim_id}/steps", {"message": message})


def tools(claim_id: str) -> list[BaseTool]:
    """The tools for one claim, with its id bound in."""

    @tool
    def get_claim() -> dict[str, Any]:
        """Read this claim: the story, the items claimed and the documents."""
        claim = api.get(f"/api/claims/{claim_id}")
        step(claim_id, "Read the claim, its items and its documents")
        return claim

    @tool
    def list_sections() -> list[dict[str, Any]]:
        """List the sections of the policy wording and the claims manual."""
        return api.get("/api/documents")

    @tool
    def read_section(document: str, section: str) -> dict[str, Any]:
        """Read one section of the policy wording or the claims manual."""
        found = api.get(f"/api/documents/{document}/sections/{section}")
        api.post(
            f"/api/claims/{claim_id}/reads",
            {"document": document, "section": section},
        )
        name = DOCUMENT_NAMES.get(document, document)
        step(claim_id, f"Read Section {section} of the {name}: {found['title']}")
        return found

    @tool
    def get_policy(policy_id: str) -> dict[str, Any]:
        """Read one policy: its plan, its add-ons and the trip it covers."""
        policy = api.get(f"/api/policies/{policy_id}")
        step(claim_id, f"Read policy {policy_id}")
        return policy

    @tool
    def get_customer(customer_id: str) -> dict[str, Any]:
        """Read one customer: their details and the claims they have made before."""
        customer = api.get(f"/api/customers/{customer_id}")
        step(claim_id, f"Read the claim history for {customer_id}")
        return customer

    @tool
    def record_decision(
        decision: str, payout: float, rationale: str, policy_section: str
    ) -> dict[str, Any]:
        """Record the decision, the payout, the reasoning and the policy section."""
        claim = api.post(
            f"/api/claims/{claim_id}/decision",
            {
                "decision": decision,
                "payout": payout,
                "rationale": rationale,
                "policy_section": policy_section,
            },
        )
        step(claim_id, f"Recorded the decision: {decision}")
        return claim

    @tool
    def pay_claim(amount: float) -> dict[str, Any]:
        """Pay the claim you approved; over $1,000 waits for a handler's sign-off."""
        try:
            api.post(f"/api/claims/{claim_id}/pay", {"amount": amount})
        except api.Refused as refusal:
            return {"paid": False, "reason": str(refusal)}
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


def run_claim(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim from a clean start and return the agent's last reply."""
    agent = create_agent(
        llm or api.model(),
        tools=tools(claim_id),
        system_prompt=api.instructions()["claim"],
        middleware=[RetryModel(), RetryTools()],
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    return str(result["messages"][-1].text)


def fresh_thread(claim_id: str) -> str:
    """A thread id for one attempt at a claim."""
    return f"thread-{claim_id}-{uuid4().hex}"
