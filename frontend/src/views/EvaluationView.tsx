import { useState } from "react";
import { api } from "../api";
import type { EvaluationMetrics, EvaluationResult } from "../types";

interface Props {
  llmConfigured: boolean;
}

function Score({ label, metrics }: { label: string; metrics: EvaluationMetrics }) {
  return (
    <section className="panel px-4 py-4">
      <p className="text-[12px] font-semibold uppercase tracking-[0.06em] text-soft">{label}</p>
      <div className="mt-1 flex items-end gap-4">
        <div>
          <p className="label">F1</p>
          <p className="text-[32px] font-semibold tabular-nums leading-tight">{metrics.f1.toFixed(3)}</p>
        </div>
        <div className="mb-1 grid grid-cols-2 gap-x-5 gap-y-0.5 text-[12px]">
          <span className="text-soft">Precision</span>
          <span className="text-right font-mono tabular-nums">{metrics.precision.toFixed(3)}</span>
          <span className="text-soft">Recall</span>
          <span className="text-right font-mono tabular-nums">{metrics.recall.toFixed(3)}</span>
        </div>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-1 border-t border-line pt-2 text-[11.5px] sm:grid-cols-4">
        <div>
          <p className="text-soft">TP</p>
          <p className="font-mono text-[15px] font-semibold">{metrics.true_positives}</p>
        </div>
        <div>
          <p className="text-soft">False pos.</p>
          <p className="font-mono text-[15px] font-semibold text-risk">{metrics.false_positives}</p>
        </div>
        <div>
          <p className="text-soft">Missed</p>
          <p className="font-mono text-[15px] font-semibold text-decline">{metrics.false_negatives}</p>
        </div>
        <div>
          <p className="text-soft">Cases</p>
          <p className="font-mono text-[15px] font-semibold">{metrics.evaluated_cases}</p>
        </div>
      </div>
    </section>
  );
}

function Ids({ ids, tone }: { ids: string[]; tone: "hit" | "miss" | "extra" }) {
  if (ids.length === 0) return <span className="text-[11px] text-[#93A2B1]">—</span>;
  const styles = {
    hit: "bg-successSurface text-green border-[#A9C9B6]",
    miss: "bg-[#FBF2DF] text-risk border-[#D9C08C]",
    extra: "bg-declineSurface text-decline border-[#D8AFB6]",
  }[tone];
  return (
    <span className="inline-flex flex-wrap gap-1">
      {ids.map((id) => (
        <span key={id} className={`code rounded-sm border px-1 py-0.5 text-[10.5px] ${styles}`}>
          {id}
        </span>
      ))}
    </span>
  );
}

export function EvaluationView({ llmConfigured }: Props) {
  const [result, setResult] = useState<EvaluationResult | null>(null);
  const [rerun, setRerun] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setRunning(true);
    setError(null);
    try {
      setResult(await api.evaluate(rerun));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="h-full overflow-auto">
      <div className="mx-auto max-w-[1320px] px-5 pb-14 pt-7 lg:px-10">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-4">
          <div>
            <p className="label">Ground-truth benchmark · hidden ledger</p>
            <h1 className="mt-1 font-serif text-[34px] tracking-[-0.04em]">Evaluation dashboard</h1>
            <p className="mt-1 max-w-[74ch] text-[13px] leading-relaxed text-soft">
              Each application is scored against the hidden receivable ledger: two records are the same
              receivable only when their AR id agrees and the invoice is still outstanding or registered only.
              Baseline is recomputed live; the LLM column uses the latest persisted screening run unless you
              re-screen.
            </p>
          </div>
          <div className="flex flex-col items-end gap-2">
            <label className="flex items-center gap-2 text-[12px] text-soft">
              <input
                type="checkbox"
                checked={rerun}
                onChange={(event) => setRerun(event.target.checked)}
                className="accent-[#284F73]"
              />
              Re-screen every case with live LLM
            </label>
            <button type="button" className="btn-primary" onClick={() => void run()} disabled={running}>
              {running ? "Running evaluation…" : "Run evaluation"}
            </button>
            {rerun && !llmConfigured && (
              <p className="max-w-[280px] text-right text-[11px] text-risk">
                No LLM key configured: re-screening will record baseline-only runs.
              </p>
            )}
          </div>
        </div>

        {error && (
          <p className="mt-4 border-l-2 border-decline bg-declineSurface px-3 py-2 text-[13px] text-decline">{error}</p>
        )}

        {!result && !running && (
          <div className="mt-6 border border-dashed border-line px-5 py-8">
            <h2 className="text-[16px] font-semibold">No evaluation yet</h2>
            <p className="mt-1 max-w-[70ch] text-[13px] leading-relaxed text-soft">
              Run the benchmark to compare the deterministic registry baseline with the semantic
              tool-calling agent across all seeded applications.
            </p>
          </div>
        )}

        {result && (
          <>
            <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-2">
              <Score label={result.baseline.label} metrics={result.baseline} />
              <Score label={result.llm.label} metrics={result.llm} />
            </div>

            <div className="mt-6 overflow-x-auto border border-line">
              <table className="w-full min-w-[940px] border-collapse text-left">
                <thead>
                  <tr>
                    <th className="th">Case</th>
                    <th className="th">Truth</th>
                    <th className="th">Baseline</th>
                    <th className="th">Hits</th>
                    <th className="th">Missed</th>
                    <th className="th">False pos.</th>
                    <th className="th">LLM</th>
                    <th className="th">Hits</th>
                    <th className="th">Missed</th>
                    <th className="th">False pos.</th>
                  </tr>
                </thead>
                <tbody>
                  {result.cases.map((row) => (
                    <tr key={row.app_id}>
                      <td className="td code font-semibold text-action">{row.app_id}</td>
                      <td className="td"><Ids ids={row.truth} tone="hit" /></td>
                      <td className="td code text-[10.5px]">{row.baseline_status}</td>
                      <td className="td"><Ids ids={row.baseline.hit} tone="hit" /></td>
                      <td className="td"><Ids ids={row.baseline.miss} tone="miss" /></td>
                      <td className="td"><Ids ids={row.baseline.extra} tone="extra" /></td>
                      <td className="td code text-[10.5px] text-soft">{row.llm_status}</td>
                      <td className="td">{row.llm ? <Ids ids={row.llm.hit} tone="hit" /> : <span className="text-[11px] text-soft">unscreened</span>}</td>
                      <td className="td">{row.llm ? <Ids ids={row.llm.miss} tone="miss" /> : <span className="text-[11px] text-[#93A2B1]">—</span>}</td>
                      <td className="td">{row.llm ? <Ids ids={row.llm.extra} tone="extra" /> : <span className="text-[11px] text-[#93A2B1]">—</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[11px] text-soft">
              Generated {new Date(result.generated_at).toLocaleString()} · ground-truth ledger is never exposed
              through the LLM tools or the REST API.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
