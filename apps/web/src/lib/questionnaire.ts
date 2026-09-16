import { z } from "zod";
import type { PersonalizationMode } from "@/lib/flags";

// Shape defined in docs/CONTRACTS.md#questionnaire. Change the contract first.
// Which fields are collected depends on the personalization mode (CONTRACTS.md#personalization-mode).

export const GOALS = ["growth", "income", "preservation", "specific_target"] as const;
export const TIME_HORIZONS = ["lt_3y", "3_10y", "gt_10y"] as const;
export const DRAWDOWN_REACTIONS = ["sell_all", "sell_some", "hold", "buy_more"] as const;
export const EXPERIENCE_LEVELS = ["beginner", "intermediate", "advanced"] as const;
export const ACCOUNT_TYPES = ["taxable", "ira", "roth_ira", "401k", "hsa", "other"] as const;
export const INTERESTS = [
  "esg",
  "dividends",
  "tech",
  "healthcare",
  "energy",
  "financials",
  "real_estate",
  "international",
  "small_caps",
] as const;
export const BRIEF_LENGTHS = ["short", "standard"] as const;
export const TONES = ["plain", "detailed"] as const;
export const CHAT_STYLES = ["simple", "balanced", "technical"] as const;
export const CHAT_FOCUSES = ["fundamentals", "macro", "dividends", "general"] as const;

export const LABELS = {
  goals: {
    growth: "Grow my money over time",
    income: "Generate income (dividends, interest)",
    preservation: "Protect what I have",
    specific_target: "Save for a specific target",
  },
  time_horizon: {
    lt_3y: "Less than 3 years",
    "3_10y": "3 to 10 years",
    gt_10y: "More than 10 years",
  },
  drawdown_reaction: {
    sell_all: "Sell everything to avoid further losses",
    sell_some: "Sell some to reduce risk",
    hold: "Hold and wait it out",
    buy_more: "Consider adding more",
  },
  experience: {
    beginner: "Beginner — explain the basics",
    intermediate: "Intermediate — I know the common terms",
    advanced: "Advanced — skip the fundamentals",
  },
  account_types: {
    taxable: "Taxable brokerage",
    ira: "Traditional IRA",
    roth_ira: "Roth IRA",
    "401k": "401(k) / 403(b)",
    hsa: "HSA",
    other: "Other",
  },
  interests: {
    esg: "ESG / sustainability",
    dividends: "Dividends",
    tech: "Technology",
    healthcare: "Healthcare",
    energy: "Energy",
    financials: "Financials",
    real_estate: "Real estate",
    international: "International",
    small_caps: "Small caps",
  },
  brief_length: { short: "Short (~2 min read)", standard: "Standard (~5 min read)" },
  tone: { plain: "Plain and to the point", detailed: "Detailed with context" },
  chat_style: { simple: "Simple", balanced: "Balanced", technical: "Technical" },
  chat_focus: {
    fundamentals: "Company fundamentals",
    macro: "Macro and the economy",
    dividends: "Dividends and income",
    general: "General",
  },
} as const;

/** Likert statements; 1 = strongly disagree … 5 = strongly agree. Higher = more risk tolerance. */
export const RISK_QUESTIONS = [
  "I'm comfortable with investments whose value can swing sharply from year to year.",
  "I'd accept a higher chance of losing money in exchange for the possibility of higher long-term returns.",
  "I don't expect to need this money for many years.",
  "Seeing my portfolio fall for several months in a row wouldn't cause me much stress.",
  "I have an emergency fund and steady income, so short-term losses wouldn't force me to sell.",
] as const;

export const LIKERT_LABELS = ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"] as const;

const likert = z.number().int().min(1).max(5);

/** Rounded mean of the five Likert answers. With five integer answers the mean never ends in .5. */
export function computeRiskScore(answers: readonly number[]): number {
  if (answers.length === 0) return 3;
  const mean = answers.reduce((sum, a) => sum + a, 0) / answers.length;
  return Math.min(5, Math.max(1, Math.round(mean)));
}

// Only a sanity range here: a stored target year that has since passed must still parse.
// The form requires a future year when the user edits it.
export const specificTargetSchema = z.strictObject({
  description: z.string().trim().min(1, "Describe your target").max(200),
  year: z.number().int().min(1900, "Enter a valid year").max(2200, "Enter a valid year"),
});

const uniqueArray = <T extends z.ZodType>(item: T) =>
  z.array(item).refine((arr) => new Set(arr).size === arr.length, "Duplicate values");

/** Keys collected only in `goal_aware` mode. */
export const GOAL_FIELDS = [
  "goals",
  "specific_target",
  "time_horizon",
  "risk_answers",
  "risk_score",
  "drawdown_reaction",
] as const;

const baseObject = z.strictObject({
  version: z.literal(1),
  // Goal/risk fields are optional so every consumer tolerates their absence (format_only mode).
  goals: uniqueArray(z.enum(GOALS)).min(1, "Pick at least one goal").optional(),
  specific_target: specificTargetSchema.nullable().optional(),
  time_horizon: z.enum(TIME_HORIZONS).optional(),
  risk_answers: z.array(likert).length(5).optional(),
  risk_score: likert.optional(),
  drawdown_reaction: z.enum(DRAWDOWN_REACTIONS).optional(),
  // Collected in every mode.
  experience: z.enum(EXPERIENCE_LEVELS),
  account_types: uniqueArray(z.enum(ACCOUNT_TYPES)),
  interests: uniqueArray(z.enum(INTERESTS)),
  exclusions: z.string().max(500),
  brief_length: z.enum(BRIEF_LENGTHS),
  tone: z.enum(TONES),
  chat_style: z.enum(CHAT_STYLES),
  chat_glossary: z.boolean(),
  chat_focus: z.enum(CHAT_FOCUSES),
});

export type Questionnaire = z.infer<typeof baseObject>;

/** Consistency rules that apply whenever goal/risk fields are present. */
function checkGoalFields(q: Questionnaire, ctx: z.RefinementCtx) {
  if (q.goals) {
    const wantsTarget = q.goals.includes("specific_target");
    if (wantsTarget && !q.specific_target) {
      ctx.addIssue({ code: "custom", path: ["specific_target"], message: "Describe your target" });
    }
    if (!wantsTarget && q.specific_target) {
      ctx.addIssue({
        code: "custom",
        path: ["specific_target"],
        message: "specific_target must be null unless the goal is selected",
      });
    }
  } else if (q.specific_target) {
    ctx.addIssue({ code: "custom", path: ["specific_target"], message: "specific_target requires goals" });
  }
  if ((q.risk_answers === undefined) !== (q.risk_score === undefined)) {
    ctx.addIssue({ code: "custom", path: ["risk_score"], message: "risk_answers and risk_score go together" });
  } else if (q.risk_answers && q.risk_score !== computeRiskScore(q.risk_answers)) {
    ctx.addIssue({ code: "custom", path: ["risk_score"], message: "risk_score does not match answers" });
  }
}

/** Lenient schema for reading stored questionnaires: goal/risk fields may be present or absent. */
export const questionnaireSchema = baseObject.superRefine(checkGoalFields);

/** Strict schema for what the form submits in a given mode. */
export function questionnaireSchemaFor(mode: PersonalizationMode) {
  return baseObject.superRefine((q, ctx) => {
    checkGoalFields(q, ctx);
    for (const key of GOAL_FIELDS) {
      const present = q[key] !== undefined;
      if (mode === "goal_aware" && !present) {
        ctx.addIssue({ code: "custom", path: [key], message: `${key} is required` });
      }
      if (mode === "format_only" && present) {
        ctx.addIssue({ code: "custom", path: [key], message: `${key} is not collected in format_only mode` });
      }
    }
  });
}

/** Returns a copy without goal/risk fields. */
export function stripGoalFields(q: Questionnaire): Questionnaire {
  const out = { ...q };
  for (const key of GOAL_FIELDS) delete out[key];
  return out;
}

/**
 * In format_only mode, goal fields that are already stored stay in the database (and are ignored).
 * Copies them from a valid stored questionnaire onto `next`.
 */
export function preserveStoredGoalFields(next: Questionnaire, stored: unknown): Questionnaire {
  const parsed = questionnaireSchema.safeParse(stored);
  if (!parsed.success) return next;
  const merged: Questionnaire = { ...stripGoalFields(next) };
  for (const key of GOAL_FIELDS) {
    if (parsed.data[key] !== undefined) Object.assign(merged, { [key]: parsed.data[key] });
  }
  return questionnaireSchema.safeParse(merged).success ? merged : next;
}

/**
 * Loosely-typed form state. Unanswered fields are null until the user picks something;
 * `buildQuestionnaire` turns it into the exact contract shape.
 */
export type QuestionnaireDraft = {
  goals: NonNullable<Questionnaire["goals"]>;
  target_description: string;
  target_year: string;
  time_horizon: NonNullable<Questionnaire["time_horizon"]> | null;
  risk_answers: (number | null)[];
  drawdown_reaction: NonNullable<Questionnaire["drawdown_reaction"]> | null;
  experience: Questionnaire["experience"] | null;
  account_types: Questionnaire["account_types"];
  interests: Questionnaire["interests"];
  exclusions: string;
  brief_length: Questionnaire["brief_length"];
  tone: Questionnaire["tone"];
  chat_style: Questionnaire["chat_style"];
  chat_glossary: boolean;
  chat_focus: Questionnaire["chat_focus"];
};

export function emptyDraft(): QuestionnaireDraft {
  return {
    goals: [],
    target_description: "",
    target_year: "",
    time_horizon: null,
    risk_answers: [null, null, null, null, null],
    drawdown_reaction: null,
    experience: null,
    account_types: [],
    interests: [],
    exclusions: "",
    brief_length: "short",
    tone: "plain",
    chat_style: "balanced",
    chat_glossary: true,
    chat_focus: "general",
  };
}

/** Rehydrate form state from a stored (possibly empty or partial) questionnaire. */
export function draftFromStored(stored: unknown): QuestionnaireDraft {
  const draft = emptyDraft();
  const parsed = questionnaireSchema.safeParse(stored);
  if (!parsed.success) return draft;
  const q = parsed.data;
  return {
    goals: q.goals ?? draft.goals,
    target_description: q.specific_target?.description ?? "",
    target_year: q.specific_target ? String(q.specific_target.year) : "",
    time_horizon: q.time_horizon ?? null,
    risk_answers: q.risk_answers ? [...q.risk_answers] : draft.risk_answers,
    drawdown_reaction: q.drawdown_reaction ?? null,
    experience: q.experience,
    account_types: q.account_types,
    interests: q.interests,
    exclusions: q.exclusions,
    brief_length: q.brief_length,
    tone: q.tone,
    chat_style: q.chat_style,
    chat_glossary: q.chat_glossary,
    chat_focus: q.chat_focus,
  };
}

/** Builds the questionnaire to submit. In format_only mode the goal/risk keys are omitted entirely. */
export function buildQuestionnaire(draft: QuestionnaireDraft, mode: PersonalizationMode) {
  const common = {
    version: 1 as const,
    experience: draft.experience,
    account_types: draft.account_types,
    interests: draft.interests,
    exclusions: draft.exclusions.trim(),
    brief_length: draft.brief_length,
    tone: draft.tone,
    chat_style: draft.chat_style,
    chat_glossary: draft.chat_glossary,
    chat_focus: draft.chat_focus,
  };
  if (mode === "format_only") return questionnaireSchemaFor(mode).safeParse(common);

  const answers = draft.risk_answers;
  const allAnswered = answers.every((a): a is number => typeof a === "number");
  const wantsTarget = draft.goals.includes("specific_target");
  return questionnaireSchemaFor(mode).safeParse({
    ...common,
    goals: draft.goals,
    specific_target: wantsTarget
      ? { description: draft.target_description.trim(), year: Number.parseInt(draft.target_year, 10) }
      : null,
    time_horizon: draft.time_horizon ?? undefined,
    risk_answers: allAnswered ? answers : undefined,
    risk_score: allAnswered ? computeRiskScore(answers) : undefined,
    drawdown_reaction: draft.drawdown_reaction ?? undefined,
  });
}

export function riskScoreLabel(score: number): string {
  return (
    ["Very conservative", "Conservative", "Moderate", "Growth-oriented", "Aggressive"][score - 1] ??
    "Moderate"
  );
}
