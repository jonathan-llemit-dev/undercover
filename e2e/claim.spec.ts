import { expect, test } from "@playwright/test";

test("a claim shows the claim in full, its documents and the steps", async ({
  page,
  request,
}) => {
  await request.post("/api/claims/CLM-1005/steps", {
    data: { message: "Read the claim, its items and its documents" },
  });

  await page.goto("/#/claims/CLM-1005");

  await expect(page.getByRole("heading", { name: /CLM-1005/ })).toBeVisible();
  await expect(page.locator(".story")).toContainText(
    "A giraffe called Daisy took it off the table",
  );
  await expect(
    page.getByText("Emergency passport fee", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByText("US Embassy receipt", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByText("The agent has not decided this claim yet."),
  ).toBeVisible();
  await expect(
    page.getByText("Read the claim, its items and its documents"),
  ).toBeVisible();
});

test("a claim shows the sections the agent read", async ({ page, request }) => {
  await request.post("/api/claims/CLM-1005/reads", {
    data: { document: "claims_manual", section: "10" },
  });

  await page.goto("/#/claims/CLM-1005");

  await expect(
    page.getByRole("heading", { name: "What the agent read" }),
  ).toBeVisible();
  await expect(
    page.getByText("Claims manual · 10. Meals without receipts"),
  ).toBeVisible();
});

test("a payment over $1,000 waits for a handler's sign-off", async ({
  page,
  request,
}) => {
  const decided = await request.post("/api/claims/CLM-1002/decision", {
    data: {
      decision: "approve",
      payout: 1150,
      rationale: "The bag was lost in the carrier's care.",
      policy_section: "Section 5, Baggage and Personal Effects",
    },
  });
  expect(decided.ok()).toBeTruthy();

  await page.goto("/#/claims/CLM-1002");

  await expect(
    page.getByText("A payment over $1,000 waits for a handler's sign-off."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Pay $1,150.00" })).toHaveCount(
    0,
  );

  await page.getByRole("button", { name: "Sign off" }).click();

  const pay = page.getByRole("button", { name: "Pay $1,150.00" });
  await expect(pay).toBeVisible();
  await pay.click();
  await expect(page.getByText("Paid $1,150.00")).toBeVisible();
});
