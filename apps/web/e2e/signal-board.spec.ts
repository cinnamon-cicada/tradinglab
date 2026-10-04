import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("ranks narratives and keeps filters in the URL", async ({ page }) => {
  await page.goto("/signals");
  await expect(page.getByRole("heading", { name: "Emerging narratives" })).toBeVisible();
  const rows = page.getByRole("main").getByRole("listitem").filter({ has: page.getByRole("heading", { level: 2 }) });
  await expect(rows).toHaveCount(9);

  await page.getByLabel("Asset").selectOption("NVDA");
  await expect(page).toHaveURL(/asset=NVDA/);
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("Blackwell");

  await page.reload();
  await expect(page.getByLabel("Asset")).toHaveValue("NVDA");
});

test("switches between list, momentum map and timeline views", async ({ page }) => {
  await page.goto("/signals");
  await page.getByRole("button", { name: "Momentum map" }).click();
  await expect(page).toHaveURL(/view=map/);
  await expect(page.getByRole("img", { name: /Momentum versus sentiment/ })).toBeVisible();
  await page.getByRole("button", { name: "Timeline" }).click();
  await expect(page.getByRole("img", { name: /Attention timeline/ })).toBeVisible();
});

test("shows an empty state when filters exclude everything", async ({ page }) => {
  await page.goto("/signals?asset=ZZZZ");
  await expect(page.getByText("No narratives match these filters.")).toBeVisible();
});

test("shows a loading state, then a recoverable error when the API fails", async ({ page }) => {
  let fail = true;
  await page.route("**/api/signals**", async (route) => {
    if (fail) {
      await new Promise((r) => setTimeout(r, 300));
      return route.fulfill({ status: 503, json: { error: { code: "unavailable", message: "Signals are temporarily unavailable" } } });
    }
    return route.fallback();
  });
  await page.goto("/signals");
  await expect(page.getByRole("status", { name: "Loading signals" })).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: "Signals are temporarily unavailable" })).toBeVisible({
    timeout: 15_000,
  });
  fail = false;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: /Blackwell/ })).toBeVisible();
});

test("is keyboard navigable into a narrative", async ({ page }) => {
  await page.goto("/signals");
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  const first = page.getByRole("main").getByRole("link").first();
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1 })).not.toHaveText("Emerging narratives");
  await expect(page).toHaveURL(/\/narratives\//);
});

test("has no serious accessibility violations", async ({ page }) => {
  await page.goto("/signals");
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.filter((v) => ["serious", "critical"].includes(v.impact ?? ""))).toEqual([]);
});
