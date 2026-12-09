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

test("the queue shows the current run and its to-do list", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/runs", { data: { cap: 5 } });
  const run = (await created.json()) as { run_id: string };
  const planned = await request.put(`/api/runs/${run.run_id}/todos`, {
    data: {
      todos: [
        { title: "Work the trip delays first", status: "todo" },
        { title: "Work CLM-1001", status: "in_progress" },
        { title: "Leave the medical claim for a handler", status: "done" },
      ],
    },
  });
  expect(planned.ok()).toBeTruthy();

  await page.goto("/");

  await expect(page.getByRole("heading", { name: "This run" })).toBeVisible();
  await expect(page.getByText("Capped at 5 claims")).toBeVisible();
  await expect(page.getByText("0 of 5 worked")).toBeVisible();
  await expect(page.locator(".todos li")).toHaveCount(3);
  await expect(page.getByText("Work the trip delays first")).toBeVisible();
  const badges = page.locator(".todos .badge");
  await expect(badges).toHaveText(["To do", "In progress", "Done"]);
});

test("the to-do list keeps up while the run works", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/runs", { data: { cap: 5 } });
  const run = (await created.json()) as { run_id: string };
  await request.put(`/api/runs/${run.run_id}/todos`, {
    data: { todos: [{ title: "Work CLM-1001", status: "todo" }] },
  });

  await page.goto("/");
  await expect(page.getByText("Work CLM-1001")).toBeVisible();
  await expect(page.locator(".todos .badge")).toHaveText(["To do"]);

  await request.put(`/api/runs/${run.run_id}/todos`, {
    data: { todos: [{ title: "Work CLM-1001", status: "done" }] },
  });
  await expect(page.locator(".todos .badge")).toHaveText(["Done"]);

  await request.post(`/api/runs/${run.run_id}/finish`, {
    data: { summary: "Worked one claim and approved it." },
  });
  await expect(
    page.getByText("Worked one claim and approved it."),
  ).toBeVisible();
});

test("a claim left for a handler stands out in the queue", async ({
  page,
  request,
}) => {
  for (let attempt = 0; attempt < 2; attempt += 1) {
    await request.post("/api/claims/CLM-1009/fail", {
      data: { message: "The model timed out" },
    });
  }

  await page.goto("/");

  await expect(
    page.locator(".count", { hasText: "Needs a handler" }),
  ).toContainText("1");
  await expect(page.locator("tbody tr", { hasText: "CLM-1009" })).toContainText(
    "Needs a handler",
  );
});
