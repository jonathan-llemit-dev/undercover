import { expect, test } from "@playwright/test";

test("the queue lists every claim with where it stands", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await expect(
    page.getByRole("link", { name: "CLM-1001", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Maya Patel")).toBeVisible();
});

test("a claim opens from the queue", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1001", exact: true }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1001/);
});
