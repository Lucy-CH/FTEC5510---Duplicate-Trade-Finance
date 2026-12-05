import { useState } from "react";
import { isProcessed, money, NEEDS_ATTENTION } from "../api";
import type { ApplicationSummary } from "../types";
import { StatusPill } from "./StatusPill";

type Filter = "all" | "attention" | "processed";

interface Props {
  applications: ApplicationSummary[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onReset: () => void;
  busy: boolean;
}

function Item({
  app,
  active,
  onSelect,
}: {
  app: ApplicationSummary;
  active: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-current={active}
      className={`block w-full border-b border-line px-4 py-3 text-left transition-colors ${
        active ? "bg-[#E3EDF7] shadow-[inset_3px_0_#396B99]" : "bg-transparent hover:bg-[#EAF0F5]"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="code text-[11px] font-semibold tracking-[0.03em] text-soft">{app.app_id}</span>
        <StatusPill status={app.status} />
      </div>
      <div className="mt-1 line-clamp-2 text-[13.5px] font-semibold leading-snug text-ink">
        {app.invoice.seller}
      </div>
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <span className="code truncate text-[11px] text-soft">{app.invoice.invoice_number}</span>
        <span className="code shrink-0 text-[11px] text-soft">
          {money(app.invoice.amount, app.invoice.currency)}
        </span>
      </div>
    </button>
  );
}

export function Queue({ applications, activeId, onSelect, onCreate, onReset, busy }: Props) {
  const [filter, setFilter] = useState<Filter>("all");

  const visible = applications.filter((app) => {
    if (filter === "processed") return isProcessed(app.status);
    if (filter === "attention")
      return !isProcessed(app.status) && (app.status === "UNSCREENED" || NEEDS_ATTENTION.includes(app.status));
    return true;
  });
  const open = visible.filter((app) => !isProcessed(app.status));
  const processed = visible.filter((app) => isProcessed(app.status));

  const filters: { key: Filter; label: string }[] = [
    { key: "all", label: "All" },
    { key: "attention", label: "Needs review" },
    { key: "processed", label: "Processed" },
  ];

  return (
    <aside className="flex min-h-0 w-full flex-col overflow-hidden border-r border-line bg-queue lg:w-[310px] lg:shrink-0">
      <div className="flex items-baseline justify-between px-4 pb-3 pt-5">
        <h2 className="text-[19px] font-bold tracking-[-0.035em]">Applications</h2>
        <span className="text-[11.5px] tabular-nums text-soft">{applications.length} cases</span>
      </div>

      <div className="mx-4 mb-3 grid grid-cols-3 gap-0.5 rounded-[5px] border border-line bg-inset p-[3px]">
        {filters.map((f) => (
          <button
            key={f.key}
            type="button"
            onClick={() => setFilter(f.key)}
            className={`min-h-[30px] rounded-[3px] px-2 text-[11.5px] font-medium transition-colors ${
              filter === f.key ? "bg-[#30485F] font-semibold text-white" : "text-soft hover:bg-[#DDE5ED]"
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      <div className="flex gap-2 px-4 pb-3">
        <button type="button" className="btn-primary flex-1" onClick={onCreate} disabled={busy}>
          + New test invoice
        </button>
        <button
          type="button"
          className="btn-secondary px-2.5"
          onClick={onReset}
          disabled={busy}
          title="Reset demo data"
        >
          Reset
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-auto border-t border-line">
        {open.length > 0 && (
          <div>
            <h3 className="flex items-center gap-2 bg-inset px-4 py-1.5 text-[11px] font-bold uppercase tracking-[0.05em] text-slate">
              Open <span className="font-mono text-[10px] font-normal text-soft">{open.length}</span>
            </h3>
            {open.map((app) => (
              <Item key={app.app_id} app={app} active={app.app_id === activeId} onSelect={() => onSelect(app.app_id)} />
            ))}
          </div>
        )}
        {processed.length > 0 && (
          <div>
            <h3 className="flex items-center gap-2 bg-inset px-4 py-1.5 text-[11px] font-bold uppercase tracking-[0.05em] text-slate">
              Processed <span className="font-mono text-[10px] font-normal text-soft">{processed.length}</span>
            </h3>
            {processed.map((app) => (
              <Item key={app.app_id} app={app} active={app.app_id === activeId} onSelect={() => onSelect(app.app_id)} />
            ))}
          </div>
        )}
        {visible.length === 0 && <p className="px-4 py-5 text-[13px] text-soft">No applications in this view.</p>}
      </div>
    </aside>
  );
}
