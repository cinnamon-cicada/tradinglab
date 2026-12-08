import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("pin narratives, compare them, and save a snapshot to the notebook", async ({ page }) => {
  // Projects share the fixture API's in-memory notebook, so titles must be unique per project.
  const title = `E2E robotaxi vs chips (${test.info().project.name})`;
  await page.goto("/narratives/tsla-robotaxi-scrutiny");
  await page.getByRole("button", { name: /Pin .* to comparison/ }).click();
  await page.goto("/narratives/nvda-blackwell-demand");
  await page.getByRole("button", { name: /Pin .* to comparison/ }).click();

  const tray = page.getByRole("complementary", { name: "Comparison tray" });
  await expect(tray.getByRole("listitem")).toHaveCount(2);
  await tray.getByRole("link", { name: "Compare →" }).click();

  await expect(page).toHaveURL(/\/compare\?ids=tsla-robotaxi-scrutiny,nvda-blackwell-demand/);
  await expect(page.getByRole("img", { name: /Attention and sentiment of the compared narratives/ })).toBeVisible();
  const table = page.getByRole("table", { name: /compared narrative/ });
  await expect(table.getByRole("row")).toHaveCount(3);

  await page.getByRole("button", { name: "Raw" }).click();
  await expect(page).toHaveURL(/scale=raw/);
  await page.getByRole("button", { name: "Remove nvda-blackwell-demand from comparison" }).click();
  await expect(table.getByRole("row")).toHaveCount(2);
  await page.getByLabel("Add narrative").selectOption("nvda-blackwell-demand");
  await expect(table.getByRole("row")).toHaveCount(3);

  await page.getByRole("button", { name: "Save snapshot" }).click();
  const form = page.getByRole("form", { name: "Save snapshot" });
  await form.getByLabel("Title").fill(title);
  await form.getByLabel("Thesis").fill("AI demand outlasts the robotaxi headlines.");
  await form.getByLabel("Invalidation condition").fill("Blackwell orders are cut.");
  await form.getByRole("button", { name: "Save to notebook" }).click();

  await expect(page).toHaveURL(/\/notebook\/[0-9a-f]+$/);
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Invalidation condition" })).toHaveValue("Blackwell orders are cut.");
  await expect(page.getByRole("region", { name: "Evidence as captured" }).getByRole("link").first()).toBeVisible();

  await page.getByRole("textbox", { name: "Notes" }).fill("Revisit after deliveries.");
  await page.getByRole("button", { name: "Save notes" }).click();
  await expect(page.getByRole("status").filter({ hasText: /^Saved / })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Export Markdown" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/^tradinglab-.*\.md$/);

  await page.goto("/notebook");
  await expect(page.getByRole("link", { name: new RegExp(title.replace(/[()]/g, "\\$&")) })).toBeVisible();
});

test("compare and notebook have no serious accessibility violations", async ({ page }) => {
  for (const path of ["/compare?ids=fed-cut-odds,nvda-blackwell-demand", "/notebook"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const results = await new AxeBuilder({ page }).analyze();
    expect(results.violations.filter((v) => ["serious", "critical"].includes(v.impact ?? ""))).toEqual([]);
  }
});

test("an empty comparison explains how to start", async ({ page }) => {
  await page.goto("/compare");
  await expect(page.getByText("Nothing to compare yet.")).toBeVisible();
});
