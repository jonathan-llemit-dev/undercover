# Status

The pilot in `docs/SPEC.md` is built: the queue, each claim in full, the agent's decisions and its reasons, what the agent is doing step by step, and the agent's instructions. A payout over $1,000 is blocked until a handler signs it off.

## What is built

- `backend/`: FastAPI over SQLite. It holds the claims, the policies, the customers, the handlers, the run's records and the agent's instructions, and it records the decisions, the step log, the sections the agent read and the payments. The policy wording and the claims manual are served a section at a time. A failed claim is requeued once and then left for a handler, and a claim that already has a decision is never touched again. Paying is a separate operation, and it refuses any payment over $1,000 until a handler has signed off, whoever asks.
- `dashboard/`: React and Vite. The queue with where each claim stands and the current run's to-do list above it, a claim in full with the agent's decision, its reasons, the sections it read and the step log, the sign-off and the pay actions, and both sets of agent instructions read only. Pages refresh every two seconds while the agent works.
- `agent/`: two agents on LangChain `create_agent`. The queue agent plans a run as a to-do list, chooses the order, hands each claim to a fresh claim agent and finishes with a summary. The claim agent works one claim from a clean start: it reads the claim, the policy, the customer's history and the sections of the wording and the manual it needs, records the decision and pays it. Their tools call the backend's API only, and every step is recorded on the claim. Retries for model calls and tool calls live in `agent/middleware.py`, and the model is `deepseek-flash` at low reasoning effort.
- `e2e/`: Playwright tests of the queue and the run's to-do list, a claim with what the agent read, the sign-off and pay flow, and the instructions page.

## Running it

`uv sync` and `npm install` once. The agent needs `DS_API_KEY` in `.env`; `MODEL_NAME` overrides the model.

| Command | Does |
|---|---|
| `uv run -m backend.seed` | resets the queue to the 25 claims in `data/` |
| `uv run -m agent` | starts a run capped at the claims waiting at the start, and works them |
| `uv run -m agent --cap 5` | starts a run capped at five claims, leaving the rest waiting |
| `uv run -m agent CLM-1001` | works one claim, with no run |
| `npm run dev` | the dashboard at http://localhost:5173, the backend at http://localhost:8000 |
| `npm run check` | every check |

A run of the whole queue takes about twenty minutes on DeepSeek Flash and costs a few cents. If a run stops partway, run it again: it picks up the claims still waiting. A claim that fails once goes back in the queue, and one that fails twice is left for a handler.

## What the pilot does not do

- No sign-in, no real payments and no messages to customers.
- No scoring against `data/evals/`. Those claims are never loaded: the database holds the 25 claims of `data/claims.json` and nothing else.
