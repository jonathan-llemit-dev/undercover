# The harness plan

From the brief in `docs/HARNESS.md`, for the stack in `docs/TECH_STACK.md` and the standards in `docs/CODE_STANDARDS.md`. The pilot in `docs/PLAN.md` is built and green. This plan changes the agent's harness: what it is given, how it organizes a run, and how it recovers when something fails.

## What we are building

- `backend/`: the rules for a run. The policy wording and the claims manual become documents with sections that are read one at a time and recorded on the claim; a run has a cap, a to-do list and a place to record each claim it takes on; a failed claim goes back in the queue once and is then left for a handler.
- `agent/`: two agents instead of one. A queue agent works a run: it plans the to-do list, chooses the order, hands each claim to a fresh claim agent, and ends with a summary. The claim agent is the pilot's agent, with sections of the wording and the manual in place of the whole wording.
- `agent/middleware.py`: the retry policy for model calls and tool calls, in one place with its own tests.
- `dashboard/`: the run's to-do list on the queue page, the sections the agent read on the claim page, and both sets of instructions on the instructions page.
- Tests at every step, on a stub model and a stubbed backend. No test calls a model.

## How it fits together

```
uv run -m agent                 agent/main.py (the command line)
  |                               starts a run with a cap
  +-> agent/queue.py            the queue agent: to-do list, order, summary
        |                         tools: get_run, update_todos, work_claim,
        |                                check_missed_claims, finish_run
        +-> agent/claim.py      a fresh claim agent for one claim
              |                   tools: get_claim, get_policy, get_customer,
              |                          list_sections, read_section,
              |                          record_decision, pay_claim
              +---- HTTP ----> backend (FastAPI) ---> data/undercover.db
uv run -m agent CLM-1001 ----> agent/claim.py, one claim, as the pilot does
browser --> dashboard (Vite) --/api--> backend
```

## What changes for the pilot's code

| Today | After |
|---|---|
| `run(claim_id, thread_id)` is the whole harness | `run(cap)` plans a run; `run_claim(claim_id)` works one claim |
| The claim agent is given the whole policy wording | It is given a contents list and reads the sections it needs |
| The manual is out of scope | Decisions follow the manual, read the same way as the wording |
| A failing claim stays `in_progress` | It goes back in the queue once, then waits for a handler |
| Progress is visible only as claim steps | A run also has a to-do list the queue page shows |
| One `instructions.md` | `queue_instructions.md` and `claim_instructions.md`, both on the instructions page |
| `deepseek-flash` at medium reasoning | `deepseek-flash` at low reasoning, as the brief asks |

## Decisions I have made, and why

1. **The cap is a rule in the backend, not a line in the prompt.** `POST /api/runs/{run_id}/claims` refuses a claim once the run holds its cap. A prompt is a request; the brief asks for a trial that costs little, so the block has to hold even if the model keeps going.
2. **The cap counts distinct claims, not attempts.** A claim that fails and is retried in the same run does not use a second slot, so "a run capped at five claims works five claims" is true even when one of them fails once.
3. **A failed claim gets one retry, then a fifth status.** `needs_handler` joins `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`. It is the only honest way to say "not waiting, not being worked, not decided, and a person has to look at it". A claim left `waiting` would be picked up again forever; a `refer` decision would be a decision the agent never made.
4. **Failures are recorded against the claim, not against the run.** `POST /api/claims/{claim_id}/fail` decides between requeue and hand-off, and it refuses to touch a claim that already has a decision. That is what makes "no claim is ever decided or paid twice" hold when a claim decides and then falls over before it pays.
5. **The document is read a section at a time, and the read is recorded by the tool.** `backend/documents.py` splits `data/policy_wording.md` and `data/claims_manual.md` on their `## ` headings, so the section numbers in the contents list, in the read record and in `policy_section` are the document's own. `GET /api/policy-wording` goes: one way to read a document keeps the prompt small and the copies at one.
6. **A to-do list is replaced whole, not patched item by item.** `PUT /api/runs/{run_id}/todos` takes the list as the agent now sees it. The model never has to hold a row id, and one write cannot leave the list half updated at the moment the dashboard polls it.
7. **The claim agent is a tool call, not a separate service.** `work_claim` builds a claim agent with a clean message list, runs it, and returns one line: the decision and payout, or what went wrong. That is the fresh start the brief asks for, inside our own agent, with no new framework.
8. **Retries live in middleware, and the model client no longer retries under it.** One retry policy for timeouts, provider errors and failed tool steps, with named counts and its own tests, instead of a client setting you cannot see and cannot test.
9. **Instructions are two files.** The queue agent and the claim agent are told different things, and the instructions page shows both because they are both the agent's instructions. One file with a split marker would cost more than it saves.
10. **One named claim skips the run.** `uv run -m agent CLM-1001` still works that claim directly, as the pilot does. It needs no to-do list and no cap, and a handler asking about one claim should not open a run.
11. **The live check stays capped at five and seeded first**, as the brief says. It is the one check that calls the real model; it costs a few cents and needs `DS_API_KEY`.

## Phase 1: documents in sections, and what the agent read

What it builds. `backend/documents.py` reads the two markdown files and splits them into numbered sections. The backend serves the contents list of both, one section of one, and records that a claim's agent read a section. The claim payload carries what was read, so the claim page can show it.

The operations:

| Operation | Returns |
|---|---|
| `GET /api/documents` | `[{id, title, sections: [{section, title}]}]` for `policy_wording` and `claims_manual` |
| `GET /api/documents/{document_id}` | one document's `{id, title, sections}`, so an unknown document gets its own 404 |
| `GET /api/documents/{document_id}/sections/{section}` | `{document, section, title, text}`, the text being that section's heading and body and nothing else |
| `POST /api/claims/{claim_id}/reads` | the claim, with `{document, section}` added to its `reads` |

A section id is the number in the heading: `3` for `## 3. Trip Delay`, `10` for `## 10. Meals without receipts`. The reads are a new `claim_reads` table, and `GET /api/claims/{claim_id}` returns `reads` in the order they were read.

Files: `backend/documents.py`, `backend/main.py`, `backend/models.py`, `backend/db.py`, `backend/tests/test_documents.py`, `backend/tests/test_read_api.py`, `backend/tests/test_write_api.py`.

Why this way. A handler opens the wording and the manual, finds the section that settles the claim and reads it. The agent does the same, so the wording and the manual stay in `data/` as the only copies, and the prompt is the contents list rather than two documents. Recording the read where the text is served means the claim page shows what the agent actually read, not what it says it read.

Success criteria:

- [x] `GET /api/documents` returns two documents: `policy_wording` with 12 sections and `claims_manual` with 14.
- [x] The wording's section `3` is titled `Trip Delay`, and the manual's section `9` is titled `Repeat claims`.
- [x] `GET /api/documents/claims_manual/sections/10` returns text starting `## 10. Meals without receipts` and containing `$35 per traveler`.
- [x] `GET /api/documents/policy_wording/sections/3` starts `## 3. Trip Delay` and does not contain the heading of section 4.
- [x] `GET /api/documents/claims_manual_v2` returns 404 and `{"detail": "No document claims_manual_v2"}`.
- [x] `GET /api/documents/claims_manual/sections/99` returns 404 and `{"detail": "No section 99 of claims_manual"}`.
- [x] `GET /api/claims/CLM-1001` returns `reads: []` for a fresh claim.
- [x] `POST /api/claims/CLM-1001/reads` with `{"document": "claims_manual", "section": "9"}` adds one read, titled `Repeat claims`, with a time.
- [x] A read of a section that does not exist is a 404 and records nothing.
- [x] `/openapi.json` lists the four operations with an `operationId`, a one-line description and no optional inputs.
- [x] `GET /api/policy-wording` is gone from the openapi document, and nothing in `dashboard/` or `agent/` calls it.
- [x] `uv run pytest` passes with at least 80% coverage.

## Phase 2: a run, its to-do list and its cap

What it builds. A run is a row with a cap, a start time, a finish time, a summary and a to-do list, plus the claims it has taken on. The backend starts a run, replaces its to-do list, hands it one claim at a time under the cap, and reports what is left for it to do.

The operations:

| Operation | Body | Does |
|---|---|---|
| `POST /api/runs` | `cap` | starts a run, `RUN-1`, `RUN-2` and so on |
| `GET /api/run` | | the current run, or `null` when there has not been one |
| `GET /api/runs/{run_id}` | | one run with its to-dos and the claims it has taken on |
| `PUT /api/runs/{run_id}/todos` | `todos`, a list of `{title, status}` | replaces the to-do list and returns the run |
| `POST /api/runs/{run_id}/claims` | `claim_id` | takes a claim for the run, moves it to `in_progress`, and refuses it when the run is full |
| `GET /api/runs/{run_id}/waiting` | | the waiting claims the run has not taken, and the slots left |
| `POST /api/runs/{run_id}/finish` | `summary` | records the summary and the finish time |

A to-do status is `todo`, `in_progress`, `done` or `left_for_handler`. `POST /api/runs/{run_id}/claims` refuses, with a 409 and a plain message, a claim that is not waiting (`Claim CLM-1001 is not waiting`) and a new claim once the run holds its cap (`This run is capped at 5 claims`). Taking a claim the run already holds is allowed and does not consume a slot, because that is a retry. A cap of zero or less is a 422.

Files: `backend/db.py` (`runs`, `run_todos`, `run_claims`), `backend/models.py`, `backend/main.py`, `backend/tests/test_runs.py`.

Why this way. The queue page has to show the plan while it is being made, so the run is a thing the backend holds rather than a variable in the agent process. Keeping the cap check next to the claim it takes means the trial cap and the $1,000 rule are enforced in the same place, by the same kind of check.

Success criteria:

- [x] `GET /api/run` returns `null` on a seeded database.
- [x] `POST /api/runs` with `{"cap": 5}` returns `RUN-1` with `cap` 5, a start time, no finish time, no summary, an empty to-do list and no claims.
- [x] `GET /api/run` returns that run, and `GET /api/runs/RUN-1` returns it too; `GET /api/runs/RUN-99` is a 404.
- [x] `POST /api/runs` with `{"cap": 0}` is a 422.
- [x] `PUT /api/runs/RUN-1/todos` stores three items with statuses `todo`, `in_progress` and `done`, in the order given.
- [x] A second `PUT` with one item replaces the list rather than adding to it.
- [x] A to-do status of `finished` is a 422, and so is a claim id of `CLM-9999` (404).
- [x] `POST /api/runs/RUN-1/claims` with `{"claim_id": "CLM-1001"}` leaves the claim `in_progress` and the run holding one claim.
- [x] `GET /api/queue` still lists 25 claims, and `CLM-1001` reads `in_progress`.
- [x] Five claims on a cap of 5 is allowed; the sixth is a 409 and `{"detail": "This run is capped at 5 claims"}`, and that claim stays `waiting`.
- [x] Taking `CLM-1001` again is allowed and the run still holds five claims.
- [x] `POST /api/runs/RUN-1/claims` with a decided claim is a 409 and `{"detail": "Claim CLM-1002 is not waiting"}`.
- [x] `GET /api/runs/RUN-1/waiting` lists the waiting claims the run has not taken, and `slots_left` falls from 5 to 2 after three claims.
- [x] `POST /api/runs/RUN-1/finish` with a summary sets the finish time and the summary; finishing twice is a 409.
- [x] `uv run pytest` passes with at least 80% coverage, and every rule above has a test.

## Phase 3: failures put right

What it builds. The endpoint that a failed claim goes through, and the fifth claim status.

`POST /api/claims/{claim_id}/fail` with `{"message": "..."}`:

- records the message as a step on the claim, and
- a claim that already has a decision is left alone and the outcome is `already_decided`,
- a claim that has not yet failed twice goes back to `waiting` with one more attempt, and the outcome is `requeued`,
- a claim that has now failed twice goes to `needs_handler`, and the outcome is `left_for_handler`.

It returns `{outcome, attempts, status}`. `needs_handler` joins the queue and the claim status, so `GET /api/queue` reports it and the queue page can show it.

Files: `backend/db.py` (`attempts` on a claim), `backend/main.py`, `backend/models.py`, `backend/tests/test_failures.py`, `backend/tests/test_write_api.py`.

Why this way. The retry budget belongs to the claim, so a second run cannot quietly give a claim a third and fourth try, and the decision is made by the backend, so a stuck claim is requeued even when the agent process has died. `already_decided` is the guard the brief's "no claim is ever decided or paid twice" needs: a claim that decided and then failed to pay must not go back in the queue to be decided again.

Success criteria:

- [ ] `POST /api/claims/CLM-1001/fail` with `{"message": "Timed out"}` returns `{"outcome": "requeued", "attempts": 1, "status": "waiting"}` and records the step.
- [ ] A second failure returns `{"outcome": "left_for_handler", "attempts": 2, "status": "needs_handler"}`.
- [ ] `GET /api/queue` shows `CLM-1001` as `needs_handler`, and `GET /api/runs/RUN-1/waiting` does not list it.
- [ ] A claim that is not waiting is still put back to `waiting` by its first failure, so a claim left `in_progress` by a dead process comes back into the queue.
- [ ] After a decision on `CLM-1020`, a failure returns `{"outcome": "already_decided", "attempts": 0, "status": "decided"}`, leaves the decision and the status alone and records the step.
- [ ] A second decision on a decided claim is a 409, and a second payment on a paid claim is a 409.
- [ ] An unknown claim is a 404 with `No claim CLM-9999`.
- [ ] `uv run pytest` passes with at least 80% coverage, and every rule above has a test.

## Phase 4: the agent's harness

What it builds. The two agents, their tools, the middleware and the command line. This is the phase the brief is named for.

`agent/api.py` holds the HTTP client, the model and the instruction reader. `agent/claim.py` is the claim agent. `agent/queue.py` is the queue agent. `agent/middleware.py` is the retry policy. `agent/main.py` is the command line.

The claim agent's tools, each with the claim bound in:

| Tool | Calls | Records |
|---|---|---|
| `get_claim()` | `GET /api/claims/{claim_id}` | `Read the claim, its items and its documents` |
| `list_sections()` | `GET /api/documents` | nothing: it is a contents list |
| `read_section(document, section)` | `GET /api/documents/{document}/sections/{section}`, then `POST /api/claims/{claim_id}/reads` | `Read Section 9 of the claims manual: Repeat claims` |
| `get_policy(policy_id)` | `GET /api/policies/{policy_id}` | `Read policy POL-2001` |
| `get_customer(customer_id)` | `GET /api/customers/{customer_id}` | `Read the claim history for CUS-3001` |
| `record_decision(...)` | `POST /api/claims/{claim_id}/decision` | `Recorded the decision: approve` |
| `pay_claim(amount)` | `POST /api/claims/{claim_id}/pay` | `Paid $420.00` |

The queue agent's tools, each with the run bound in:

| Tool | Calls | Does |
|---|---|---|
| `get_run()` | `GET /api/run` | the cap, the to-dos, the claims taken, and the waiting claims with their type, summary and amount |
| `update_todos(todos)` | `PUT /api/runs/{run_id}/todos` | stores the plan as the agent now sees it |
| `work_claim(claim_id)` | `POST /api/runs/{run_id}/claims`, then the claim agent | returns one line: the decision and payout, or what went wrong |
| `check_missed_claims()` | `GET /api/runs/{run_id}/waiting` | the waiting claims the run has not taken, and the slots left |
| `finish_run(summary)` | `POST /api/runs/{run_id}/finish` | stores the summary for the handlers |

`work_claim` never raises. It takes the slot, runs `run_claim(claim_id, thread)` with a fresh thread, reads the claim back, and if the claim has no decision it reports the failure to `POST /api/claims/{claim_id}/fail`. The run therefore carries on with the next claim whatever happens to one claim.

The middleware:

- `RetryModel` retries a model call that raises, up to three attempts with a short backoff, and gives up after that.
- `RetryTools` retries a tool that raises once, then returns the error to the model as a tool message so the step can be corrected rather than ending the claim.
- `ChatOpenAI` is built with `max_retries=0`, so there is one retry policy and it is ours.

The instructions:

- `agent/queue_instructions.md` (opens `# Running the queue`): the job of a run, choosing the order, the to-do list, the helper for each claim, the cap, the check for missed claims and the summary. Written from the brief, the wording and the manual.
- `agent/claim_instructions.md` (opens `# Working a claim`): the pilot's rules, with the manual added and the contents list in place of the whole wording.
- `GET /api/instructions` returns `{"queue": ..., "claim": ...}`, and `agent/instructions.md` is deleted.

The command line:

- `uv run -m agent` starts a run capped at the waiting claims at the start.
- `uv run -m agent --cap 5` starts a run capped at five, leaving the rest waiting.
- `uv run -m agent CLM-1001` runs the claim agent directly, as the pilot did.
- The model is `deepseek-flash` at low reasoning effort, and `MODEL_NAME` still overrides the model.

Files: `agent/api.py`, `agent/claim.py`, `agent/queue.py`, `agent/middleware.py`, `agent/main.py`, `agent/queue_instructions.md`, `agent/claim_instructions.md`, `backend/main.py` and `backend/tests/test_read_api.py` (the instructions operation), `agent/tests/test_claim_agent.py`, `agent/tests/test_queue_agent.py`, `agent/tests/test_middleware.py`, `agent/tests/test_cli.py`.

Why this way. The queue agent is the pilot's failure: one long conversation that grows with every claim. Handing each claim to a fresh agent keeps the work focused and the cost flat, and the queue agent's own context holds only the plan and one line per claim. The retry middleware is what makes the second and third tries of a timeout automatic rather than a claim lost.

Success criteria:

- [ ] `GET /api/instructions` returns two texts, the queue one starting `# Running the queue` and the claim one starting `# Working a claim`.
- [ ] The claim instructions name the claims manual and the policy wording, and say to look up the section rather than expect a whole document.
- [ ] `agent.api.model()` returns `deepseek-flash` at reasoning effort `low` with no `MODEL_NAME`, and the model named in `MODEL_NAME` when it is set.
- [ ] `read_section("claims_manual", "9")` returns text containing `third claim within any 12 month period` and adds one read to `CLM-1001`.
- [ ] `list_sections()` returns both documents and records no read.
- [ ] The claim agent's decision and payment tools work against the backend as the pilot's did.
- [ ] A stub model driving the queue agent stores a to-do list, and `GET /api/run` shows it.
- [ ] One stub model drives both agents in one test: the queue agent plans, calls `work_claim`, the claim agent inside it reads sections and records a decision, and the queue agent then calls `finish_run`. The claim is decided and the run has a summary.
- [ ] A stub claim agent that raises does not stop the run: the next claim is still worked, and the failed claim is back in the queue with one attempt.
- [ ] A stub claim agent that fails twice leaves the claim `needs_handler`, and a third `work_claim` is refused by the cap or the claim state, not by an exception.
- [ ] `work_claim` on a claim that the run already holds does not use a second slot.
- [ ] The cap holds end to end: a stub run asked to work six claims on a cap of 5 works five and reports the sixth as refused.
- [ ] `check_missed_claims()` returns a waiting claim the run skipped, and the run works it when asked.
- [ ] `RetryModel` retries a model that raises twice and succeeds on the third call; after three failures it raises. `RetryTools` retries a failing tool once, and after that the model receives the error.
- [ ] `uv run -m agent --cap 3` works three claims and prints one line per claim plus `Worked 3 claims.`; `uv run -m agent CLM-1001` prints one line for that claim; `uv run -m agent CLM-9999` prints `No claim CLM-9999` and exits 1.
- [ ] The run prints the summary the backend holds at the end, read back rather than taken from the model.
- [ ] `uv run pytest` passes with no network and at least 80% coverage.

## Phase 5: the dashboard

What it builds. The queue page shows the current run and its to-do list above the table, so the team can see what the agent means to do and how far it has got. The claim page shows the sections the agent read. The instructions page shows both sets of instructions.

The queue page panel, headed `This run`: `Capped at 5 claims`, `3 of 5 worked`, the to-do items with the badges `To do`, `In progress`, `Done` and `Left for a handler`, and the summary when the run has finished. Before the first run the panel says `No run yet.` The claim status `needs_handler` reads `Needs a handler` and uses Crimson, the brand's alert colour, so a claim waiting for a person stands out from the other four.

The claim page panel, headed `What the agent read`: one row per read, `Policy wording · 3. Trip Delay` or `Claims manual · 9. Repeat claims`, with the time.

The instructions page gets two panels, `Running the queue` and `Working a claim`, each read only.

Files: `dashboard/src/api.ts`, `dashboard/src/format.ts`, `dashboard/src/Queue.tsx`, `dashboard/src/Claim.tsx`, `dashboard/src/Instructions.tsx`, `dashboard/src/styles.css`, `dashboard/src/Queue.test.tsx`, `dashboard/src/Claim.test.tsx`, `dashboard/src/Instructions.test.tsx`, `e2e/queue.spec.ts`, `e2e/claim.spec.ts`, `e2e/instructions.spec.ts`.

Why this way. The to-do list is the run's plan, so it belongs above the queue rather than on a page of its own: a handler reading the queue sees what the agent is about to do. The reads sit next to the decision, because they are the evidence for it.

Success criteria:

- [ ] With a run of three to-dos, the queue page shows `This run`, the cap, the worked count and the three items with their badges, above the table of 25 claims.
- [ ] The list updates within two seconds when a to-do is changed with `PUT /api/runs/{run_id}/todos`, and a finished run shows its summary.
- [ ] With no run, the queue page shows `No run yet.` and the table, with no error.
- [ ] A `needs_handler` claim shows `Needs a handler` in the queue counts and on its row.
- [ ] After `POST /api/claims/CLM-1005/reads` for `claims_manual` section `10`, `#/claims/CLM-1005` shows `What the agent read` with `Claims manual · 10. Meals without receipts`.
- [ ] A claim with no reads shows the panel with `The agent has not read anything yet.`
- [ ] `#/instructions` shows `Running the queue` and `Working a claim`, each with its text and no control that could edit it.
- [ ] `npx vitest run --root dashboard --coverage` passes with at least 80% statement coverage, and Prettier, ESLint and `tsc` are clean.
- [ ] `npx playwright test e2e/queue.spec.ts e2e/claim.spec.ts e2e/instructions.spec.ts` passes.
- [ ] The pages follow `docs/BRAND.md`: Instrument Sans, the palette, light and dark, no borders on one edge and no gradients.

## Phase 6: the documents, a real capped run, and the checks

What it builds. Nothing new. It brings the documents up to date, runs the harness as the team would, and records what happened.

`docs/SPEC.md`: the manual moves out of "Not for now" and into the work, the agent reads the sections it needs, the team sees the run's to-do list and what the agent read, and the queue's statuses include a claim left for a handler.

`docs/TECH_STACK.md`: the agent section describes two agents, the middleware, the section reads and low reasoning; the backend section adds the run operations.

`docs/STATUS.md`: what is built, the commands (`uv run -m agent`, `uv run -m agent --cap 5`, `uv run -m agent CLM-1001`, `npm run dev`, `npm run check`), how a failed claim behaves, and what the product still does not do.

Success criteria:

- [ ] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is, with no claim that the manual is out of scope.
- [ ] `uv run -m backend.seed` prints `Seeded 25 claims, 50 policies, 49 customers and 3 handlers.`
- [ ] `uv run -m agent --cap 5` on the default model works five claims and prints `Worked 5 claims.` with the run's summary.
- [ ] Afterwards 20 claims are `waiting`, five are not, and none is `in_progress`; no claim is decided twice and no payment is made twice.
- [ ] The dashboard shows the run's to-do list completed and its summary, and each of the five worked claims shows the sections the agent read.
- [ ] `npm run check` is green: ruff, pyright, pytest with 80% coverage, Prettier, ESLint, `tsc`, vitest with 80% coverage, and Playwright.
- [ ] Each phase is committed as it is met, with `npm run check` green in the hook, the plan's boxes are ticked as they are met, and nothing is pushed.

## What this build does not do

- No scoring against `data/evals/`, and nothing reads that folder. The instructions are written from `docs/HARNESS.md`, the wording and the manual, as the brief asks.
- No sign-in, no real payments, no messages to customers.
- No button in the dashboard to start a run. The agent runs from the command line, as the course does.
- No model or tool outside our own agent: no LangGraph graph service, no MCP, no Gateway. Those are later days.
- The manual's sections on customer data, letters and records say how a handler works; the agent takes the rules that settle a decision (sections 2, 3, 5, 6, 7, 8, 9, 10 and 13) and records the decision on the claim.
- The agent still cannot read documents attached to a claim as files: the documents in `data/` are text and stay text.

## One decision for you

The brief says a claim that fails twice is "left for a handler", and the queue page has to show where every claim stands, so I am adding `needs_handler` as a fifth claim status. It is the smallest change that keeps a failed claim out of the agent's way and visible to the team. If you would rather keep the four statuses of `docs/SPEC.md` and show a failed claim as `Waiting` with a note, say so before I start, and I will hold the failure count in the claim's steps instead.

## The demo at the end

1. `uv run -m backend.seed`, then `npm run dev`, and show the queue of 25 waiting claims with `No run yet.`
2. `uv run -m agent --cap 5` in one terminal, with the queue page beside it: the to-do list appears, items move to `In progress` and `Done`, and claims leave `Waiting`.
3. Open one worked claim: the sections the agent read, the decision and the steps, in order.
4. Show that 20 claims are still waiting, and that the run's summary says what it did.
5. `npm run check`.
