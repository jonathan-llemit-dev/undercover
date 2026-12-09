import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { QueueClaim, Run } from "./api";
import { QueuePage } from "./Queue";

const claims: QueueClaim[] = [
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
  {
    claim_id: "CLM-1002",
    customer_id: "CUS-3002",
    customer_name: "Tom Becker",
    claim_type: "baggage",
    submitted_on: "2026-07-20",
    summary: "Suitcase lost",
    amount_claimed: 1150,
    status: "waiting_for_sign_off",
  },
  {
    claim_id: "CLM-1003",
    customer_id: "CUS-3003",
    customer_name: "Ana Ruiz",
    claim_type: "emergency_medical",
    submitted_on: "2026-08-02",
    summary: "Hospital visit",
    amount_claimed: 3800,
    status: "in_progress",
  },
  {
    claim_id: "CLM-1004",
    customer_id: "CUS-3004",
    customer_name: "Liam Chen",
    claim_type: "baggage_delay",
    submitted_on: "2026-08-09",
    summary: "Bag arrived late",
    amount_claimed: 186,
    status: "decided",
  },
  {
    claim_id: "CLM-1005",
    customer_id: "CUS-3005",
    customer_name: "Noor Haddad",
    claim_type: "passport",
    submitted_on: "2026-08-12",
    summary: "Passport lost",
    amount_claimed: 240,
    status: "needs_handler",
  },
];

const run: Run = {
  run_id: "RUN-1",
  cap: 5,
  started_at: "2026-12-09T10:00:00+00:00",
  finished_at: null,
  summary: null,
  todos: [
    { title: "Work the trip delays", status: "todo" },
    { title: "Work CLM-1001", status: "in_progress" },
    { title: "Leave the passport claim for a handler", status: "done" },
  ],
  claims: ["CLM-1001", "CLM-1002", "CLM-1003"],
  waiting: [],
  slots_left: 2,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stubBackend(current: Run | null): void {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const url = input instanceof Request ? input.url : String(input);
      const path = new URL(url, "http://localhost").pathname;
      const body = path === "/api/run" ? current : claims;
      return Promise.resolve(new Response(JSON.stringify(body)));
    }),
  );
}

async function showQueue(current: Run | null = run): Promise<void> {
  stubBackend(current);
  render(<QueuePage />);
  await screen.findByRole("heading", { name: "Claims queue" });
}

it("lists every claim with where it stands", async () => {
  await showQueue();
  expect(screen.getAllByRole("row")).toHaveLength(6);
  const badges = [...document.querySelectorAll("tbody .badge")];
  expect(badges.map((badge) => badge.textContent)).toEqual([
    "Waiting",
    "Waiting for sign-off",
    "In progress",
    "Decided",
    "Needs a handler",
  ]);
});

it("writes money as the brand does", async () => {
  await showQueue();
  expect(screen.getByText("$1,150.00")).toBeDefined();
});

it("writes dates plainly", async () => {
  await showQueue();
  expect(screen.getByText("24 Jun 2026")).toBeDefined();
});

it("names the claim type", async () => {
  await showQueue();
  expect(screen.getByText("Trip delay")).toBeDefined();
  expect(screen.getByText("Emergency medical")).toBeDefined();
});

it("counts the claims in each state", async () => {
  await showQueue();
  const counts = [...document.querySelectorAll(".count")];
  expect(counts.map((count) => count.textContent)).toEqual([
    "1Waiting",
    "1In progress",
    "1Waiting for sign-off",
    "1Decided",
    "1Needs a handler",
  ]);
});

it("shows the run's plan above the table", async () => {
  await showQueue();
  expect(screen.getByRole("heading", { name: "This run" })).toBeDefined();
  expect(screen.getByText("Capped at 5 claims")).toBeDefined();
  expect(screen.getByText("3 of 5 worked")).toBeDefined();
  expect(screen.getByText("Work the trip delays")).toBeDefined();
  const badges = [...document.querySelectorAll(".todos .badge")];
  expect(badges.map((badge) => badge.textContent)).toEqual([
    "To do",
    "In progress",
    "Done",
  ]);
  const panel = screen
    .getByRole("heading", { name: "This run" })
    .closest(".panel");
  const table = document.querySelector("table");
  expect(panel).not.toBeNull();
  expect(table).not.toBeNull();
  if (panel === null || table === null) {
    throw new Error("The run panel and the table should both be on the page");
  }
  expect(
    panel.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
});

it("names a to-do left for a handler", async () => {
  await showQueue({
    ...run,
    todos: [
      { title: "Leave CLM-1005 for a handler", status: "left_for_handler" },
    ],
  });
  expect(screen.getByText("Left for a handler")).toBeDefined();
});

it("shows the summary of a finished run", async () => {
  await showQueue({
    ...run,
    finished_at: "2026-12-09T10:20:00+00:00",
    summary: "Worked three claims and approved two.",
  });
  expect(
    screen.getByText("Worked three claims and approved two."),
  ).toBeDefined();
});

it("says when there has not been a run", async () => {
  await showQueue(null);
  expect(screen.getByText("No run yet.")).toBeDefined();
  expect(screen.getAllByRole("row")).toHaveLength(6);
});

it("says when the run has no to-dos yet", async () => {
  await showQueue({ ...run, todos: [] });
  expect(screen.getByText("No to-dos yet.")).toBeDefined();
});

it("links each claim to its page", async () => {
  await showQueue();
  const link = screen.getByRole("link", { name: "CLM-1001" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1001");
});
