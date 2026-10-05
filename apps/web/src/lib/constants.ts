// Verbatim text from docs/CONTRACTS.md and docs/front-end-spec.md §11. Consent strings are stored exactly
// as shown on screen; changing one means changing the contract/spec and bumping its version constant.
export const DISCLAIMER_SHORT = "Educational information only — not investment, tax, or legal advice.";
export const DISCLAIMER_LONG =
  "Investing Brief provides general educational information and news summaries. It is not a registered investment adviser or broker-dealer, and nothing it sends is a recommendation to buy, sell, or hold any security. Information may be incomplete or delayed. Consider consulting a licensed financial professional before making investment decisions.";
export const DISCLAIMER_VERSION = "2026-09-16";

/** Version of the Terms of Service / Privacy Policy drafts and signup consent labels. */
export const TERMS_VERSION = "2026-09-16";

/** Signup checkbox 1 (spec §11.2), stored verbatim in the `terms` consent row. */
export const TERMS_CONSENT_TEXT = "I agree to the Investing Brief Terms of Service and Privacy Policy.";

/** Signup checkbox 2 (spec §11.2). The `disclaimer` consent row stores DISCLAIMER_LONG, shown next to it. */
export const DISCLAIMER_CHECKBOX_TEXT =
  "I understand that Investing Brief provides educational information only, is not investment, tax, or legal advice, and does not tell me what to buy, sell, or hold. I have read the Disclaimer.";

/** Shown under the signup button and stored in the `email` consent row (with channel_address). */
export const EMAIL_SIGNUP_CONSENT_TEXT =
  "By creating an account, you agree to receive the daily Investing Brief and account emails at this address. You can unsubscribe at any time.";

/** TCPA consent shown next to the SMS checkbox and stored verbatim in the `sms` consent row. */
export const SMS_CONSENT_TEXT =
  "I agree to receive recurring automated text messages from Investing Brief at this number. Msg frequency varies, msg & data rates may apply. Reply STOP to cancel, HELP for help. Consent is not a condition of purchase.";
export const SMS_CONSENT_VERSION = "2026-09-16";

/**
 * Shown above the SMS consent checkbox when `sms_number_opted_out` reports the saved number as opted out
 * (a STOP from this number, from any account or none). CONTRACTS C14 "A prior opt-out follows the number".
 */
export const SMS_NUMBER_OPTED_OUT_TEXT =
  "This number previously opted out of texts from Investing Brief. Check the box to agree to texts again.";

/** Settings "Turn emails back on" checkbox label, stored in the `email_resubscribe` consent row. */
export const EMAIL_CONSENT_TEXT =
  "I agree to receive the daily Investing Brief and related account emails at my account email address. I can unsubscribe at any time.";

/** Settings "Stop daily brief emails" confirmation (spec §11.6), stored in the `email_unsubscribe` row. */
export const EMAIL_STOP_CONFIRM_TEXT =
  "Stop daily brief emails? You'll still be able to read briefs in your archive.";

/** Unsubscribe confirmation page (email footer link), stored in the `email_unsubscribe` row. */
export const EMAIL_UNSUBSCRIBE_TEXT = "Stop the daily brief email?";

export const SMS_OPT_OUT_TEXT = "Opted out of Investing Brief text messages from account settings.";

/**
 * The brand (founder decision F28, 2026-10-05): "investingbrief.ai", always lowercase as written. Used for the header
 * wordmark, page titles and product copy. Consent sentences above and the legal pages' body text still say
 * "Investing Brief": they are versioned records and change only with counsel's approval (PRD F28).
 */
export const APP_NAME = "investingbrief.ai";

/** Wordmark next to the logo in the site header (visual design v2). */
export const BRAND_WORDMARK = APP_NAME;
