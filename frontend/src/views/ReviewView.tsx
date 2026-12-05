import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, isProcessed, money } from "../api";
import { Drawer } from "../components/Drawer";
import { EvidenceTable } from "../components/EvidenceTable";
import { NewInvoiceModal } from "../components/NewInvoiceModal";
import { Queue } from "../components/Queue";
import { StatusPill } from "../components/StatusPill";
import { ToolTrace } from "../components/ToolTrace";
import type { AppDetail, ApplicationSummary, Candidate, Flag, RuntimeConfig, StatusKey } from "../types";

interface Props {
  config: RuntimeConfig | null;
  refreshToken: number;
  onChanged: () => void;
}

const RELEASE_ALLOWED: StatusKey[] = ["NEEDS_REVIEW", "READY_TO_REGISTER", "REGISTRY_REVIEW"];
const REOPENABLE: StatusKey[] = ["DECLINED", "ALREADY_FINANCED", "REGISTERED"];

function download(filename: string, payload: unknown) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function RegistryCard({ flag, onSwift }: { flag: Flag; onSwift: () => void }) {
  const baseline = flag.baseline;
  const flagged = baseline.status === "DFIN" || baseline.status === "REDU" || baseline.status === "PDNG";
  const edgeColor = baseline.status === "DFIN" ? "#893B49" : baseline.status === "REDU" ? "#A47025" : "#364A5E";
  return (
    <section
      className={`min-w-0 border border-line px-4 py-3 ${flagged ? "bg-amber" : "bg-wash"}`}
      style={{ borderTopWidth: 3, borderTopColor: edgeColor }}
    >
      <div className="mb-1 flex items-center justify-between gap-2">
        <h3 className="text-[12px] font-semibold uppercase tracking-[0.06em] text-soft">Registry check</h3>
        <span className="code text-[10.5px] text-soft">TFR · REGI service</span>
      </div>
      <p className={`text-[19px] font-semibold tracking-[-0.02em] ${flagged ? "text-risk" : "text-ink"}`}>
        {baseline.status_label}
      </p>
      <div className="mt-1 flex items-center gap-2">
        <span className="code text-[11px] text-soft">{baseline.status}</span>
        {baseline.hit_ids.length > 0 && (
          <span className="code text-[11px] text-soft">
            · {baseline.hit_ids.length} match{baseline.hit_ids.length === 1 ? "" : "es"}
          </span>
        )}
      </div>
      {baseline.hits.length > 0 && (
        <ul className="mt-2 space-y-1">
          {baseline.hits.map((hit) => (
            <li key={hit.record_id} className="code flex items-center gap-2 text-[11.5px]">
              <span
                className={`rounded-sm px-1.5 py-0.5 text-[10px] font-bold ${
                  hit.match === "EXCT" ? "bg-decline text-white" : "bg-[#30485F] text-white"
                }`}
              >
                {hit.match}
              </span>
              {hit.record_id}
              <span className="font-sans text-[11px] text-soft">
                {hit.source_bank} · {hit.financing_status}
              </span>
            </li>
          ))}
        </ul>
      )}
      {baseline.hits.length === 0 && (
        <p className="mt-1 text-[12px] text-soft">No exact or strict-partial registry match.</p>
      )}
      <button type="button" className="btn-ghost mt-2 -ml-2" onClick={onSwift}>
        Simulated SWIFT receipts →
      </button>
    </section>
  );
}

function LlmCard({ flag, config }: { flag: Flag; config: RuntimeConfig | null }) {
  const llm = flag.llm;
  const hasCandidates = llm.candidates.length > 0;
  return (
    <section
      className={`min-w-0 border border-line px-4 py-3 ${hasCandidates ? "bg-amber" : "bg-wash"}`}
      style={{ borderTopWidth: 3, borderTopColor: hasCandidates ? "#A47025" : "#396B99" }}
    >
      <div className="mb-1 flex items-center justify-between gap-2">
        <h3 className="text-[12px] font-semibold uppercase tracking-[0.06em] text-soft">LLM screening</h3>
        <span className="code text-[10.5px] text-soft">{llm.model ?? config?.llm_model ?? "—"}</span>
      </div>
      <p className={`text-[19px] font-semibold tracking-[-0.02em] ${hasCandidates ? "text-risk" : "text-ink"}`}>
        {llm.status === "ok"
          ? hasCandidates
            ? `${llm.candidates.length} suspected duplicate${llm.candidates.length === 1 ? "" : "s"}`
            : "No duplicate found"
          : llm.status === "unavailable"
            ? "LLM not configured"
            : "Screening incomplete"}
      </p>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 text-[11px] text-soft">
        <span className="code">{llm.status}</span>
        {llm.rounds != null && <span>· {llm.rounds} tool rounds</span>}
        <span>· {flag.tool_calls.length} SQL calls</span>
      </div>
      {!hasCandidates && llm.status === "ok" && (
        <p className="mt-1 text-[12px] text-soft">Tool evidence did not establish the same receivable.</p>
      )}
      {llm.status !== "ok" && llm.errors.length > 0 && (
        <p className="mt-1 text-[12px] text-decline">{llm.errors[0]}</p>
      )}
      <p className="mt-2 text-[11px] text-soft">
        {flag.verification.ok ? "Deterministic evidence verification passed." : "Evidence verification failed."}
      </p>
    </section>
  );
}

function CandidateCard({ candidate }: { candidate: Candidate }) {
  return (
    <article className="panel mb-3">
      <header className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
        <span className="code rounded-sm bg-[#30485F] px-1.5 py-0.5 text-[10px] font-bold text-white">
          SUSPECTED DUPLICATE
        </span>
        <span className="code text-[13px] font-bold text-action">{candidate.id}</span>
        <span className="ml-auto text-[11px] text-soft">{candidate.evidence.length} verified fields</span>
      </header>
      <div className="px-4 py-3">
        <p className="mb-3 text-[13.5px] leading-relaxed">{candidate.reason}</p>
        <EvidenceTable evidence={candidate.evidence} />
      </div>
    </article>
  );
}

export function ReviewView({ config, refreshToken, onChanged }: Props) {
  const { appId } = useParams<{ appId: string }>();
  const navigate = useNavigate();
  const activeId = appId ?? null;
  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [listLoaded, setListLoaded] = useState(false);
  const [detail, setDetail] = useState<AppDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [screening, setScreening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [swiftOpen, setSwiftOpen] = useState(false);
  const [decisionOpen, setDecisionOpen] = useState(false);
  const [newOpen, setNewOpen] = useState(false);
  const [action, setAction] = useState<"release" | "stop">("release");
  const [reason, setReason] = useState("");
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadApplications = useCallback(async () => {
    try {
      const data = await api.applications();
      setApplications(data.applications);
      setListLoaded(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot load applications.");
    }
  }, []);

  useEffect(() => {
    void loadApplications();
  }, [loadApplications, refreshToken]);

  // The URL is authoritative. Only redirect when it points at nothing: no appId,
  // or an appId that no longer exists (for example a custom case removed by Reset).
  const activeKnown = !listLoaded || (activeId !== null && applications.some((a) => a.app_id === activeId));
  useEffect(() => {
    if (!listLoaded || applications.length === 0 || activeKnown) return;
    const fallback = applications.find((a) => !isProcessed(a.status)) ?? applications[0];
    navigate(`/applications/${fallback.app_id}`, { replace: true });
  }, [listLoaded, applications, activeKnown, navigate]);

  const loadDetail = useCallback(async (id: string) => {
    setLoading(true);
    setError(null);
    try {
      setDetail(await api.application(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot load the application.");
      setDetail(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeId && activeKnown) void loadDetail(activeId);
    else if (!activeId) setDetail(null);
  }, [activeId, activeKnown, loadDetail, refreshToken]);

  const flag = detail?.latest_flag ?? null;
  const status = detail?.application.status;

  async function screen() {
    if (!activeId) return;
    setScreening(true);
    setError(null);
    try {
      await api.screen(activeId);
      await loadDetail(activeId);
      await loadApplications();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Screening failed.");
    } finally {
      setScreening(false);
    }
  }

  async function decide() {
    if (!activeId) return;
    if (reason.trim().length < 5) {
      setDecisionError("A review reason of at least 5 characters is required.");
      return;
    }
    setSubmitting(true);
    setDecisionError(null);
    try {
      await api.decide(activeId, action, reason.trim());
      setDecisionOpen(false);
      setReason("");
      await loadDetail(activeId);
      await loadApplications();
      onChanged();
    } catch (err) {
      setDecisionError(err instanceof Error ? err.message : "Decision failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function reopen() {
    if (!activeId) return;
    setScreening(true);
    try {
      await api.reopen(activeId);
      await loadDetail(activeId);
      await loadApplications();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reopen failed.");
    } finally {
      setScreening(false);
    }
  }

  async function exportReport() {
    if (!activeId) return;
    try {
      const report = await api.exportReport(activeId);
      download(`${activeId}-audit-report.json`, report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  }

  async function resetDemo() {
    if (!window.confirm("Reset all applications, flags and dynamically registered records to the seed state?")) return;
    try {
      await api.reset();
      setDetail(null);
      await loadApplications();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed.");
    }
  }

  const identity = useMemo(() => {
    if (!detail) return null;
    const app = detail.application;
    return {
      app,
      canRelease: RELEASE_ALLOWED.includes(app.status),
      canReopen: REOPENABLE.includes(app.status),
      processed: isProcessed(app.status),
    };
  }, [detail]);

  const app = detail?.application;
  const receipt = flag?.baseline.swift;

  return (
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      <Queue
        applications={applications}
        activeId={activeId}
        onSelect={(id) => navigate(`/applications/${id}`)}
        onCreate={() => setNewOpen(true)}
        onReset={() => void resetDemo()}
        busy={screening}
      />

      <main className="min-w-0 flex-1 overflow-auto">
        <div className="mx-auto max-w-[1180px] px-5 pb-12 pt-6 lg:px-10 lg:pt-8">
          {error && (
            <div className="mb-4 border-l-2 border-decline bg-declineSurface px-3 py-2 text-[13px] text-decline">
              {error}
            </div>
          )}
          {!app && !loading && <p className="py-10 text-[14px] text-soft">Select an application to begin.</p>}
          {loading && !app && <p className="py-10 text-[14px] text-soft">Loading case…</p>}

          {app && identity && (
            <>
              <div className="flex flex-wrap items-center gap-2.5 border-t-[3px] border-slate pt-3 text-[12px] text-soft">
                <span className="code font-semibold tracking-[0.03em] text-slate">{app.app_id}</span>
                <span className="text-[#93A2B1]">/</span>
                <span>Bank B · incoming application</span>
                <span className="ml-1 border-l border-line pl-3">
                  <StatusPill status={app.status} />
                </span>
                {detail && detail.screening_runs > 1 && (
                  <span className="code ml-auto text-[10.5px] text-soft">
                    {detail.screening_runs} screening runs
                  </span>
                )}
              </div>

              <div className="mt-2 grid grid-cols-1 items-end gap-5 md:grid-cols-[minmax(0,1fr)_auto]">
                <h1 className="break-words font-serif text-[38px] font-medium leading-[1.08] tracking-[-0.045em] lg:text-[52px]">
                  {app.invoice.invoice_number}
                </h1>
                <dl className="text-right">
                  <dt className="label">Requested amount</dt>
                  <dd className="mt-0.5 text-[24px] font-semibold tabular-nums tracking-[-0.04em] lg:text-[28px]">
                    {money(app.invoice.amount, app.invoice.currency)}
                  </dd>
                </dl>
              </div>

              <div className="mt-4 grid gap-4 bg-wash px-4 py-3 sm:grid-cols-3 sm:gap-0">
                <dl className="min-w-0">
                  <dt className="label">Seller</dt>
                  <dd className="mt-1 break-words text-[13.5px] font-medium">{app.invoice.seller}</dd>
                </dl>
                <dl className="min-w-0 border-line sm:border-l sm:pl-4">
                  <dt className="label">Buyer</dt>
                  <dd className="mt-1 break-words text-[13.5px] font-medium">{app.invoice.buyer}</dd>
                </dl>
                <dl className="min-w-0 border-line sm:border-l sm:pl-4">
                  <dt className="label">Issue date</dt>
                  <dd className="code mt-1 text-[13px]">{app.invoice.issue_date}</dd>
                </dl>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => void screen()}
                    disabled={screening}
                  >
                    {screening ? "Screening…" : flag ? "Re-screen" : "Run screening"}
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => setDecisionOpen(true)}
                    disabled={!flag || identity.processed}
                  >
                    Review decision
                  </button>
                  {identity.canReopen && (
                    <button type="button" className="btn-secondary" onClick={() => void reopen()} disabled={screening}>
                      Reopen case
                    </button>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="btn-secondary" onClick={() => void exportReport()}>
                    Export JSON
                  </button>
                  {receipt && (
                    <button type="button" className="btn-secondary" onClick={() => setSwiftOpen(true)}>
                      SWIFT trace
                    </button>
                  )}
                </div>
              </div>

              {flag ? (
                <>
                  <div className="mt-5 grid grid-cols-1 gap-px bg-line md:grid-cols-2">
                    <RegistryCard flag={flag} onSwift={() => setSwiftOpen(true)} />
                    <LlmCard flag={flag} config={config} />
                  </div>

                  <div className="mt-4">
                    <ToolTrace calls={flag.tool_calls} />
                  </div>

                  <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,0.85fr)]">
                    <div className="min-w-0">
                      <h2 className="mb-3 text-[17px] font-semibold tracking-[-0.02em]">Suspected duplicates</h2>
                      {flag.llm.candidates.length === 0 ? (
                        <div className="panel border-dashed px-4 py-6 text-[13px] text-soft">
                          The screening agent found no registry record for the same receivable.
                        </div>
                      ) : (
                        flag.llm.candidates.map((candidate) => (
                          <CandidateCard key={candidate.id} candidate={candidate} />
                        ))
                      )}

                      {flag.llm.contrast && (
                        <section className="panel mt-4 border-l-[3px] border-l-[#8293A4]">
                          <header className="border-b border-line px-4 py-2.5">
                            <span className="code text-[10px] font-bold uppercase tracking-[0.06em] text-soft">
                              Ruled out
                            </span>
                            <span className="code ml-2 text-[13px] font-semibold">{flag.llm.contrast.id}</span>
                          </header>
                          <p className="px-4 py-3 text-[13px] leading-relaxed">{flag.llm.contrast.reason}</p>
                        </section>
                      )}

                      <section className="panel mt-4 px-4 py-3">
                        <h3 className="text-[12px] font-semibold uppercase tracking-[0.06em] text-soft">
                          Deterministic verification
                        </h3>
                        {flag.verification.ok ? (
                          <p className="mt-1.5 border-l-2 border-green bg-successSurface px-3 py-2 text-[12.5px] text-green">
                            Passed. Every candidate id exists in trade_records and every quoted
                            current/registered value matches the source field byte-for-byte
                            {flag.verification.retried ? " (after one corrective retry)" : ""}.
                          </p>
                        ) : (
                          <div className="mt-1.5 border-l-2 border-decline bg-declineSurface px-3 py-2 text-[12.5px] text-decline">
                            <p className="font-semibold">Failed. Unverified model output was discarded.</p>
                            <ul className="mt-1 list-disc space-y-0.5 pl-4">
                              {(flag.verification.errors ?? []).slice(0, 6).map((err) => (
                                <li key={err}>{err}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </section>
                    </div>

                    <aside className="min-w-0 lg:border-l lg:border-line lg:pl-5">
                      <h2 className="mb-3 text-[17px] font-semibold tracking-[-0.02em]">Registry rule audit</h2>
                      <p className="mb-2 text-[12px] leading-relaxed text-soft">{flag.baseline.rule}</p>
                      <div className="overflow-x-auto border border-line">
                        <table className="w-full border-collapse text-left">
                          <thead>
                            <tr>
                              <th className="th">Record</th>
                              <th className="th">Hash</th>
                              <th className="th">Amt</th>
                              <th className="th">Date</th>
                              <th className="th">No.</th>
                              <th className="th">Party</th>
                              <th className="th">Match</th>
                            </tr>
                          </thead>
                          <tbody>
                            {flag.baseline.checks.map((check) => (
                              <tr key={check.record_id} className={check.match ? "bg-[#FBF7EE]" : ""}>
                                <td className="td code py-1.5 text-[11px]">{check.record_id}</td>
                                <td className="td py-1.5 text-center text-[11px]">{check.fingerprint_equal ? "✓" : "·"}</td>
                                <td className="td py-1.5 text-center text-[11px]">{check.amount_equal ? "✓" : "·"}</td>
                                <td className="td py-1.5 text-center text-[11px]">{check.date_equal ? "✓" : "·"}</td>
                                <td className="td py-1.5 text-center text-[11px]">{check.invoice_equal ? "✓" : "·"}</td>
                                <td className="td py-1.5 text-center text-[11px]">
                                  {(check.seller_equal ? "S" : "") + (check.buyer_equal ? "B" : "") || "·"}
                                </td>
                                <td className="td code py-1.5 text-[10px] font-bold">{check.match ?? "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <p className="mt-2 text-[11px] leading-relaxed text-soft">
                        S = seller equal, B = buyer equal. PART needs amount, currency and date equal plus both
                        parties or the invoice number with one party.
                      </p>

                      {flag.human_decision && (
                        <div className="mt-5 border border-line bg-wash px-3 py-2.5">
                          <p className="label">Human decision</p>
                          <p className="mt-1 text-[13px] font-semibold">
                            {flag.human_decision === "release" ? "Released to registry" : "Declined"}
                          </p>
                          <p className="mt-1 text-[12.5px] leading-relaxed text-soft">{flag.human_reason}</p>
                        </div>
                      )}
                    </aside>
                  </div>
                </>
              ) : (
                <div className="mt-6 border border-dashed border-line px-5 py-8">
                  <h2 className="text-[16px] font-semibold">Not screened yet</h2>
                  <p className="mt-1 max-w-[52ch] text-[13px] leading-relaxed text-soft">
                    Run the registry baseline and the LLM tool-calling agent to produce an auditable risk flag.
                    {config && !config.llm_configured && (
                      <> The LLM is not configured, so only the deterministic baseline will be recorded.</>
                    )}
                  </p>
                  <button type="button" className="btn-primary mt-4" onClick={() => void screen()} disabled={screening}>
                    {screening ? "Screening…" : "Run screening"}
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </main>

      <NewInvoiceModal
        open={newOpen}
        onClose={() => setNewOpen(false)}
        onCreated={(created) => {
          void loadApplications();
          onChanged();
          navigate(`/applications/${created.app_id}`);
        }}
      />

      <Drawer
        open={swiftOpen}
        title="SWIFT / TFR receipts"
        reference={`${app?.app_id ?? ""} · simulated registry API`}
        onClose={() => setSwiftOpen(false)}
      >
        {receipt && (
          <div className="space-y-4">
            {[
              ["POST /registrations", receipt.post],
              ["GET /status/{request}", receipt.status],
              ...receipt.document_matches.map((m) => [`GET ${m.path}`, m] as [string, unknown]),
            ].map(([label, value]) => (
              <div key={String(label)}>
                <h3 className="label mb-1.5">{String(label)}</h3>
                <pre className="overflow-x-auto whitespace-pre-wrap break-words border border-line bg-wash p-3 font-mono text-[11px] leading-relaxed">
                  {JSON.stringify(value, null, 2)}
                </pre>
              </div>
            ))}
          </div>
        )}
      </Drawer>

      <Drawer
        open={decisionOpen}
        title="Human review decision"
        reference={`${app?.app_id ?? ""} · reason is mandatory`}
        onClose={() => setDecisionOpen(false)}
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setDecisionOpen(false)} disabled={submitting}>
              Cancel
            </button>
            <button type="button" className="btn-primary" onClick={() => void decide()} disabled={submitting}>
              {submitting ? "Recording…" : "Record decision"}
            </button>
          </>
        }
      >
        <p className="mb-4 text-[13px] leading-relaxed text-soft">
          Releasing writes the invoice into the live registry as a Bank B record, which makes it visible to
          every later screening. Declining closes the case without a registry write.
        </p>
        <div className="mb-4 border-l-[3px] border-[#8293A4] bg-wash px-3 py-2.5 text-[12.5px]">
          <p>
            <span className="font-semibold">Case:</span> {app?.app_id} · {app?.invoice.invoice_number}
          </p>
          <p className="mt-1">
            <span className="font-semibold">Status:</span> {app?.status}
          </p>
          <p className="mt-1">
            <span className="font-semibold">LLM candidates:</span> {flag?.llm.candidates.length ?? 0}
          </p>
        </div>
        <fieldset className="mb-4">
          <legend className="label mb-2">Decision</legend>
          <div className="flex gap-2">
            {(["release", "stop"] as const).map((option) => {
              const disabled = option === "release" && !(status && RELEASE_ALLOWED.includes(status));
              return (
                <label
                  key={option}
                  className={`flex items-center gap-2 border px-3 py-1.5 text-[13px] ${
                    action === option ? "border-action bg-[#E3EDF7]" : "border-[#8293A4] bg-white"
                  } ${disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer"}`}
                >
                  <input
                    type="radio"
                    name="decision"
                    value={option}
                    checked={action === option}
                    disabled={disabled}
                    onChange={() => setAction(option)}
                    className="accent-[#284F73]"
                  />
                  {option === "release" ? "Release to registry" : "Decline"}
                </label>
              );
            })}
          </div>
          {status === "ALREADY_FINANCED" && (
            <p className="mt-2 text-[12px] text-risk">
              This application already matches a financed record; release is blocked at the API level.
            </p>
          )}
        </fieldset>
        <label className="block">
          <span className="label mb-1 block">Reason (required)</span>
          <textarea
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            rows={5}
            className="w-full resize-y rounded-[2px] border border-[#8293A4] bg-white p-2.5 text-[13px]"
            placeholder="Record the evidence you relied on…"
          />
        </label>
        {decisionError && (
          <p className="mt-2 border-l-2 border-decline bg-declineSurface px-3 py-2 text-[12.5px] text-decline">
            {decisionError}
          </p>
        )}
      </Drawer>
    </div>
  );
}
