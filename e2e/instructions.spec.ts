import { expect, test } from "@playwright/test";

test("the agent's instructions are shown read only", async ({ page }) => {
  await page.goto("/#/instructions");

  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Running the queue" }),
  ).toBeVisible();
  const queue = page.locator("pre.instructions").first();
  await expect(queue).toContainText(
    "You run the UnderCover Agent's queue for UnderCover Travel Insurance.",
  );
  await expect(queue).toContainText("check_missed_claims");
  await expect(
    page.getByRole("heading", { name: "Working a claim" }),
  ).toBeVisible();
  const claim = page.locator("pre.instructions").nth(1);
  await expect(claim).toContainText(
    "You decide one travel insurance claim for UnderCover Travel Insurance.",
  );
  await expect(claim).toContainText("claims manual");
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
