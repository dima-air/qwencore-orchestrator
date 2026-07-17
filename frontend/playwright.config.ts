import { defineConfig } from "@playwright/test";

/**
 * E2E: запуск из `smartlms/frontend` при поднятом стеке (API на 8000 по умолчанию).
 * CI: integration-tests job после `docker compose up`.
 */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  use: {
    trace: "on-first-retry",
  },
});
