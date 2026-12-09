# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy, our policy wording and our claims manual. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. It works the queue in runs. For each run it:

- plans its work as a to-do list, and keeps the list up to date as it goes
- chooses the order to work the claims in
- hands each claim to a fresh helper that works that one claim from a clean start
- finishes with a short summary for the team

For each claim, the helper should:

- read the claim, the customer's policy and claim history
- find and read the sections of the policy wording and the claims manual that settle the claim
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy

A run works every waiting claim it is given, or is capped at a number of claims for a trial, leaving the rest waiting. Our goal is to handle claims straight through, as accurately as our handlers do.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, decided or left for a handler.
- The current run's plan, above the queue: how many claims it may work, how far it has got, and each item of its to-do list, so we can see what the agent means to do.
- Each claim in full, with the agent's decision and its reasons.
- The sections of the wording and the manual the agent read while working the claim.
- What the agent is doing on a claim while it works, step by step.
- The agent's instructions, for running the queue and for working a claim, read only.

## Rules

- A payout over $1,000 needs a handler's sign-off. The agent can approve such a claim, but the payment waits until a handler signs off. The system must block the payment until then, even if the agent tries to pay.
- Decisions follow the policy wording, and the claims manual where the wording leaves something open.
- A claim that fails before it is decided goes back in the queue to be tried again. A claim that fails twice is left for a handler.
- No claim is ever decided or paid twice.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- Amounts are in US dollars.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- No sign-in. Everyone who uses the screens sees everything.
- No real payments.
- No messages to customers.
