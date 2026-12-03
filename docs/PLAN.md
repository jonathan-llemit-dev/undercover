# The pilot plan

From the brief in `docs/SPEC.md`, for the tech choices in `docs/TECH_STACK.md` and the standards in `docs/CODE_STANDARDS.md`. Nothing is built yet: `docs/STATUS.md` describes a hello-world skeleton.

## What we are building

Four pieces, each with tests:

- `backend/`: FastAPI over SQLite. It holds the claims queue, the policies, the customers, the policy wording, the agent's instructions, the decisions and the payments. Every rule the pilot has to keep lives here.
- `dashboard/`: React and Vite. Three pages: the queue, a claim in full, and the agent's instructions.
- `agent/`: a LangChain `create_agent` agent on DeepSeek with one entry point, `run(claim_id, thread_id)`, and a command line that works the queue or one claim.
- `e2e/`: Playwright tests of the pages a handler uses.

## How it fits together

```
uv run -m agent            agent/main.py ---HTTP--+
uv run -m agent CLM-1001                          |
                                                  +--> backend (FastAPI) --> data/undercover.db
browser --> dashboard (Vite, port 5173) --/api----+
```

The agent never touches a database, a JSON file or its own instructions directly. Its tools are thin calls to the backend's API, so every read and every write goes through the one place that holds the rules.

## Decisions I have made, and why

1. **The backend enforces the $1,000 rule, not the prompt.** `POST /api/claims/{id}/pay` refuses any payment over $1,000 until a handler has signed off, whoever calls it. A prompt is a request; the brief asks for a block.
2. **Four statuses, and a referral is a decision, not a status.** The statuses are `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`, the four the brief names. A referred claim is `decided`, with `refer` as its decision, because the brief lists no fifth status. If you would rather referred claims sit in the queue for a handler, say so and I will add a state for them.
3. **The agent's steps are written as they happen.** Each tool call posts one line to the claim's log ("Read the policy wording"), and the dashboard polls the claim while the agent works. The record survives the run, and the model does not have to remember to narrate itself.
4. **The agent pays, and the backend refuses what is over $1,000.** The brief says the system must block a payment over $1,000 even if the agent tries to pay, so the agent pays its own approvals and the backend refuses the rest. A handler signs those off in the dashboard and pays them there.
5. **One copy of the agent's instructions.** They live in `agent/instructions.md`, the backend serves them read-only at `GET /api/instructions`, and the agent fetches them from there for its system prompt. The page cannot drift from what the agent is actually told.
6. **`data/evals/` is never loaded.** The seed reads only the named files, nothing points at the evaluation sets, and a test checks the queue is exactly the 25 claims of `data/claims.json`.
7. **DeepSeek `deepseek-flash` at medium reasoning**, on `https://api.deepseek.com` with `DS_API_KEY`, or the model in `MODEL_NAME` when it is set, as `docs/TECH_STACK.md` says and as the course's lab does.
8. **Hash routing in the dashboard** (`#/claims/CLM-1001`). It is a few lines and saves adding a router dependency for three pages.

## Phase 1: the backend's data and its read API

What it builds. A SQLite database at `data/undercover.db`, seeded from `data/`, with tables for claims, policies, customers, handlers and settings. `uv run -m backend.seed` rebuilds it from scratch, so we can reset the queue for a demo or a test. Then the read operations the agent and the dashboard both need.

Files: `backend/db.py` (connection, schema, seed), `backend/seed.py` (the reset command), `backend/main.py` (the routes), `backend/tests/test_seed.py` and `backend/tests/test_read_api.py`.

Why this way. The queue changes as the agent works it, so the status, the decision and the payment have to live in one place that both the agent and the dashboard read. Seeding from the JSON files keeps `data/` as the source of truth, and the reset command makes every demo and every test start from the same 25 waiting claims.

The operations, each with an `operation_id`, a one-line docstring and no optional inputs:

| Operation | Returns |
|---|---|
| `GET /api/health` | `{"status": "ok"}`, as now |
| `GET /api/queue` | every claim as `claim_id`, `customer_name`, `claim_type`, `amount_claimed`, `submitted_on`, `status`, `summary`, in claim id order |
| `GET /api/claims/{claim_id}` | the claim in full: story, items, documents, amount claimed, status, decision and its fields, the step log |
| `GET /api/policies/{policy_id}` | the policy: plan, add-ons, purchase date, trip, travelers |
| `GET /api/customers/{customer_id}` | the customer: contact details and claim history |
| `GET /api/handlers` | the three claims handlers, for the sign-off |
| `GET /api/policy-wording` | `{"text": ...}`, the wording from `data/policy_wording.md` |

An unknown id is a 404 with a plain message, such as `{"detail": "No claim CLM-9999"}`.

Success criteria:

- [x] `uv run -m backend.seed` prints `Seeded 25 claims, 50 policies, 49 customers and 3 handlers.` and creates `data/undercover.db`.
- [x] `GET /api/queue` returns 25 claims, all `waiting`, the first `CLM-1001`, and a `customer_name` for each.
- [x] `GET /api/claims/CLM-1001` returns the trip delay claim with 3 items, 4 documents and the story, and no decision yet.
- [x] `GET /api/claims/CLM-9999` returns 404 and `{"detail": "No claim CLM-9999"}`.
- [x] `GET /api/policies/POL-2001` returns the `premium` plan, Rome, returning on `2026-06-18`.
- [x] `GET /api/customers/CUS-3001` returns Maya Patel's one earlier claim.
- [x] `GET /api/policy-wording` returns the wording, starting `# UnderCover Travel Insurance: Policy Wording`.
- [x] `/openapi.json` lists those seven operations, each with an `operationId`, a one-sentence `description`, and no query parameter anywhere.
- [x] The queue holds exactly the 25 claim ids in `data/claims.json`, and nothing from `data/evals/`.
- [x] `uv run pytest` passes, and the run reports at least 80% coverage of `backend`.
- [x] `git status` does not list `data/undercover.db`: it is ignored.

## Phase 2: decisions, the step log, sign-off and the payment block

What it builds. The write side. The agent records what it reads and what it decides; a handler signs off an approval over $1,000; and payment is a separate operation that the backend refuses to complete while the money is on hold.

Files: `backend/main.py`, `backend/db.py` (payment columns), `backend/tests/test_write_api.py`.

| Operation | Body | Does |
|---|---|---|
| `POST /api/claims/{claim_id}/steps` | `message` | appends a step to the claim's log and sets a `waiting` claim to `in_progress` |
| `POST /api/claims/{claim_id}/decision` | `decision`, `payout`, `rationale`, `policy_section` | records the decision; `approve` with a payout over $1,000 goes to `waiting_for_sign_off`, everything else to `decided`; an approval leaves a payment pending |
| `POST /api/claims/{claim_id}/sign-off` | `handler_id` | records the handler's sign-off on a claim that is waiting for one, and moves it to `decided`; 409 otherwise; 404 for an unknown handler |
| `POST /api/claims/{claim_id}/pay` | `amount` | pays the approved payout, and marks it paid |

Why this way. The step log is what makes the agent's work visible in the dashboard, so it is the agent's own writes that fill it. The sign-off and the payment are two operations because the brief makes them two acts: a handler approves the money, then the money moves. The $1,000 limit is read from `data/company.json` at seed time rather than written into a prompt, so there is one number to change.

The `pay` operation refuses, with a 409 and a plain message, when the amount is over $1,000 and the claim has no sign-off, when the claim has no approval waiting to be paid, and when the amount is not the approved payout. It pays when the amount is $1,000 or less, or when a handler has signed off: the brief says *over* $1,000.

Success criteria:

- [x] A step on `CLM-1001` moves it from `waiting` to `in_progress`, and the step comes back on the claim.
- [x] Approving `CLM-1020` for $240 leaves it `decided` with a payment pending, and `POST /api/claims/CLM-1020/pay` with `{"amount": 240}` marks it paid.
- [x] Approving `CLM-1002` for $1,150 leaves it `waiting_for_sign_off` with a payment pending.
- [x] `POST /api/claims/CLM-1002/pay` with `{"amount": 1150}` returns 409 and `{"detail": "A payment over $1,000 waits for a handler's sign-off"}`, and the payment stays pending.
- [x] `POST /api/claims/CLM-1002/sign-off` with `{"handler_id": "HND-01"}` moves it to `decided` and records Dana Whitfield.
- [x] `POST /api/claims/CLM-1002/pay` with `{"amount": 1150}` now pays it.
- [x] A payment of $1,000.01 without a sign-off is refused; a payment of $1,000 goes through.
- [x] A decline records no payout and leaves no payment to make.
- [x] A decision other than `approve`, `decline` or `refer` is a 422; an unknown claim is a 404; paying a claim with nothing to pay is a 409.
- [x] `uv run pytest` passes with at least 80% coverage of `backend`, and every rule above has a test.

## Phase 3: the agent, and its instructions

What it builds. `agent/instructions.md`: what the agent is for, what it must do for each claim, the decision rules it applies from the wording, the $1,000 rule, and that it must never look outside the claim in front of it. The backend serves it at `GET /api/instructions`. The agent fetches it, uses it as its system prompt, and works a claim through five tools that are calls to the API.

Files: `agent/instructions.md`, `agent/main.py`, `agent/__main__.py`, `agent/tests/test_agent.py`, `backend/tests/test_read_api.py` (the instructions operation).

The tools, with the claim bound in so the agent cannot wander to another one:

| Tool | Calls | Logs |
|---|---|---|
| `get_claim()` | `GET /api/claims/{claim_id}` | Read the claim, its items and its documents |
| `get_policy(policy_id)` | `GET /api/policies/{policy_id}` | Read the policy |
| `get_customer(customer_id)` | `GET /api/customers/{customer_id}` | Read the customer's claim history |
| `get_policy_wording()` | `GET /api/policy-wording` | Read the policy wording |
| `record_decision(decision, payout, rationale, policy_section)` | `POST /api/claims/{claim_id}/decision` | Recorded the decision |
| `pay_claim(amount)` | `POST /api/claims/{claim_id}/pay` | Paid $240.00 |

Then `run(claim_id, thread_id)` builds the agent and returns its final reply, and `agent/__main__.py` gives the two commands the course uses:

- `uv run -m agent` works every waiting claim in queue order.
- `uv run -m agent CLM-1001` works one claim.

Each prints one line per claim, such as `CLM-1001  approve  $420.00  decided`, read back from the backend after the run, so the line is the system's record and not the model's claim about itself.

Why this way. The steps come from the tools rather than from the model, so they are always there and always in order. The instructions state the goal and the rules, not a numbered script, because a prompt that spells out every step is the mistake the course's Week 1 Day 5 review calls out. A single `run` entry point keeps the door open for the durable and swarm builds later.

Success criteria:

- [x] `GET /api/instructions` returns the same text as `agent/instructions.md`.
- [x] `uv run -m agent CLM-1001` prints one line for the claim, and the claim afterwards has a decision, a payout, a rationale of two or three sentences naming a section of the wording, a policy section, and at least five logged steps, like `Read the claim, its items and its documents` and `Read the policy wording`.
- [x] An approval over $1,000 leaves the claim `waiting_for_sign_off` with the payment pending. `CLM-1002` came out at $580 after the carrier's settlement and the deductible, so `CLM-1003` is the one that shows the hold.
- [x] An approval of $1,000 or less is paid by the agent, and a payment over $1,000 is refused by the backend even when the agent asks for it.
- [x] `uv run -m agent` works the remaining waiting claims and leaves none of them `waiting`.
- [x] `uv run -m agent CLM-9999` stops with `No claim CLM-9999` and exit code 1.
- [x] `uv run pytest` passes with no network and no model: a stub model drives the tools, as the skeleton's test does.
- [x] The agent tests cover every tool and the queue command, and the coverage report stays at 80% or better.

## Phase 4: the dashboard, the queue and the brand

What it builds. The shell: the fonts and colours from `docs/BRAND.md`, light and dark, the navigation, hash routing, and the queue page. A small polling hook refreshes the page every two seconds, so the queue moves while the agent works.

Files: `dashboard/index.html` (fonts), `dashboard/src/styles.css`, `dashboard/src/api.ts` (types and `get<T>`), `dashboard/src/usePoll.ts`, `dashboard/src/App.tsx`, `dashboard/src/Queue.tsx`, `dashboard/src/Queue.test.tsx`, `e2e/queue.spec.ts`, `e2e/global-setup.ts` (runs `uv run -m backend.seed` before the suite).

Why this way. One CSS file of custom properties keeps the brand in one place, and a tiny polling hook is less machinery than a state library. Seeding before the Playwright suite means the browser tests always see the same 25 waiting claims, whatever was run before them.

Success criteria:

- [x] `npm run dev`, then `http://localhost:5173`, shows the queue: 25 claims, each with its id, customer, type, amount claimed, date submitted and status, in Instrument Sans on the light background.
- [x] With the operating system set to dark, the page uses the dark background, Midnight and Frost text, and stays readable.
- [x] The statuses read `Waiting`, `In progress`, `Waiting for sign-off` and `Decided`, and each has its own colour from the brand palette.
- [x] Money reads in the brand's style, such as `$1,150.00`, and dates read plainly, such as `18 Jun 2026`.
- [x] A claim id opens `#/claims/CLM-1001`, which shows the claim's id and status, and the browser's back button returns to the queue.
- [x] `npx vitest run --root dashboard --coverage` passes with at least 80% statement coverage, and Prettier, ESLint and `tsc` are clean.
- [x] `npx playwright test e2e/queue.spec.ts` passes: the queue shows 25 claims, and a click opens a claim.

## Phase 5: the claim page and the instructions page

What it builds. The page a handler reads: the claim in full with the customer's story, the items claimed, the documents, the policy and the claim history; then the agent's decision with its reasons and the section of the wording it cites; then the step log, which grows while the agent works. Below that, the two acts the brief gives a handler: signing off an approval over $1,000, and paying it. Then the instructions page, read only.

Files: `dashboard/src/Claim.tsx`, `dashboard/src/Instructions.tsx`, `dashboard/src/Claim.test.tsx`, `dashboard/src/Instructions.test.tsx`, `e2e/claim.spec.ts`, `e2e/instructions.spec.ts`.

Why this way. The decision and its reasons sit next to the claim they belong to, so a handler can check one against the other without leaving the page. The over-limit claim shows the payment on hold and why, so the rule is visible rather than implied by a disabled button.

Success criteria:

- [x] `#/claims/CLM-1001` shows the story, three items with amounts, four documents, the policy and the customer's earlier claim.
- [x] After an approval of $240 on `CLM-1020`, the page shows the decision, the payout, the rationale and the policy section, and a Pay button that pays it and then reads `Paid $240.00`.
- [x] After an approval of `CLM-1002` at $1,150, the page shows `Waiting for sign-off` and `A payment over $1,000 waits for a handler's sign-off`; a handler can be chosen, signing off moves the claim to `Decided`, and the payment can then be made.
- [x] The step log lists the agent's steps in order with the time of each, and updates on its own within two seconds while the agent works.
- [x] `#/instructions` shows the agent's instructions as read-only text with no control that could edit them.
- [x] `npx vitest run --root dashboard --coverage` passes with at least 80% statement coverage, and Prettier, ESLint and `tsc` are clean.
- [x] `npx playwright test e2e/claim.spec.ts e2e/instructions.spec.ts` passes, including the sign-off and pay flow.

## Phase 6: the pilot end to end

What it builds. Nothing new: it runs the pilot as the team would, fixes what the run turns up, and leaves the record and the commands in `docs/STATUS.md`.

Success criteria:

- [x] `uv run -m backend.seed` then `uv run -m agent` decides all 25 claims.
- [x] Afterwards the queue has no claim `waiting` and none `in_progress`.
- [x] Every approval of $1,000 or less is `decided` with the payment made, every approval above $1,000 is `waiting_for_sign_off` with the payment pending, and no payment over $1,000 exists without a sign-off.
- [x] Signing off and paying one over-limit claim from the dashboard works, and the claim then reads `Decided` and `Paid`.
- [x] Claim pages for one claim of each type read correctly: no truncated story, no missing document, no blank rationale.
- [x] `npm run check` is green: ruff, pyright, pytest with 80% coverage, Prettier, ESLint, `tsc`, vitest with 80% coverage, and Playwright.
- [x] `docs/STATUS.md` lists what is built and the commands: `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run dev` and `npm run check`, with the ports.
- [x] Each phase is committed as it is met, the plan's boxes are ticked as they are met, and nothing is pushed. Phases 4 and 5 share one commit, because the queue, the claim page and the instructions page share the same files.

## What the pilot does not build

- The claims manual. As the brief says, the agent works from the policy wording alone, so the claims it needs the manual for may come out differently from the handlers' decisions.
- Sign-in, real payments and messages to customers.
- Running the agent from the dashboard. It runs from the command line, as the course does.

## One decision for you

The brief says the handlers' decisions in `data/evals/` are used to check the agent's work, and `docs/PROCESS.md` says not to open that folder unless you ask. This plan keeps the evaluation set out of the product and adds no scoreboard, because the course's evaluation work comes later and `data/README.md` calls those claims "for checking the agent later". If you want a number at the end of the pilot, say so before I start and I will add a read-only `uv run -m backend.score` to the last phase, which compares the agent's decisions with the handlers' and prints the tally without showing the answer key.

## The demo at the end

1. `uv run -m backend.seed` to reset the queue.
2. `npm run dev`, and show the queue of 25 waiting claims.
3. `uv run -m agent CLM-1001` in one terminal, and the claim page filling in as it works.
4. `uv run -m agent` to work the rest of the queue.
5. Sign off one claim over $1,000, pay it, and show that the payment could not be made before.
6. `npm run check`.
