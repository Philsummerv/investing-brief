import { createHmac } from "node:crypto";
import { expect, test } from "@playwright/test";
import { createClient } from "@supabase/supabase-js";
import type { Database } from "../src/lib/database.types";

// Invite -> signup -> holdings (search + CSV import) -> preferences -> dashboard -> archive -> unsubscribe.
// See playwright.config.ts for the Supabase prerequisites. Branches on the same product flags the app
// was built with (defaults: format_only, SMS off).

const GOAL_AWARE = process.env.NEXT_PUBLIC_PERSONALIZATION_MODE === "goal_aware";
const SMS_ENABLED = process.env.NEXT_PUBLIC_SMS_ENABLED?.trim().toLowerCase() === "true";
const RISK_STATEMENT_COUNT = 5;

function adminClient() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY;
  if (!url || !key) throw new Error("E2E needs NEXT_PUBLIC_SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY");
  return createClient<Database>(url, key, { auth: { persistSession: false, autoRefreshToken: false } });
}

/** Single-use invite token via the service-role-only RPC (CONTRACTS #beta-access). */
async function createInvite(email: string | null = null): Promise<string> {
  const { data, error } = await adminClient().rpc("create_invite", {
    p_email: email,
    p_days: 1,
    p_created_by: "e2e",
  });
  if (error || !data) throw new Error(`create_invite failed: ${error?.message}`);
  return data;
}

test("invited user can sign up, add holdings, set preferences and unsubscribe", async ({ page }) => {
  const email = `e2e+${Date.now()}@example.com`;
  const invite = await createInvite();

  await test.step("signup requires an invite", async () => {
    await page.goto("/signup");
    await expect(page.getByText("investingbrief.ai is invite-only right now. Ask for an invite link.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign up with invite" })).toHaveCount(0);
  });

  await test.step("sign up with the invite and both clickwrap checkboxes", async () => {
    await page.goto(`/signup?invite=${invite}`);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill("correct-horse-battery");

    // Two separate, required, unchecked-by-default boxes (spec §11.2).
    const terms = page.getByRole("checkbox", { name: /I agree to the Investing Brief Terms of Service/ });
    const disclaimer = page.getByRole("checkbox", { name: /I understand that Investing Brief provides educational/ });
    for (const box of [terms, disclaimer]) {
      await expect(box).not.toBeChecked();
      await expect(box).toHaveAttribute("required", "");
      await box.check();
    }

    await page.getByRole("button", { name: "Sign up with invite" }).click();
    await expect(page).toHaveURL(/\/onboarding\/holdings$/);
  });

  await test.step("the invite is single-use", async () => {
    const { data } = await adminClient()
      .from("invites")
      .select("accepted_at")
      .not("accepted_at", "is", null)
      .eq("created_by", "e2e")
      .order("accepted_at", { ascending: false })
      .limit(1)
      .single();
    expect(data?.accepted_at).toBeTruthy();
  });

  await test.step("Continue needs at least one holding", async () => {
    await expect(page.getByRole("link", { name: "Continue" })).toHaveAttribute("aria-disabled", "true");
  });

  await test.step("add a holding with ticker autocomplete", async () => {
    // exact: the watchlist box ("Add a ticker to your watchlist") also matches a substring search.
    await page.getByRole("combobox", { name: "Ticker", exact: true }).fill("AAPL");
    await page.getByRole("option", { name: /^AAPL/ }).click();
    if (GOAL_AWARE) {
      await page.getByLabel("Position size (optional)").selectOption("shares");
      await page.getByLabel("Shares", { exact: true }).fill("10");
    } else {
      // Data minimization: format_only doesn't ask for position size.
      await expect(page.getByLabel("Position size (optional)")).toHaveCount(0);
      await expect(page.getByLabel("Shares", { exact: true })).toHaveCount(0);
    }
    await page.getByLabel("Account type", { exact: true }).selectOption("taxable");
    await page.getByRole("button", { name: "Add holding" }).click();

    const holdings = page.getByRole("table", { name: "Holdings" });
    await expect(holdings.getByRole("cell", { name: "AAPL", exact: true })).toBeVisible();
    if (GOAL_AWARE) await expect(holdings.getByText("10 sh")).toBeVisible();
  });

  await test.step("import a Fidelity CSV and see unmatched symbols", async () => {
    await page.getByRole("tab", { name: "Import CSV" }).click();
    const csv = [
      "Account Number,Account Name,Symbol,Description,Quantity,Last Price,Current Value",
      "Z12345678,ROTH IRA,AAPL,APPLE INC,5,$230.00,$1150.00",
      "Z12345678,ROTH IRA,ZZZZQ,NOT A REAL SECURITY,1,$1.00,$1.00",
      "Z12345678,ROTH IRA,SPAXX**,HELD IN MONEY MARKET,,,$100.00",
    ].join("\n");
    await page.getByLabel("Broker CSV file").setInputFiles({
      name: "Portfolio_Positions.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csv),
    });

    await expect(page.getByText("Fidelity format")).toBeVisible();
    await expect(page.getByText(/1 symbol not found/)).toBeVisible();
    await page.getByLabel("Account type for these holdings").selectOption("roth_ira");
    await page.getByRole("button", { name: "Import 1 holding" }).click();
    await expect(page.getByText("Imported 1 holding. Not imported: ZZZZQ. Add them with search.")).toBeVisible();
    await expect(page.getByRole("table", { name: "Holdings" }).getByText("Roth IRA")).toBeVisible();
  });

  await test.step("continue to preferences", async () => {
    await page.getByRole("link", { name: "Continue" }).click();
    await expect(page).toHaveURL(/\/onboarding\/questionnaire$/);
  });

  if (GOAL_AWARE) {
    await test.step("goals (goal_aware only)", async () => {
      await page.getByRole("button", { name: "Next" }).click();
      await expect(page.getByText("Pick at least one goal.")).toBeVisible();
      await page.getByLabel("Grow my money over time").check();
      await page.getByLabel("More than 10 years").check();
      await page.getByRole("button", { name: "Next" }).click();
    });

    await test.step("risk (goal_aware only)", async () => {
      const groups = page.getByRole("radiogroup");
      await expect(groups).toHaveCount(RISK_STATEMENT_COUNT);
      for (let i = 0; i < RISK_STATEMENT_COUNT; i++) {
        await groups.nth(i).getByLabel("Agree", { exact: true }).check();
      }
      await page.getByLabel("Hold and wait it out").check();
      await expect(page.getByText("4 / 5")).toBeVisible();
      await page.getByRole("button", { name: "Next" }).click();
    });
  } else {
    await test.step("format_only: 3 steps, no goal or risk questions", async () => {
      await expect(page.getByText("Step 1 of 3")).toBeVisible();
      await expect(page.getByText("What are your investing goals?")).toHaveCount(0);
      await expect(page.getByRole("radiogroup")).toHaveCount(0);
    });
  }

  await test.step("about you, then brief and chat", async () => {
    await page.getByRole("button", { name: "Next" }).click();
    await expect(page.getByText("Choose your experience level.")).toBeVisible();
    await page.getByLabel(/^Intermediate/).check();
    await page.getByLabel("Roth IRA").check();
    await page.getByRole("button", { name: "Next" }).click();

    await page.getByLabel("Standard (~5 min read)").check();
    await page.getByLabel("Dividends", { exact: true }).check();
    await page.getByRole("button", { name: "Next" }).click();
  });

  await test.step("notifications", async () => {
    // Weekend recap is hidden in the MVP (D6).
    await expect(page.getByText("Send a weekend recap")).toHaveCount(0);
    const time = page.getByLabel("Summary time");

    if (SMS_ENABLED) {
      await page.getByLabel("Email and SMS").check();
      // Picking SMS moves the untouched 07:00 default to 08:00; options run 8:00 AM-8:45 PM.
      await expect(time).toHaveValue("08:00");
      await expect(time.locator("option").first()).toHaveAttribute("value", "08:00");
      await expect(time.locator("option").last()).toHaveAttribute("value", "20:45");
      await page.getByLabel("Mobile number").fill(`(415) 555-${String(Date.now() % 10000).padStart(4, "0")}`);
      await time.selectOption("08:30");

      await page.getByRole("button", { name: "Finish" }).click();
      await expect(page.getByText("Please agree to receive text messages, or choose email delivery.")).toBeVisible();
      await page.getByRole("checkbox", { name: /I agree to receive recurring automated text messages/ }).check();
    } else {
      await expect(page.getByLabel(/Text message \(SMS\) — Coming soon/)).toBeDisabled();
      await expect(page.getByLabel(/Email and SMS — Coming soon/)).toBeDisabled();
      await expect(page.getByLabel("Mobile number")).toHaveCount(0);
      await expect(page.getByText(/I agree to receive recurring automated text messages/)).toHaveCount(0);

      // Email window: 7:00 AM-9:00 PM in quarter hours.
      await expect(time).toHaveValue("07:00");
      await expect(time.locator("option").first()).toHaveAttribute("value", "07:00");
      await expect(time.locator("option").last()).toHaveAttribute("value", "21:00");
      await time.selectOption("07:30");
    }
    await page.getByRole("button", { name: "Finish" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);
  });

  await test.step("dashboard first-brief state and archive", async () => {
    await expect(page.getByRole("heading", { name: "Today", exact: true })).toBeVisible();
    await expect(page.getByText(/Your first brief will be ready/)).toBeVisible();
    await expect(page.getByText("Educational information only — not investment, tax, or legal advice.").first()).toBeVisible();

    await page.getByRole("link", { name: "Brief archive" }).click();
    await expect(page).toHaveURL(/\/briefs$/);
    await expect(page.getByText(/No briefs yet. Your first will be ready/)).toBeVisible();

    // A past weekend day without a brief shows a state, not a 404.
    await page.goto("/briefs/2026-09-12");
    await expect(page.getByText(/Markets were closed on this day/)).toBeVisible();
  });

  await test.step("unsubscribe: GET confirms, POST acts", async () => {
    const secret = process.env.UNSUBSCRIBE_SIGNING_SECRET;
    test.skip(!secret, "UNSUBSCRIBE_SIGNING_SECRET not set");
    const admin = adminClient();
    const { data: profile } = await admin.from("profiles").select("user_id").eq("email", email).single();
    const userId = profile!.user_id;
    const token = `${Buffer.from(userId).toString("base64url")}.${createHmac("sha256", secret!).update(userId).digest("hex")}`;

    const countConsents = async () =>
      (await admin.from("consents").select("id", { count: "exact", head: true }).eq("user_id", userId)).count;
    const consentsBefore = await countConsents();

    await page.goto(`/unsubscribe?token=${token}`);
    await expect(page.getByRole("heading", { name: "Stop the daily brief email?" })).toBeVisible();
    await expect(page.getByText(/at e•••@example\.com/)).toBeVisible();
    // The GET changed nothing: no flag and no consent row.
    const before = await admin.from("profiles").select("email_unsubscribed").eq("user_id", userId).single();
    expect(before.data?.email_unsubscribed).toBe(false);
    expect(await countConsents()).toBe(consentsBefore);

    await page.getByRole("button", { name: "Unsubscribe" }).click();
    await expect(page).toHaveURL(/\/unsubscribed\?status=success$/);
    await expect(page.getByRole("heading", { name: "You're unsubscribed" })).toBeVisible();

    const after = await admin.from("profiles").select("email_unsubscribed").eq("user_id", userId).single();
    expect(after.data?.email_unsubscribed).toBe(true);
    const consent = await admin
      .from("consents")
      .select("channel_address")
      .eq("user_id", userId)
      .eq("type", "email_unsubscribe")
      .single();
    expect(consent.data?.channel_address).toBe(email.toLowerCase());
  });
});

test("unsubscribe endpoints never act on GET", async ({ page, request }) => {
  await page.goto("/unsubscribe?token=not-a-real-token");
  await expect(page.getByRole("heading", { name: "This link can't be used" })).toBeVisible();

  const res = await request.get("/api/unsubscribe?token=abc", { maxRedirects: 0 });
  expect(res.status()).toBe(303);
  expect(res.headers()["location"]).toContain("/unsubscribe?token=abc");

  const oneClick = await request.post("/api/unsubscribe?token=bad", {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    data: "List-Unsubscribe=One-Click",
  });
  expect(oneClick.status()).toBe(400);
});

test("protected routes redirect to login", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard$/);
});

test("pages send the security headers", async ({ request }) => {
  const res = await request.get("/login");
  expect(res.headers()["x-frame-options"]).toBe("DENY");
  expect(res.headers()["content-security-policy"]).toBe("frame-ancestors 'none'");
  expect(res.headers()["x-content-type-options"]).toBe("nosniff");
});
