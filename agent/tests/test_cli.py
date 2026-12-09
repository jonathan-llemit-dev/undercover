"""The agent's command line: one claim, a capped run and the summary."""

import runpy
import sys

import pytest
from fastapi.testclient import TestClient

from agent import api, main
from agent.queue import Worked
from backend.main import app


def stub_backend(monkeypatch):
    monkeypatch.setattr(api, "client", lambda: TestClient(app))


def test_a_capped_run_prints_a_line_per_claim_and_the_summary(monkeypatch, capsys):
    worked = Worked(
        run_id="RUN-1",
        claims=["CLM-1001", "CLM-1002", "CLM-1003"],
        lines=[
            "CLM-1001  approve  $420.00  decided",
            "CLM-1002  approve  $1,150.00  waiting_for_sign_off",
            "CLM-1003  refer  -  decided",
        ],
        summary="Worked three claims.",
    )
    monkeypatch.setattr(main, "run", lambda cap: worked)
    assert main.cli(["--cap", "3"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  approve  $420.00  decided",
        "CLM-1002  approve  $1,150.00  waiting_for_sign_off",
        "CLM-1003  refer  -  decided",
        "Worked 3 claims.",
        "Worked three claims.",
    ]


def test_a_run_without_a_cap_takes_every_waiting_claim(monkeypatch):
    stub_backend(monkeypatch)
    seen: list[int] = []
    monkeypatch.setattr(
        main,
        "run",
        lambda cap: seen.append(cap) or Worked("RUN-1", [], [], None),
    )
    assert main.cli([]) == 0
    assert seen == [25]


def test_a_run_with_nothing_waiting_says_so(monkeypatch, capsys):
    stub_backend(monkeypatch)
    monkeypatch.setattr(main, "waiting_claims", lambda: [])
    assert main.cli([]) == 0
    assert capsys.readouterr().out.strip() == "No claims are waiting."


def test_one_claim_is_worked_directly(monkeypatch, capsys):
    stub_backend(monkeypatch)
    monkeypatch.setattr(main, "run_claim", lambda claim_id, thread_id: "approved")
    assert main.cli(["CLM-1001"]) == 0
    assert capsys.readouterr().out.strip() == "CLM-1001  no decision  -  waiting"


def test_an_unknown_claim_is_refused(monkeypatch, capsys):
    stub_backend(monkeypatch)
    assert main.cli(["CLM-9999"]) == 1
    assert capsys.readouterr().out.strip() == "No claim CLM-9999"


def test_a_claim_line_reads_back_what_the_backend_holds(monkeypatch):
    stub_backend(monkeypatch)
    client = TestClient(app)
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
    stub_backend(monkeypatch)
    monkeypatch.setattr(main, "run_claim", lambda claim_id, thread_id: "done")
    monkeypatch.setattr(sys, "argv", ["agent", "CLM-1001"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("agent", run_name="__main__")
    assert stopped.value.code == 0
    assert capsys.readouterr().out.startswith("CLM-1001  no decision")
