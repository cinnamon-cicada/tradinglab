import { defineConfig, devices } from "@playwright/test";

const API_PORT = 8765;
const WEB_PORT = 3100;
// Cloud sandboxes ship a pinned Chromium; fall back to Playwright's own download elsewhere.
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    launchOptions: executablePath ? { executablePath } : {},
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } } },
    { name: "tablet", use: { ...devices["Desktop Chrome"], viewport: { width: 820, height: 1180 }, hasTouch: true } },
  ],
  webServer: [
    {
      command: `cd ../.. && TL_DATA_MODE=fixtures TL_CORS_ORIGINS='["http://localhost:${WEB_PORT}"]' uv run uvicorn tradinglab_api.main:app_factory --factory --port ${API_PORT}`,
      url: `http://localhost:${API_PORT}/api/sources/health`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `NEXT_PUBLIC_API_URL=http://localhost:${API_PORT} npm run build && npx next start -p ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
});
