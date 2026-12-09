import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { InstructionsPage } from "./Instructions";

const instructions = {
  queue:
    "# Running the queue\n\nYou run the UnderCover Agent's queue for UnderCover Travel Insurance.\n",
  claim:
    "# Working a claim\n\nYou decide one travel insurance claim for UnderCover Travel Insurance.\n",
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows both sets of instructions as read-only text", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify(instructions)))),
  );
  render(<InstructionsPage />);
  expect(
    await screen.findByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(screen.getByText(/# Running the queue/)).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.getByText(/# Working a claim/)).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("says when the instructions cannot be read", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("{}", { status: 503 }))),
  );
  render(<InstructionsPage />);
  expect(
    await screen.findByText("Could not read /api/instructions: 503"),
  ).toBeDefined();
});
