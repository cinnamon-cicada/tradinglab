import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("main page is the sentiment-vs-market chart with a ticker selector", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Sentiment vs. the market" })).toBeVisible();
  await expect(page.getByRole("img", { name: /S&P 500 daily close above consolidated daily text sentiment/ })).toBeVisible();
  await expect(page.getByRole("table", { name: /Daily sentiment signal/ })).toBeVisible();
});

test("ticker column shows five rows with the selection in the middle", async ({ page }) => {
  await page.goto("/");
  const wheel = page.getByRole("listbox", { name: /Tickers/ });
  const rows = wheel.getByRole("option");
  await expect(rows).toHaveCount(5);
  // The benchmark is selected by default and sits in the middle; the list wraps around it.
  await expect(rows.nth(2)).toHaveAttribute("aria-selected", "true");
  await expect(rows.nth(2)).toContainText("SPY");

  const fontSize = (i: number) => rows.nth(i).locator("span.font-mono").first().evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  const opacity = (i: number) => rows.nth(i).evaluate((el) => parseFloat(getComputedStyle(el).opacity));
  expect(await fontSize(2)).toBeGreaterThan(await fontSize(1));
  expect(await fontSize(1)).toBeGreaterThan(await fontSize(0));
  await expect.poll(() => opacity(0)).toBeLessThan(1);
  await expect.poll(() => opacity(4)).toBeLessThan(1);
  await expect.poll(() => opacity(1)).toBe(1);
});

test("keyboard, buttons, and clicks change the selected ticker and the chart", async ({ page }) => {
  await page.goto("/");
  const wheel = page.getByRole("listbox", { name: /Tickers/ });
  await wheel.focus();
  await page.keyboard.press("ArrowDown");
  await expect(page).toHaveURL(/symbol=AAPL/);
  await expect(page.getByRole("heading", { level: 2, name: /Apple · AAPL/ })).toBeVisible();
  await expect(page.getByRole("img", { name: /Apple daily close/ })).toBeVisible();

  await page.getByRole("button", { name: "Next ticker" }).click();
  await expect(page).toHaveURL(/symbol=BTC-USD/);

  // Clicking a row above the selection moves it to the middle.
  await wheel.getByRole("option", { name: /AAPL/ }).click();
  await expect(page).toHaveURL(/symbol=AAPL/);
  await expect(wheel.getByRole("option").nth(2)).toContainText("AAPL");

  await page.keyboard.press("Home");
  await expect(page).not.toHaveURL(/symbol=/);
  await page.getByRole("button", { name: "Previous ticker" }).click();
  await expect(page).toHaveURL(/symbol=TSLA/); // wraps around to the end
});

test("mouse wheel steps through tickers and the selection opens its story", async ({ page }) => {
  await page.goto("/?symbol=NVDA");
  const wheel = page.getByRole("listbox", { name: /Tickers/ });
  await expect(wheel.getByRole("option").nth(2)).toContainText("NVDA");
  await wheel.hover();
  await page.mouse.wheel(0, 120);
  await expect(page).toHaveURL(/symbol=PLTR/);
  await page.getByRole("link", { name: "Open story →" }).click();
  await expect(page).toHaveURL(/\/narratives\/pltr-valuation-debate/);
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
