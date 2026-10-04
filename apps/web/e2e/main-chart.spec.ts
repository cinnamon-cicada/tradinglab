import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("main page is the sentiment-vs-market chart with a ticker tape", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Sentiment vs. the market" })).toBeVisible();
  await expect(page.getByRole("img", { name: /S&P 500 daily close above consolidated daily text sentiment/ })).toBeVisible();
  await expect(page.getByRole("table", { name: /Daily sentiment signal/ })).toBeVisible();

  const tape = page.getByRole("region", { name: "Ticker tape" });
  // Only the first copy of the tape is exposed to assistive tech.
  await expect(tape.getByRole("link", { name: /NVDA/ })).toHaveCount(1);
  // The tape is always moving, so reach a ticker by keyboard focus (which also pauses it).
  const tsla = tape.getByRole("link", { name: /TSLA/ });
  await tsla.focus();
  await expect(page.locator(".ticker-track")).toHaveCSS("animation-play-state", "paused");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/narratives\/tsla-robotaxi-scrutiny/);
});

test("range toggle is kept in the URL", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "7d" }).click();
  await expect(page).toHaveURL(/time_range=7d/);
  await expect(page.getByRole("button", { name: "7d" })).toHaveAttribute("aria-pressed", "true");
});

test("links through to the full Signal Board", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Driving the last 24 hours" })).toBeVisible();
  await page.getByRole("link", { name: "All signals →" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Emerging narratives" })).toBeVisible();
});

test("ticker tape pauses on hover", async ({ page }) => {
  await page.goto("/");
  const track = page.locator(".ticker-track");
  await track.hover({ force: true });
  await expect(track).toHaveCSS("animation-play-state", "paused");
});

test.describe("reduced motion", () => {
  test.use({ reducedMotion: "reduce" });
  test("ticker tape becomes a static strip", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator(".ticker-track")).toHaveCSS("animation-name", "none");
    await expect(page.locator(".ticker-copy")).toBeHidden();
  });
});

test("shows a recoverable error when the market data fails", async ({ page }) => {
  let fail = true;
  await page.route("**/api/market**", (route) =>
    fail ? route.fulfill({ status: 503, json: { error: { code: "unavailable", message: "Market data is unavailable" } } }) : route.fallback(),
  );
  await page.goto("/");
  await expect(page.getByRole("alert").filter({ hasText: "Market data is unavailable" })).toBeVisible({ timeout: 15_000 });
  fail = false;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("img", { name: /daily close above/ })).toBeVisible();
});

test("main page has no serious accessibility violations", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("table", { name: /Daily sentiment signal/ })).toBeVisible();
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.filter((v) => ["serious", "critical"].includes(v.impact ?? ""))).toEqual([]);
});
