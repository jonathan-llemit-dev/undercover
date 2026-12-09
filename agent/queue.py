"""The queue agent: plans a run, hands each claim to a fresh helper, sums up."""

from dataclasses import dataclass
from typing import Any, Literal
from uuid import uuid4

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel

from agent import api
from agent.claim import fresh_thread, run_claim
from agent.middleware import RetryModel, RetryTools


class TodoItem(BaseModel):
    """One item of the run's plan."""

    title: str
    status: Literal["todo", "in_progress", "done", "left_for_handler"]


@dataclass
class Worked:
    """What one run did, read back from the backend."""

    run_id: str
    claims: list[str]
    lines: list[str]
    summary: str | None


def _work(claim_id: str, run_id: str, llm: BaseChatModel | None) -> str:
    """Take a claim for the run, work it, and say in one line what happened."""
    try:
        api.post(f"/api/runs/{run_id}/claims", {"claim_id": claim_id})
    except api.Refused as refusal:
        return f"{claim_id} was not worked: {refusal}"
    try:
        reply = run_claim(claim_id, fresh_thread(claim_id), llm)
    except Exception as error:
        reply = str(error)
    claim = api.get(f"/api/claims/{claim_id}")
    if claim["decision"] is None:
        outcome = api.post(f"/api/claims/{claim_id}/fail", {"message": reply})
        return f"{claim_id} was not decided: {reply} ({outcome['outcome']})"
    payout = f"${claim['payout']:,.2f}" if claim["payout"] is not None else "-"
    return f"{claim_id}  {claim['decision']}  {payout}  {claim['status']}"


def tools(
    run_id: str, lines: list[str], llm: BaseChatModel | None = None
) -> list[BaseTool]:
    """The tools for one run, with its id bound in."""

    @tool
    def get_run() -> dict[str, Any]:
        """Read the run: its cap, its to-dos, its claims and what is still waiting."""
        return api.get("/api/run")

    @tool
    def update_todos(todos: list[TodoItem]) -> dict[str, Any]:
        """Replace the run's to-do list with the plan as you now see it."""
        return api.put(
            f"/api/runs/{run_id}/todos",
            {"todos": [todo.model_dump() for todo in todos]},
        )

    @tool
    def work_claim(claim_id: str) -> str:
        """Work one claim with a fresh helper, and report what happened in a line."""
        try:
            line = _work(claim_id, run_id, llm)
        except Exception as error:
            line = f"{claim_id} was not worked: {error}"
        lines.append(line)
        return line

    @tool
    def check_missed_claims() -> dict[str, Any]:
        """Read the waiting claims this run has not taken, and the slots it has left."""
        return api.get(f"/api/runs/{run_id}/waiting")

    @tool
    def finish_run(summary: str) -> dict[str, Any]:
        """Record the summary for the handlers and finish the run."""
        return api.post(f"/api/runs/{run_id}/finish", {"summary": summary})

    return [get_run, update_todos, work_claim, check_missed_claims, finish_run]


def run(cap: int, llm: BaseChatModel | None = None) -> Worked:
    """Work a run of the queue, capped at a number of claims."""
    run_id = api.post("/api/runs", {"cap": cap})["run_id"]
    lines: list[str] = []
    agent = create_agent(
        llm or api.model(),
        tools=tools(run_id, lines, llm),
        system_prompt=api.instructions()["queue"],
        middleware=[RetryModel(), RetryTools()],
    )
    agent.invoke(
        {"messages": [{"role": "user", "content": "Work the queue."}]},
        config={"configurable": {"thread_id": f"run-{run_id}-{uuid4().hex}"}},
    )
    finished = api.get(f"/api/runs/{run_id}")
    return Worked(
        run_id=run_id,
        claims=finished["claims"],
        lines=lines,
        summary=finished["summary"],
    )
