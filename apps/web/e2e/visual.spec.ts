import { expect, test } from "@playwright/test";

// Visual regression for the two main screens, against the deterministic fixture data set.
test.describe("visual regression", () => {
  test.beforeEach(() => test.skip(test.info().project.name !== "desktop", "desktop baseline only"));
  test.use({ reducedMotion: "reduce" });

  test("main chart", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("table", { name: /Daily sentiment signal/ })).toBeVisible();
    await page.waitForTimeout(500);
    await expect(page).toHaveScreenshot("main-chart.png", { maxDiffPixelRatio: 0.02 });
  });

  test("signal board", async ({ page }) => {
    await page.goto("/signals");
    await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
    await expect(page).toHaveScreenshot("signal-board.png", { maxDiffPixelRatio: 0.02 });
  });

  test("story explorer", async ({ page }) => {
    await page.goto("/narratives/tsla-robotaxi-scrutiny");
    await expect(page.getByRole("region", { name: "Evidence" }).getByRole("listitem").first()).toBeVisible();
    await page.waitForTimeout(500);
    await expect(page).toHaveScreenshot("story-explorer.png", { fullPage: true, maxDiffPixelRatio: 0.02 });
  });
});
