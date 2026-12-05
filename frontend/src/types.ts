export interface Invoice {
  invoice_number: string;
  seller: string;
  buyer: string;
  amount: string;
  currency: string;
  issue_date: string;
}

export type StatusKey =
  | "UNSCREENED"
  | "NEEDS_REVIEW"
  | "READY_TO_REGISTER"
  | "DECLINED"
  | "REGISTERED"
  | "REGISTRY_REVIEW"
  | "ALREADY_FINANCED";

export interface ApplicationSummary {
  app_id: string;
  invoice: Invoice;
  status: StatusKey;
  status_label: string;
  is_custom: boolean;
  created_at: string | null;
  updated_at: string | null;
  screened: boolean;
  baseline_status: string | null;
  llm_status: string | null;
  candidate_count: number;
  decision: "release" | "stop" | null;
  decision_reason: string | null;
  flag_id: number | null;
  flag_created_at: string | null;
}

export interface BaselineHit {
  record_id: string;
  match: "EXCT" | "PART";
  financing_status: string;
  source_bank: string;
}

export interface BaselineCheck {
  record_id: string;
  match: string | null;
  fingerprint_equal: boolean;
  amount_equal: boolean;
  currency_equal: boolean;
  date_equal: boolean;
  invoice_equal: boolean;
  seller_equal: boolean;
  buyer_equal: boolean;
}

export interface SwiftReceipt {
  method: string;
  path: string;
  http: number;
  body: unknown;
}

export interface BaselineResult {
  status: "DFIN" | "REDU" | "PDNG" | "REGU";
  status_label: string;
  fingerprint: string;
  hits: BaselineHit[];
  hit_ids: string[];
  exact_ids: string[];
  partial_ids: string[];
  checks: BaselineCheck[];
  swift: { post: SwiftReceipt; status: SwiftReceipt; document_matches: SwiftReceipt[] };
  rule: string;
}

export interface Evidence {
  field: string;
  current: string;
  registered: string;
}

export interface Candidate {
  id: string;
  reason: string;
  evidence: Evidence[];
}

export interface LLMResult {
  status: "ok" | "unavailable" | "error" | "verification_failed";
  model: string | null;
  candidates: Candidate[];
  contrast: { id: string; reason: string } | null;
  rounds: number | null;
  errors: string[];
  usage?: Record<string, number>;
  raw_output?: string | null;
}

export interface ToolCall {
  step: number;
  tool: string;
  arguments: Record<string, unknown>;
  sql: string | null;
  params: Record<string, unknown>;
  row_count: number;
  rows: Record<string, unknown>[];
  duration_ms: number;
  error: string | null;
}

export interface Verification {
  ok: boolean;
  errors?: string[];
  retried?: boolean;
  first_errors?: string[];
}

export interface Flag {
  id: number;
  baseline: BaselineResult;
  llm: LLMResult;
  tool_calls: ToolCall[];
  verification: Verification;
  verdict_status: StatusKey;
  created_at: string | null;
  human_decision: "release" | "stop" | null;
  human_reason: string | null;
  decided_at: string | null;
}

export interface AppDetail {
  application: ApplicationSummary;
  latest_flag: Flag | null;
  screening_runs: number;
}

export interface TradeRecord {
  record_id: string;
  source_bank: string;
  financing_status: string;
  invoice: Invoice;
  normalized: Record<string, string>;
  sha256_fingerprint: string;
  registered_by_application: string | null;
  created_at: string | null;
}

export interface EvaluationCase {
  app_id: string;
  invoice: Invoice;
  status: StatusKey;
  truth: string[];
  baseline: { hit: string[]; miss: string[]; extra: string[] };
  baseline_status: string;
  llm: { hit: string[]; miss: string[]; extra: string[] } | null;
  llm_status: string;
  llm_predicted: string[] | null;
}

export interface EvaluationMetrics {
  label: string;
  evaluated_cases: number;
  precision: number;
  recall: number;
  f1: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  missed_cases: number;
  false_alarm_cases: number;
}

export interface EvaluationResult {
  baseline: EvaluationMetrics;
  llm: EvaluationMetrics;
  cases: EvaluationCase[];
  generated_at: string;
}

export interface RuntimeConfig {
  llm_configured: boolean;
  llm_model: string;
  llm_base_url: string;
  max_tool_rounds: number;
  readonly_role: boolean;
}
