import { expect, test } from "@playwright/test";

const apiBase = process.env.PLAYWRIGHT_API_URL ?? "http://127.0.0.1:8000";

test.describe("stack smoke", () => {
  test("API /api/health responds", async ({ request }) => {
    const res = await request.get(`${apiBase}/api/health`);
    expect(res.ok(), await res.text()).toBeTruthy();
  });

  test("OpenAPI schema available", async ({ request }) => {
    const res = await request.get(`${apiBase}/openapi.json`);
    expect(res.ok(), await res.text()).toBeTruthy();
    const body = await res.json();
    expect(body.openapi).toBeDefined();
    expect(body.paths).toBeDefined();
  });
});
