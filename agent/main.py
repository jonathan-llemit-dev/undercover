"""The UnderCover Agent's command line."""

from typing import Any

from agent import api
from agent.claim import fresh_thread, run_claim
from agent.queue import run


def waiting_claims() -> list[dict[str, Any]]:
    """The claims still waiting, in queue order."""
    return [claim for claim in api.get("/api/queue") if claim["status"] == "waiting"]


def claim_line(claim_id: str) -> str:
    """One line saying where a claim got to, read back from the backend."""
    claim = api.get(f"/api/claims/{claim_id}")
    decision = claim["decision"] or "no decision"
    payout = f"${claim['payout']:,.2f}" if claim["payout"] is not None else "-"
    return f"{claim_id}  {decision}  {payout}  {claim['status']}"


def work(claim_id: str) -> int:
    """Work one claim and print where it got to."""
    if claim_id not in [claim["claim_id"] for claim in api.get("/api/queue")]:
        print(f"No claim {claim_id}")
        return 1
    run_claim(claim_id, fresh_thread(claim_id))
    print(claim_line(claim_id))
    return 0


def work_queue(cap: int | None = None) -> int:
    """Work a run of the queue and print one line per claim and the summary."""
    if cap is None:
        cap = len(waiting_claims())
        if cap == 0:
            print("No claims are waiting.")
            return 0
    worked = run(cap)
    for line in worked.lines:
        print(line)
    print(f"Worked {len(worked.claims)} claims.")
    if worked.summary is not None:
        print(worked.summary)
    return 0


def cli(argv: list[str]) -> int:
    """Work one named claim, or a run of the queue capped at --cap."""
    if argv[:1] == ["--cap"]:
        return work_queue(int(argv[1]))
    if argv:
        return work(argv[0])
    return work_queue()
