import { describe, expect, it } from "vitest";
import {
  buildQuestionnaire,
  computeRiskScore,
  draftFromStored,
  emptyDraft,
  GOAL_FIELDS,
  preserveStoredGoalFields,
  questionnaireSchema,
  questionnaireSchemaFor,
  stripGoalFields,
  type Questionnaire,
  type QuestionnaireDraft,
} from "@/lib/questionnaire";

const goalAware: Questionnaire = {
  version: 1,
  goals: ["growth", "specific_target"],
  specific_target: { description: "Down payment", year: new Date().getFullYear() + 4 },
  time_horizon: "3_10y",
  risk_answers: [4, 3, 5, 2, 4],
  risk_score: 4,
  drawdown_reaction: "hold",
  experience: "intermediate",
  account_types: ["taxable", "roth_ira"],
  interests: ["tech", "dividends"],
  exclusions: "crypto",
  brief_length: "short",
  tone: "plain",
  chat_style: "balanced",
  chat_glossary: true,
  chat_focus: "fundamentals",
};

const formatOnly: Questionnaire = stripGoalFields(goalAware);

describe("computeRiskScore", () => {
  it("returns the rounded mean", () => {
    expect(computeRiskScore([1, 1, 1, 1, 1])).toBe(1);
    expect(computeRiskScore([5, 5, 5, 5, 5])).toBe(5);
    expect(computeRiskScore([4, 3, 5, 2, 4])).toBe(4); // 3.6
    expect(computeRiskScore([3, 3, 3, 2, 2])).toBe(3); // 2.6
    expect(computeRiskScore([2, 2, 2, 3, 3])).toBe(2); // 2.4
  });
});

describe("questionnaireSchema (lenient, for stored data)", () => {
  it("accepts both a goal-aware and a format-only questionnaire", () => {
    expect(questionnaireSchema.safeParse(goalAware).success).toBe(true);
    expect(questionnaireSchema.safeParse(formatOnly).success).toBe(true);
  });

  it("rejects unknown keys", () => {
    expect(questionnaireSchema.safeParse({ ...goalAware, extra: 1 }).success).toBe(false);
  });

  it("still enforces consistency when goal fields are present", () => {
    expect(questionnaireSchema.safeParse({ ...goalAware, goals: [] }).success).toBe(false);
    expect(questionnaireSchema.safeParse({ ...goalAware, specific_target: null }).success).toBe(false);
    expect(questionnaireSchema.safeParse({ ...goalAware, goals: ["growth"] }).success).toBe(false);
    expect(questionnaireSchema.safeParse({ ...goalAware, risk_score: 2 }).success).toBe(false);
    expect(questionnaireSchema.safeParse({ ...formatOnly, risk_answers: [3, 3, 3, 3, 3] }).success).toBe(false);
  });

  it("rejects enum values and duplicates outside the contract", () => {
    expect(questionnaireSchema.safeParse({ ...goalAware, interests: ["crypto"] }).success).toBe(false);
    expect(questionnaireSchema.safeParse({ ...goalAware, account_types: ["529"] }).success).toBe(false);
    expect(questionnaireSchema.safeParse({ ...goalAware, goals: ["growth", "growth"] }).success).toBe(false);
  });

  it("requires exactly five Likert answers in range", () => {
    expect(questionnaireSchema.safeParse({ ...goalAware, risk_answers: [4, 3, 5, 2] }).success).toBe(false);
    expect(
      questionnaireSchema.safeParse({ ...goalAware, risk_answers: [4, 3, 5, 2, 6], risk_score: 4 }).success,
    ).toBe(false);
  });
});

describe("questionnaireSchemaFor", () => {
  it("goal_aware requires every goal/risk field", () => {
    const schema = questionnaireSchemaFor("goal_aware");
    expect(schema.safeParse(goalAware).success).toBe(true);
    expect(schema.safeParse(formatOnly).success).toBe(false);
    for (const key of GOAL_FIELDS) {
      const missing: Record<string, unknown> = { ...goalAware };
      delete missing[key];
      expect(schema.safeParse(missing).success, `missing ${key}`).toBe(false);
    }
  });

  it("format_only rejects goal/risk fields", () => {
    const schema = questionnaireSchemaFor("format_only");
    expect(schema.safeParse(formatOnly).success).toBe(true);
    expect(schema.safeParse(goalAware).success).toBe(false);
    expect(schema.safeParse({ ...formatOnly, time_horizon: "gt_10y" }).success).toBe(false);
  });
});

describe("buildQuestionnaire", () => {
  const filled = (): QuestionnaireDraft => ({
    ...emptyDraft(),
    goals: ["income"],
    target_description: "ignored",
    target_year: "2040",
    time_horizon: "gt_10y",
    risk_answers: [2, 2, 3, 3, 2],
    drawdown_reaction: "sell_some",
    experience: "beginner",
    account_types: ["401k"],
    interests: [],
    exclusions: "  ",
  });

  it("goal_aware: produces the full contract shape and computes risk_score", () => {
    const result = buildQuestionnaire(filled(), "goal_aware");
    expect(result.success).toBe(true);
    if (!result.success) return;
    expect(result.data).toEqual({
      version: 1,
      goals: ["income"],
      specific_target: null,
      time_horizon: "gt_10y",
      risk_answers: [2, 2, 3, 3, 2],
      risk_score: 2,
      drawdown_reaction: "sell_some",
      experience: "beginner",
      account_types: ["401k"],
      interests: [],
      exclusions: "",
      brief_length: "short",
      tone: "plain",
      chat_style: "balanced",
      chat_glossary: true,
      chat_focus: "general",
    });
  });

  it("format_only: omits every goal/risk key even if the draft has answers", () => {
    const result = buildQuestionnaire(filled(), "format_only");
    expect(result.success).toBe(true);
    if (!result.success) return;
    for (const key of GOAL_FIELDS) expect(result.data).not.toHaveProperty(key);
    expect(Object.keys(result.data).sort()).toEqual(
      [
        "version",
        "experience",
        "account_types",
        "interests",
        "exclusions",
        "brief_length",
        "tone",
        "chat_style",
        "chat_glossary",
        "chat_focus",
      ].sort(),
    );
  });

  it("format_only: succeeds without any goal/risk answers", () => {
    expect(buildQuestionnaire({ ...emptyDraft(), experience: "advanced" }, "format_only").success).toBe(true);
  });

  it("fails while required questions are unanswered", () => {
    expect(buildQuestionnaire(emptyDraft(), "format_only").success).toBe(false); // experience
    expect(buildQuestionnaire(emptyDraft(), "goal_aware").success).toBe(false);
    expect(buildQuestionnaire({ ...filled(), risk_answers: [2, null, 3, 3, 2] }, "goal_aware").success).toBe(false);
    expect(buildQuestionnaire({ ...filled(), time_horizon: null }, "goal_aware").success).toBe(false);
  });

  it("goal_aware: includes the specific target when selected", () => {
    const year = new Date().getFullYear() + 10;
    const result = buildQuestionnaire(
      { ...filled(), goals: ["specific_target"], target_description: " Retirement ", target_year: String(year) },
      "goal_aware",
    );
    expect(result.success && result.data.specific_target).toEqual({ description: "Retirement", year });
  });
});

describe("draftFromStored", () => {
  it("round-trips in both modes", () => {
    const aware = buildQuestionnaire(draftFromStored(goalAware), "goal_aware");
    expect(aware.success && aware.data).toEqual(goalAware);
    const plain = buildQuestionnaire(draftFromStored(formatOnly), "format_only");
    expect(plain.success && plain.data).toEqual(formatOnly);
  });

  it("rehydrates a stored target year that has passed", () => {
    const stored = { ...goalAware, specific_target: { description: "Down payment", year: 2020 } };
    expect(draftFromStored(stored).target_year).toBe("2020");
  });

  it("leaves goal fields empty for a format-only questionnaire", () => {
    const draft = draftFromStored(formatOnly);
    expect(draft.goals).toEqual([]);
    expect(draft.time_horizon).toBeNull();
    expect(draft.risk_answers).toEqual([null, null, null, null, null]);
    expect(draft.experience).toBe("intermediate");
  });

  it("returns an empty draft for an empty stored questionnaire", () => {
    expect(draftFromStored({})).toEqual(emptyDraft());
  });
});

describe("preserveStoredGoalFields (format_only saves)", () => {
  it("keeps goal fields that were already stored", () => {
    const next = { ...formatOnly, tone: "detailed" as const };
    expect(preserveStoredGoalFields(next, goalAware)).toEqual({ ...goalAware, tone: "detailed" });
  });

  it("adds nothing when nothing was stored", () => {
    expect(preserveStoredGoalFields(formatOnly, {})).toEqual(formatOnly);
    expect(preserveStoredGoalFields(formatOnly, formatOnly)).toEqual(formatOnly);
  });
});
