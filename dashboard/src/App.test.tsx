import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { App } from "./App";

const claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled",
  story: "My flight home was canceled.",
  amount_claimed: 420,
  items: [],
  documents: [],
  status: "waiting",
  decision: null,
  payout: null,
  rationale: null,
  policy_section: null,
  decided_at: null,
  payment_status: "none",
  paid_amount: null,
  signed_off_by: null,
  signed_off_at: null,
  steps: [],
  reads: [],
};

const responses: Record<string, unknown> = {
  "/api/queue": [
    {
      claim_id: "CLM-1001",
      customer_id: "CUS-3001",
      customer_name: "Maya Patel",
      claim_type: "trip_delay",
      submitted_on: "2026-06-24",
      summary: "Flight home canceled",
      amount_claimed: 420,
      status: "waiting",
    },
  ],
  "/api/claims/CLM-1001": claim,
  "/api/policies/POL-2001": {
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    plan: "premium",
    add_ons: [],
    purchased_on: "2026-04-22",
    sold_through: "Meridian Air checkout",
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost: 3100,
    },
    travelers: ["Maya Patel"],
    status: "active",
  },
  "/api/customers/CUS-3001": {
    customer_id: "CUS-3001",
    name: "Maya Patel",
    email: "maya.patel@example.com",
    phone: "+1 201 555 0143",
    date_of_birth: "1988-03-14",
    address: {
      street: "48 Wayne Street",
      city: "Jersey City",
      state: "NJ",
      zip: "07302",
    },
    customer_since: "2023-04-11",
    previous_claims: [],
  },
  "/api/handlers": [],
  "/api/run": null,
  "/api/instructions": {
    queue: "# Running the queue",
    claim: "# Working a claim",
  },
};

function stubBackend(): void {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const url = input instanceof Request ? input.url : String(input);
      const path = new URL(url, "http://localhost").pathname;
      const body = path in responses ? responses[path] : {};
      return Promise.resolve(new Response(JSON.stringify(body)));
    }),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("opens on the queue", async () => {
  stubBackend();
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
  expect(screen.getByText("Maya Patel")).toBeDefined();
});

it("opens a claim from its hash", async () => {
  stubBackend();
  window.location.hash = "#/claims/CLM-1001";
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: /CLM-1001/ }),
  ).toBeDefined();
});

it("keeps the queue tab current on a claim", async () => {
  stubBackend();
  window.location.hash = "#/claims/CLM-1001";
  render(<App />);
  await screen.findByRole("heading", { name: /CLM-1001/ });
  expect(
    screen.getByRole("link", { name: "Queue" }).getAttribute("aria-current"),
  ).toBe("page");
});

it("follows a change of hash", async () => {
  stubBackend();
  render(<App />);
  await screen.findByRole("heading", { name: "Claims queue" });
  window.location.hash = "#/claims/CLM-1001";
  expect(
    await screen.findByRole("heading", { name: /CLM-1001/ }),
  ).toBeDefined();
});

it("opens the agent's instructions", async () => {
  stubBackend();
  window.location.hash = "#/instructions";
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Agent instructions" }),
  ).toBeDefined();
});

it("says when the backend cannot be reached", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("{}", { status: 500 }))),
  );
  render(<App />);
  expect(await screen.findByText("Could not read /api/run: 500")).toBeDefined();
});
