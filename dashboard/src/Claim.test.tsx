import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { Claim } from "./api";
import { ClaimPage } from "./Claim";

const policy = {
  policy_id: "POL-2002",
  customer_id: "CUS-3002",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-05-02",
  sold_through: "Meridian Air checkout",
  trip: {
    destination: "Prague, Czech Republic",
    departs_on: "2026-06-14",
    returns_on: "2026-06-28",
    trip_cost: 2400,
  },
  travelers: ["Tom Becker"],
  status: "active",
};

const customer = {
  customer_id: "CUS-3002",
  name: "Tom Becker",
  email: "tom.becker@example.com",
  phone: "+1 414 555 0110",
  date_of_birth: "1979-02-11",
  address: {
    street: "12 Lake Drive",
    city: "Milwaukee",
    state: "WI",
    zip: "53202",
  },
  customer_since: "2021-03-08",
  previous_claims: [
    {
      claim_id: "CLM-0311",
      filed_on: "2024-05-02",
      incident_date: "2024-04-21",
      claim_type: "baggage_delay",
      summary: "Bag arrived a day late in Lisbon",
      outcome: "approved",
      amount_paid: 90,
    },
  ],
};

const handlers = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    email: "dana.whitfield@undercover.example",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-02",
    name: "Marcus Oyelaran",
    role: "Claims Handler",
    email: "marcus.oyelaran@undercover.example",
    can_approve_over_limit: true,
  },
];

function makeClaim(overrides: Partial<Claim> = {}): Claim {
  return {
    claim_id: "CLM-1002",
    policy_id: "POL-2002",
    customer_id: "CUS-3002",
    claim_type: "baggage",
    submitted_on: "2026-07-20",
    incident_date: "2026-06-21",
    incident_location: "Frankfurt, Germany",
    summary: "Suitcase lost on a connecting flight",
    story: "My suitcase never arrived in Prague.",
    amount_claimed: 1150,
    items: [
      { description: "Hard-shell suitcase", category: "luggage", amount: 280 },
    ],
    documents: [
      {
        name: "Northwind Airlines lost baggage report",
        type: "carrier_report",
        content: "One checked bag, tag NW 771204, not delivered.",
      },
    ],
    status: "waiting_for_sign_off",
    decision: "approve",
    payout: 1150,
    rationale:
      "The bag was lost in the carrier's care and section 5 covers it.",
    policy_section: "Section 5, Baggage and Personal Effects",
    decided_at: "2026-12-04T01:00:00+00:00",
    payment_status: "pending",
    paid_amount: null,
    signed_off_by: null,
    signed_off_at: null,
    steps: [
      { seq: 1, at: "2026-12-04T00:59:00+00:00", message: "Read the claim" },
      {
        seq: 2,
        at: "2026-12-04T00:59:30+00:00",
        message: "Read the policy wording",
      },
    ],
    reads: [],
    ...overrides,
  };
}

function stubBackend(
  claim: Claim,
  postFailure: string | null = null,
): { url: string; body: unknown }[] {
  const calls: { url: string; body: unknown }[] = [];
  const responses: Record<string, unknown> = {
    [`/api/claims/${claim.claim_id}`]: claim,
    [`/api/policies/${claim.policy_id}`]: policy,
    [`/api/customers/${claim.customer_id}`]: customer,
    "/api/handlers": handlers,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = input instanceof Request ? input.url : String(input);
      const path = new URL(url, "http://localhost").pathname;
      calls.push({ url: path, body: init?.body });
      const failed =
        postFailure !== null && init?.method === "POST"
          ? new Response(JSON.stringify({ detail: postFailure }), {
              status: 409,
            })
          : null;
      if (failed !== null) {
        return Promise.resolve(failed);
      }
      return Promise.resolve(
        new Response(JSON.stringify(responses[path] ?? {})),
      );
    }),
  );
  return calls;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the claim in full", async () => {
  stubBackend(makeClaim());
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByText("My suitcase never arrived in Prague."),
  ).toBeDefined();
  expect(screen.getByText("Hard-shell suitcase")).toBeDefined();
  expect(
    screen.getByText("Northwind Airlines lost baggage report"),
  ).toBeDefined();
  expect(screen.getByText("Premium")).toBeDefined();
  expect(screen.getByText("Bag arrived a day late in Lisbon")).toBeDefined();
  expect(screen.getAllByText("$1,150.00")).toHaveLength(2);
});

it("shows the decision, the reasons and the section", async () => {
  stubBackend(makeClaim());
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByText("Section 5, Baggage and Personal Effects"),
  ).toBeDefined();
  expect(
    screen.getByText(
      "The bag was lost in the carrier's care and section 5 covers it.",
    ),
  ).toBeDefined();
});

it("shows what the agent did", async () => {
  stubBackend(makeClaim());
  render(<ClaimPage claimId="CLM-1002" />);
  expect(await screen.findByText("Read the claim")).toBeDefined();
  expect(screen.getByText("Read the policy wording")).toBeDefined();
});

it("shows the sections the agent read", async () => {
  stubBackend(
    makeClaim({
      reads: [
        {
          document: "claims_manual",
          section: "10",
          title: "Meals without receipts",
          at: "2026-12-04T00:59:15+00:00",
        },
        {
          document: "policy_wording",
          section: "3",
          title: "Trip Delay",
          at: "2026-12-04T00:59:20+00:00",
        },
      ],
    }),
  );
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByText("Claims manual · 10. Meals without receipts"),
  ).toBeDefined();
  expect(screen.getByText("Policy wording · 3. Trip Delay")).toBeDefined();
});

it("says when the agent has read nothing", async () => {
  stubBackend(makeClaim());
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByText("The agent has not read anything yet."),
  ).toBeDefined();
});

it("says when the agent has not decided yet", async () => {
  stubBackend(
    makeClaim({
      status: "waiting",
      decision: null,
      payout: null,
      rationale: null,
      policy_section: null,
      payment_status: "none",
      steps: [],
    }),
  );
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByText("The agent has not decided this claim yet."),
  ).toBeDefined();
  expect(screen.getByText("No payment to make.")).toBeDefined();
});

it("holds a payment over $1,000 until a handler signs off", async () => {
  const calls = stubBackend(makeClaim());
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByText(
      "A payment over $1,000 waits for a handler's sign-off.",
    ),
  ).toBeDefined();

  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));

  await waitFor(() => {
    expect(calls.some((call) => call.url.endsWith("/sign-off"))).toBe(true);
  });
  const sent = calls.find((call) => call.url.endsWith("/sign-off"));
  expect(sent?.body).toBe(JSON.stringify({ handler_id: "HND-01" }));
});

it("pays an approval once a handler has signed off", async () => {
  const calls = stubBackend(
    makeClaim({
      status: "decided",
      payout: 240,
      signed_off_by: "Dana Whitfield",
    }),
  );
  render(<ClaimPage claimId="CLM-1002" />);
  fireEvent.click(await screen.findByRole("button", { name: "Pay $240.00" }));

  await waitFor(() => {
    expect(calls.some((call) => call.url.endsWith("/pay"))).toBe(true);
  });
  const sent = calls.find((call) => call.url.endsWith("/pay"));
  expect(sent?.body).toBe(JSON.stringify({ amount: 240 }));
});

it("says when a claim has been paid", async () => {
  stubBackend(
    makeClaim({
      status: "decided",
      payout: 240,
      payment_status: "paid",
      paid_amount: 240,
      signed_off_by: "Dana Whitfield",
    }),
  );
  render(<ClaimPage claimId="CLM-1002" />);
  expect(await screen.findByText("Paid $240.00")).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows why an action was refused", async () => {
  stubBackend(
    makeClaim(),
    "A payment over $1,000 waits for a handler's sign-off",
  );
  render(<ClaimPage claimId="CLM-1002" />);
  fireEvent.click(await screen.findByRole("button", { name: "Sign off" }));
  expect(
    await screen.findByText(
      "A payment over $1,000 waits for a handler's sign-off",
    ),
  ).toBeDefined();
});
