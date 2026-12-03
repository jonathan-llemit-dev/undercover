import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { InstructionsPage } from "./Instructions";

const instructions = "# The UnderCover Agent\n\nYou decide claims.\n";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the agent's instructions as read-only text", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(new Response(JSON.stringify({ text: instructions }))),
    ),
  );
  render(<InstructionsPage />);
  expect(await screen.findByText(/# The UnderCover Agent/)).toBeDefined();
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
