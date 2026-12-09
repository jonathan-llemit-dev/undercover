# Status

The pilot in `docs/SPEC.md` is built: the queue, each claim in full, the agent's decisions and its reasons, what the agent is doing step by step, and the agent's instructions. A payout over $1,000 is blocked until a handler signs it off.

## What is built

- `backend/`: FastAPI over SQLite. It holds the claims, the policies, the customers, the handlers, the run's records and the agent's instructions, and it records the decisions, the step log, the sections the agent read and the payments. The policy wording and the claims manual are served a section at a time. A failed claim is requeued once and then left for a handler, and a claim that already has a decision is never touched again. Paying is a separate operation, and it refuses any payment over $1,000 until a handler has signed off, whoever asks.
- `dashboard/`: React and Vite. The queue with where each claim stands, a claim in full with the agent's decision and its reasons, the step log, the sign-off and the pay actions, and the agent's instructions read only. Pages refresh every two seconds while the agent works.
- `agent/`: LangChain `create_agent` on DeepSeek `deepseek-flash` at medium reasoning. Its tools call the backend's API only: read the claim, the policy, the customer's history, the sections of the wording and the manual it needs, record the decision and pay it. Every tool records a step on the claim. `run(claim_id, thread_id)` is the entry point.
- `e2e/`: Playwright tests of the queue, a claim, the sign-off and pay flow, and the instructions page.

## Running it

`uv sync` and `npm install` once. The agent needs `DS_API_KEY` in `.env`; `MODEL_NAME` overrides the model.

| Command | Does |
|---|---|
| `uv run -m backend.seed` | resets the queue to the 25 claims in `data/` |
| `uv run -m agent` | works every waiting claim, in queue order |
| `uv run -m agent CLM-1001` | works one claim |
| `npm run dev` | the dashboard at http://localhost:5173, the backend at http://localhost:8000 |
| `npm run check` | every check |

A run of the whole queue takes about twenty minutes on DeepSeek Flash and costs a few cents. If a run stops partway, run it again: it picks up the claims still waiting.

## What the pilot does not do

- The agent reads the sections of the wording and the manual it needs, but it does not yet plan a run of its own, keep a to-do list or recover from a failure.
- No sign-in, no real payments and no messages to customers.
- No scoring against `data/evals/`. Those claims are never loaded: the database holds the 25 claims of `data/claims.json` and nothing else.
