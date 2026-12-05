import { useState } from "react";
import type { ToolCall } from "../types";

function rowsTable(rows: Record<string, unknown>[]) {
  if (!rows.length) return <p className="px-3 py-2 text-[12px] text-soft">No rows returned.</p>;
  const columns = Object.keys(rows[0]).slice(0, 9);
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c} className="th whitespace-nowrap px-2 py-1.5 text-[10px]">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 20).map((row, index) => (
            <tr key={index} className="odd:bg-wash/50">
              {columns.map((c) => (
                <td key={c} className="td whitespace-nowrap px-2 py-1.5 font-mono text-[11px]">
                  {String(row[c] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ToolTrace({ calls }: { calls: ToolCall[] }) {
  const [open, setOpen] = useState(true);
  return (
    <section className="panel mb-6">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
      >
        <span className="flex items-center gap-2 text-[14px] font-semibold">
          <span className="code rounded-sm bg-mast px-1.5 py-0.5 text-[10px] font-bold text-white">SQL</span>
          Tool-call trace
          <span className="code text-[11px] font-normal text-soft">
            {calls.length} call{calls.length === 1 ? "" : "s"}
          </span>
        </span>
        <span className="text-[12px] text-soft">{open ? "Collapse" : "Expand"}</span>
      </button>
      {open && (
        <div className="border-t border-line">
          {calls.length === 0 && (
            <p className="px-4 py-4 text-[13px] text-soft">
              No tool calls recorded. Screen the application with a configured LLM to see live SQL.
            </p>
          )}
          {calls.map((call) => (
            <article key={call.step} className="border-b border-line last:border-0">
              <header className="flex flex-wrap items-center gap-2 bg-wash/60 px-4 py-2">
                <span className="code text-[10px] font-bold text-soft">#{call.step}</span>
                <span className="code text-[12px] font-semibold text-action">{call.tool}</span>
                <span className="code ml-auto text-[10.5px] text-soft">
                  {call.row_count} row{call.row_count === 1 ? "" : "s"} · {call.duration_ms} ms
                </span>
              </header>
              <div className="space-y-2 px-4 py-3">
                <div className="code break-all text-[11px] text-soft">
                  <span className="font-semibold text-slate">args</span>{" "}
                  {JSON.stringify(call.arguments)}
                </div>
                {call.sql && (
                  <pre className="overflow-x-auto whitespace-pre-wrap break-words border border-line bg-[#FAFBFC] p-2.5 font-mono text-[11px] leading-relaxed text-[#24384d]">
                    {call.sql}
                  </pre>
                )}
                {call.error && (
                  <p className="border-l-2 border-decline bg-declineSurface px-2.5 py-1.5 text-[12px] text-decline">
                    {call.error}
                  </p>
                )}
                {call.row_count > 0 && rowsTable(call.rows)}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
