import { expect, test } from "@playwright/test";

test("the agent's instructions are shown read only", async ({ page }) => {
  await page.goto("/#/instructions");

  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  const instructions = page.locator("pre.instructions");
  await expect(instructions).toContainText(
    "You decide travel insurance claims for UnderCover Travel Insurance.",
  );
  await expect(instructions).toContainText(
    "You are done when you have recorded your decision, and paid it if it was an approval of $1,000 or less.",
  );
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
