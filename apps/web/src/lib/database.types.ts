// Hand-written from supabase/migrations (init, beta_ops, delay_notice, qa_fixes; no Supabase CLI available). Keep in sync with the migrations. Row/Insert/Update must be `type`
// aliases (not interfaces) so they satisfy supabase-js's GenericTable constraint.

export type Json = string | number | boolean | null | { [key: string]: Json | undefined } | Json[];

export type DeliveryChannel = "email" | "sms" | "both";
export type SecurityType = "stock" | "etf" | "mutual_fund" | "adr" | "reit" | "other";
export type AccountType = "taxable" | "ira" | "roth_ira" | "401k" | "hsa" | "other";
export type ReviewStatus = "pending" | "passed" | "rewritten" | "flagged";
export type BriefStatus = "draft" | "ready" | "delivered" | "failed" | "skipped";
export type ReleaseAction = "release" | "discard";
export type DeliveryStatus = "sent" | "failed" | "bounced" | "delivered" | "complained";
export type ConversationChannel = "web" | "sms" | "email";
export type MessageRole = "user" | "assistant";
export type ConsentType =
  | "terms"
  | "disclaimer"
  | "email"
  | "sms"
  | "sms_opt_out"
  | "email_unsubscribe"
  | "sms_opt_in"
  | "email_resubscribe";
export type EmailSuppressedReason = "bounce" | "complaint";
export type PipelineStage = "collect" | "analyze" | "macro" | "compose" | "review" | "deliver" | "summary";
export type PipelineStatus = "running" | "succeeded" | "partial" | "failed" | "skipped";
export type IssueKind = "factual_error" | "advice_concern" | "broken_link" | "formatting" | "other" | "weekly_survey";

type Table<Row, Insert, Update = Partial<Insert>> = {
  Row: Row;
  Insert: Insert;
  Update: Update;
  Relationships: [];
};

type View<Row> = {
  Row: Row;
  Relationships: [];
};

export type ProfileRow = {
  user_id: string;
  display_name: string | null;
  email: string | null;
  email_verified: boolean;
  phone_e164: string | null;
  phone_verified: boolean;
  timezone: string;
  delivery_channel: DeliveryChannel;
  /** Postgres `time`, returned as "HH:MM:SS". */
  delivery_time: string;
  weekend_recap: boolean;
  questionnaire: Json;
  onboarding_done: boolean;
  sms_opted_out: boolean;
  email_unsubscribed: boolean;
  email_suppressed_at: string | null;
  email_suppressed_reason: EmailSuppressedReason | null;
  created_at: string;
  updated_at: string;
};

export type SecurityRow = {
  symbol: string;
  name: string;
  type: SecurityType;
  exchange: string | null;
  cik: string | null;
  active: boolean;
  updated_at: string;
};

export type HoldingRow = {
  id: string;
  user_id: string;
  symbol: string;
  shares: number | null;
  weight_pct: number | null;
  account_type: AccountType;
  created_at: string;
};

export type WatchlistRow = {
  user_id: string;
  symbol: string;
  created_at: string;
};

export type RawTickerDataRow = {
  symbol: string;
  date: string;
  data: Json;
  created_at: string;
};

export type TickerDigestRow = {
  symbol: string;
  date: string;
  digest: Json;
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  created_at: string;
};

// Story 8.2 (20261009000000_filing_changes.sql). Signed-in users read "ready" rows for their own holdings/watchlist.
export type FilingChangeRow = {
  id: string;
  symbol: string;
  form: string;
  accession: string;
  prior_accession: string | null;
  filed_at: string;
  brief_date: string | null;
  status: "ready" | "no_changes" | "no_prior" | "unparsed" | "failed";
  summary: Json;
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  error: string | null;
  created_at: string;
};

export type MarketDigestRow = {
  date: string;
  digest: Json;
  model: string | null;
  created_at: string;
};

export type BriefRow = {
  id: string;
  user_id: string;
  date: string;
  title: string | null;
  markdown: string | null;
  html: string | null;
  sms_text: string | null;
  items: Json;
  review_status: ReviewStatus;
  review_notes: Json | null;
  status: BriefStatus;
  created_at: string;
  ready_at: string | null;
  released_at: string | null;
  released_by: string | null;
  release_action: ReleaseAction | null;
  release_note: string | null;
  delay_notice_sent_at: string | null;
};

/** One row of `brief_day_states(p_from, p_to)`: day metadata for the caller, never content. */
export type BriefDayStateRow = Pick<
  BriefRow,
  "id" | "date" | "status" | "review_status" | "release_action" | "delay_notice_sent_at"
>;

export type DelayNoticeRow = {
  id: string;
  created_at: string;
  user_id: string;
  notice_date: string;
  brief_id: string | null;
  reason: "flagged";
  channel: "email" | "sms";
  variant: "before_noon" | "after_noon";
  status: "queued" | "sent" | "failed" | "delivered" | "bounced" | "complained";
  provider_id: string | null;
  error: string | null;
  sent_at: string | null;
};

export type DeliveryRow = {
  id: string;
  brief_id: string | null;
  user_id: string;
  channel: "email" | "sms";
  provider_id: string | null;
  status: DeliveryStatus;
  error: string | null;
  created_at: string;
};

export type ConversationRow = {
  id: string;
  user_id: string;
  channel: ConversationChannel;
  started_on: string;
  created_at: string;
};

export type MessageRow = {
  id: string;
  conversation_id: string;
  user_id: string;
  role: MessageRole;
  content: string;
  content_blocks: Json | null;
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  created_at: string;
};

export type ConsentRow = {
  id: string;
  /** Null after account deletion (`user_hash` remains) or for a no-account SMS keyword (SMS-001). */
  user_id: string | null;
  /** sha256(user_id) hex, set by trigger; null only for no-account sms_opt_out / sms_opt_in rows. */
  user_hash: string | null;
  type: ConsentType;
  consent_text: string;
  version: string;
  /** E.164 phone for sms consents, lower-cased email for email consents, null for terms/disclaimer. */
  channel_address: string | null;
  ip: string | null;
  user_agent: string | null;
  created_at: string;
};

export type KbChunkRow = {
  id: string;
  corpus_version: string;
  source: string;
  title: string;
  url: string | null;
  topic: string | null;
  content: string;
  embedding: string | null;
  fts: unknown;
  created_at: string;
};

export type InviteRow = {
  id: string;
  token_hash: string;
  email: string | null;
  created_by: string;
  note: string | null;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
  accepted_user_id: string | null;
  revoked_at: string | null;
};

export type PipelineRunRow = {
  id: string;
  run_date: string;
  stage: PipelineStage;
  status: PipelineStatus;
  trigger: "scheduler" | "manual" | "ci";
  execution_id: string | null;
  started_at: string;
  finished_at: string | null;
  deadline_at: string | null;
  deadline_missed: boolean;
  counts: Json;
  error: string | null;
};

export type LlmUsageRow = {
  id: number;
  created_at: string;
  usage_date: string;
  run_id: string | null;
  stage: "analyze" | "macro" | "compose" | "review" | "rewrite" | "chat" | "eval" | "other";
  model: string;
  symbol: string | null;
  user_id: string | null;
  batch: boolean;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  web_search_requests: number;
  cost_usd: number;
  outcome: "ok" | "refused" | "truncated" | "error";
};

export type OpsAlertRow = {
  id: number;
  created_at: string;
  alert_date: string;
  kind:
    | "job_failed"
    | "deadline_missed"
    | "brief_flagged"
    | "budget_80"
    | "budget_100"
    | "bounce_spike"
    | "undelivered"
    | "issue_report"
    | "other";
  dedupe_key: string;
  detail: Json;
  sent_at: string | null;
};

export type LinkClickRow = {
  id: number;
  created_at: string;
  user_id: string;
  brief_id: string | null;
  kind: "source" | "brief" | "report_issue" | "survey" | "chat" | "archive_view";
  url: string | null;
};

export type IssueReportRow = {
  id: string;
  created_at: string;
  user_id: string;
  brief_id: string | null;
  brief_date: string | null;
  kind: IssueKind;
  rating: number | null;
  message: string | null;
  status: "new" | "acknowledged" | "resolved" | "wont_fix";
  admin_note: string | null;
  resolved_at: string | null;
};

export type LlmSpendDailyRow = {
  usage_date: string;
  stage: LlmUsageRow["stage"];
  model: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  web_search_requests: number;
  cost_usd: number;
};

export type Database = {
  public: {
    Tables: {
      profiles: Table<
        ProfileRow,
        { user_id: string } & Partial<Omit<ProfileRow, "user_id">>,
        Partial<ProfileRow>
      >;
      securities: Table<
        SecurityRow,
        Pick<SecurityRow, "symbol" | "name" | "type"> & Partial<SecurityRow>
      >;
      holdings: Table<
        HoldingRow,
        Pick<HoldingRow, "user_id" | "symbol"> & Partial<HoldingRow>
      >;
      watchlist: Table<WatchlistRow, Pick<WatchlistRow, "user_id" | "symbol"> & Partial<WatchlistRow>>;
      raw_ticker_data: Table<
        RawTickerDataRow,
        Pick<RawTickerDataRow, "symbol" | "date" | "data"> & Partial<RawTickerDataRow>
      >;
      ticker_digests: Table<
        TickerDigestRow,
        Pick<TickerDigestRow, "symbol" | "date" | "digest"> & Partial<TickerDigestRow>
      >;
      market_digests: Table<
        MarketDigestRow,
        Pick<MarketDigestRow, "date" | "digest"> & Partial<MarketDigestRow>
      >;
      filing_changes: Table<
        FilingChangeRow,
        Pick<FilingChangeRow, "symbol" | "form" | "accession" | "filed_at" | "status"> & Partial<FilingChangeRow>
      >;
      briefs: Table<BriefRow, Pick<BriefRow, "user_id" | "date"> & Partial<BriefRow>>;
      deliveries: Table<
        DeliveryRow,
        Pick<DeliveryRow, "user_id" | "channel" | "status"> & Partial<DeliveryRow>
      >;
      conversations: Table<
        ConversationRow,
        Pick<ConversationRow, "user_id" | "channel"> & Partial<ConversationRow>
      >;
      messages: Table<
        MessageRow,
        Pick<MessageRow, "conversation_id" | "user_id" | "role" | "content"> & Partial<MessageRow>
      >;
      consents: Table<
        ConsentRow,
        Pick<ConsentRow, "type" | "consent_text" | "version"> & Partial<ConsentRow>,
        never
      >;
      kb_chunks: Table<
        KbChunkRow,
        Pick<KbChunkRow, "corpus_version" | "source" | "title" | "content"> &
          Partial<Omit<KbChunkRow, "fts">>
      >;
      invites: Table<InviteRow, Pick<InviteRow, "token_hash" | "created_by"> & Partial<InviteRow>>;
      pipeline_runs: Table<
        PipelineRunRow,
        Pick<PipelineRunRow, "run_date" | "stage"> & Partial<PipelineRunRow>
      >;
      llm_usage: Table<
        LlmUsageRow,
        Pick<LlmUsageRow, "usage_date" | "stage" | "model"> & Partial<Omit<LlmUsageRow, "id">>
      >;
      ops_alerts: Table<
        OpsAlertRow,
        Pick<OpsAlertRow, "alert_date" | "kind" | "dedupe_key"> & Partial<Omit<OpsAlertRow, "id">>
      >;
      link_clicks: Table<
        LinkClickRow,
        Pick<LinkClickRow, "user_id" | "kind"> & Partial<Omit<LinkClickRow, "id">>
      >;
      issue_reports: Table<
        IssueReportRow,
        Pick<IssueReportRow, "user_id" | "kind"> & Partial<IssueReportRow>
      >;
      delay_notices: Table<
        DelayNoticeRow,
        Pick<DelayNoticeRow, "user_id" | "notice_date" | "channel" | "variant"> & Partial<DelayNoticeRow>
      >;
    };
    Views: {
      pipeline_stage_latest: View<PipelineRunRow>;
      llm_spend_daily: View<LlmSpendDailyRow>;
    };
    Functions: {
      /** Service role only. Returns the raw invite token (shown once). */
      create_invite: {
        Args: { p_email?: string | null; p_days?: number; p_created_by?: string };
        Returns: string;
      };
      /** Signed-in users: metadata for every brief day of the caller in [p_from, p_to] (≤ 400 days). */
      brief_day_states: {
        Args: { p_from: string; p_to: string };
        Returns: BriefDayStateRow[];
      };
      /** Service role only: true when the number's latest SMS consent event is an opt-out (SMS-001). */
      sms_number_opted_out: {
        Args: { p_phone: string };
        Returns: boolean;
      };
    };
    Enums: { [_ in never]: never };
    CompositeTypes: { [_ in never]: never };
  };
};
