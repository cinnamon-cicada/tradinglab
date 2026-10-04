import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("scrubber moves evidence to the selected point in time", async ({ page }) => {
  await page.goto("/narratives/tsla-robotaxi-scrutiny");
  await expect(page.getByRole("heading", { name: "Robotaxi rollout meets regulator scrutiny" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Synchronised price/ })).toBeVisible();

  const evidence = page.getByRole("region", { name: "Evidence" });
  await expect(evidence.getByRole("listitem").first()).toBeVisible();
  const scrubber = page.getByRole("slider", { name: "Time scrubber" });
  await scrubber.focus();
  for (let i = 0; i < 24; i++) await page.keyboard.press("ArrowLeft");
  await expect(page).toHaveURL(/at=/);
  const cutoff = (await evidence.getByText(/Published before/).textContent())!.replace("Published before ", "");
  const times = await evidence.locator("li button span.tabular-nums").allTextContents();
  expect(times.length).toBeGreaterThan(0);
  // Item stamps are "MM-DD HH:MM UTC"; the cutoff is "YYYY-MM-DD HH:MM UTC".
  for (const t of times) expect(t.slice(0, 11) <= cutoff.slice(5, 16)).toBeTruthy();

  const item = evidence.getByRole("button").first();
  await item.click();
  await expect(item).toHaveAttribute("aria-expanded", "true");
  await expect(evidence.getByRole("link", { name: "Open original source" }).first()).toBeVisible();
});

test("shows the sentiment-versus-reaction history", async ({ page }) => {
  await page.goto("/narratives/nvda-blackwell-demand?time_range=30d");
  await expect(page.getByText(/Sentiment vs. market reaction/)).toBeVisible();
  await expect(page.getByRole("table", { name: /Daily sentiment signal/ })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "missing" })).toBeVisible();
});

test("reports a missing narrative", async ({ page }) => {
  await page.goto("/narratives/does-not-exist");
  await expect(page.getByRole("alert").filter({ hasText: "does not exist" })).toBeVisible({ timeout: 15_000 });
});

test.describe("reduced motion", () => {
  test.use({ reducedMotion: "reduce" });
  test("disables decorative animation", async ({ page }) => {
    await page.goto("/narratives/fed-cut-odds");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const duration = await page.locator("header span.animate-pulse-dot").evaluate((el) => getComputedStyle(el).animationDuration);
    expect(parseFloat(duration)).toBeLessThan(0.1);
  });
});

test("story explorer and health have no serious accessibility violations", async ({ page }) => {
  for (const path of ["/narratives/fed-cut-odds", "/health"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const results = await new AxeBuilder({ page }).analyze();
    expect(results.violations.filter((v) => ["serious", "critical"].includes(v.impact ?? ""))).toEqual([]);
  }
});

test("data health lists degraded sources", async ({ page }) => {
  await page.goto("/health");
  await expect(page.getByRole("table", { name: /Ingestion health/ })).toBeVisible();
  await expect(page.getByRole("cell", { name: "degraded" }).first()).toBeVisible();
});
