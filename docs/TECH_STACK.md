# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount. The policy wording and the claims manual are split into their numbered sections, served one section at a time, and a claim records the sections its agent read. A run holds its cap, its to-do list and the claims it has taken on, and taking a claim for a run is checked against the cap. A failed claim is requeued once and then left for a handler.
- `agent/`: LangChain's `create_agent`, with two agents. A queue agent plans a run as a to-do list, chooses the order, hands each claim to a fresh claim agent and finishes with a summary. The claim agent reads the claim, the policy, the customer's history and the sections of the wording and the manual it needs, then records the decision and pays it. Both reach the backend only through its API. Retries for model calls and tool calls live in `agent/middleware.py`, and the model client does not retry under it. The model is `deepseek-flash` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The Deepseek key is `DS_API_KEY` in `.env`.
