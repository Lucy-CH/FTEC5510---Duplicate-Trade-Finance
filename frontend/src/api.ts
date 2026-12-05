import type {
  AppDetail,
  ApplicationSummary,
  EvaluationResult,
  Invoice,
  RuntimeConfig,
  StatusKey,
  TradeRecord,
} from "./types";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg?: string }) => d.msg).join("; ");
    } catch {
      /* keep the status text */
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export const api = {
  config: () => request<RuntimeConfig>("/config"),
  applications: () => request<{ applications: ApplicationSummary[] }>("/applications"),
  application: (id: string) => request<AppDetail>(`/applications/${id}`),
  createApplication: (invoice: Invoice) =>
    request<ApplicationSummary>("/applications", { method: "POST", body: JSON.stringify(invoice) }),
  screen: (id: string) =>
    request<{ application: ApplicationSummary; report: unknown }>(`/applications/${id}/screen`, {
      method: "POST",
    }),
  decide: (id: string, action: "release" | "stop", reason: string) =>
    request<{ application: ApplicationSummary }>(`/applications/${id}/decision`, {
      method: "POST",
      body: JSON.stringify({ action, reason }),
    }),
  reopen: (id: string) =>
    request<ApplicationSummary>(`/applications/${id}/reopen`, { method: "POST" }),
  exportUrl: (id: string) => `${BASE}/applications/${id}/export`,
  exportReport: (id: string) => request<Record<string, unknown>>(`/applications/${id}/export`),
  records: () => request<{ records: TradeRecord[]; count: number }>("/records"),
  evaluate: (rerunLlm: boolean) =>
    request<EvaluationResult>("/evaluate", {
      method: "POST",
      body: JSON.stringify({ rerun_llm: rerunLlm }),
    }),
  reset: () => request<{ status: string }>("/reset", { method: "POST" }),
};

export const PROCESSED_STATUSES: StatusKey[] = ["DECLINED", "REGISTERED", "ALREADY_FINANCED"];
export const NEEDS_ATTENTION: StatusKey[] = ["NEEDS_REVIEW", "REGISTRY_REVIEW"];

export function isProcessed(status: StatusKey): boolean {
  return PROCESSED_STATUSES.includes(status);
}

export function money(amount: string, currency: string): string {
  const [whole, cents] = String(amount).split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${currency} ${grouped}${cents !== undefined ? `.${cents}` : ""}`;
}
