import { loadEnvConfig } from "@next/env";
import { defineConfig, devices } from "@playwright/test";

// E2E tests need a running Supabase (e.g. local stack on :54321) with:
//   - both migrations applied and `securities` seeded (at least AAPL),
//   - email confirmations disabled, so signup returns a session,
//   - NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY / SUPABASE_SERVICE_ROLE_KEY and
//     UNSUBSCRIBE_SIGNING_SECRET in .env.local (loaded below, so the tests see the same flags as the app).
// Tests create their own single-use invite with the service role (rpc create_invite).
// First run: `npx playwright install chromium`.
loadEnvConfig(process.cwd());

const PORT = Number(process.env.PORT ?? 3000);
const baseURL = process.env.E2E_BASE_URL ?? `http://localhost:${PORT}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  timeout: 90_000,
  use: {
    baseURL,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: "npm run dev",
        url: baseURL,
        reuseExistingServer: !process.env.CI,
        timeout: 180_000,
      },
});
