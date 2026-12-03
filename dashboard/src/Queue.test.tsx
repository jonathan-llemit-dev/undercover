import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { QueuePage } from "./Queue";

const claims = [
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
];

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function showQueue(): Promise<void> {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify(claims)))),
  );
  render(<QueuePage />);
  await screen.findByRole("heading", { name: "Claims queue" });
}

it("lists every claim with where it stands", async () => {
  await showQueue();
  expect(screen.getAllByRole("row")).toHaveLength(5);
  const badges = [...document.querySelectorAll("tbody .badge")];
  expect(badges.map((badge) => badge.textContent)).toEqual([
    "Waiting",
    "Waiting for sign-off",
    "In progress",
    "Decided",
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
  ]);
});

it("links each claim to its page", async () => {
  await showQueue();
  const link = screen.getByRole("link", { name: "CLM-1001" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1001");
});
