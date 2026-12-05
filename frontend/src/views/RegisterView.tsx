import { useEffect, useMemo, useState } from "react";
import { api, money } from "../api";
import type { TradeRecord } from "../types";

interface Props {
  refreshToken: number;
}

export function RegisterView({ refreshToken }: Props) {
  const [records, setRecords] = useState<TradeRecord[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [bank, setBank] = useState<"all" | "Bank A" | "Bank B">("all");

  useEffect(() => {
    api
      .records()
      .then((data) => setRecords(data.records))
      .catch((err) => setError(err instanceof Error ? err.message : "Cannot load the register."));
  }, [refreshToken]);

  const filtered = useMemo(
    () =>
      records.filter((record) => {
        if (bank !== "all" && record.source_bank !== bank) return false;
        if (!query.trim()) return true;
        const haystack = `${record.record_id} ${record.invoice.invoice_number} ${record.invoice.seller} ${record.invoice.buyer}`.toLowerCase();
        return haystack.includes(query.trim().toLowerCase());
      }),
    [records, bank, query],
  );

  const bankBCount = records.filter((r) => r.source_bank === "Bank B").length;

  return (
    <div className="h-full overflow-auto">
      <div className="mx-auto max-w-[1320px] px-5 pb-14 pt-7 lg:px-10">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-4">
          <div>
            <p className="label">Trade record DB</p>
            <h1 className="mt-1 font-serif text-[34px] tracking-[-0.04em]">Live registry</h1>
            <p className="mt-1 max-w-[70ch] text-[13px] leading-relaxed text-soft">
              Bank A financed records plus records released by the Bank B reviewer. A release is written to
              PostgreSQL immediately and becomes visible to every later screening.
            </p>
          </div>
          <div className="flex gap-6 text-right">
            <div>
              <p className="label">Records</p>
              <p className="text-[24px] font-semibold tabular-nums">{records.length}</p>
            </div>
            <div>
              <p className="label">Bank B released</p>
              <p className={`text-[24px] font-semibold tabular-nums ${bankBCount ? "text-green" : "text-soft"}`}>
                {bankBCount}
              </p>
            </div>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <div className="flex rounded-[4px] border border-line bg-inset p-[3px]">
            {(["all", "Bank A", "Bank B"] as const).map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setBank(option)}
                className={`min-h-[30px] rounded-[3px] px-3 text-[12px] font-medium ${
                  bank === option ? "bg-[#30485F] font-semibold text-white" : "text-soft hover:bg-[#DDE5ED]"
                }`}
              >
                {option === "all" ? "All banks" : option}
              </button>
            ))}
          </div>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search record, invoice, seller or buyer"
            className="min-h-[36px] min-w-[260px] flex-1 rounded-[3px] border border-line bg-white px-3 text-[13px]"
          />
        </div>

        {error && (
          <p className="mt-4 border-l-2 border-decline bg-declineSurface px-3 py-2 text-[13px] text-decline">{error}</p>
        )}

        <div className="mt-4 overflow-x-auto border border-line">
          <table className="w-full min-w-[980px] border-collapse text-left">
            <thead>
              <tr>
                <th className="th">Record</th>
                <th className="th">Bank</th>
                <th className="th">Financing status</th>
                <th className="th">Invoice</th>
                <th className="th">Seller</th>
                <th className="th">Buyer</th>
                <th className="th text-right">Amount</th>
                <th className="th">Issue date</th>
                <th className="th">SHA-256</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((record) => (
                <tr key={record.record_id} className={record.source_bank === "Bank B" ? "bg-[#F3F8F4]" : ""}>
                  <td className="td code font-semibold text-action">{record.record_id}</td>
                  <td className="td whitespace-nowrap">{record.source_bank}</td>
                  <td className="td whitespace-nowrap">
                    <span
                      className={`code text-[10.5px] font-bold ${
                        record.financing_status === "FINANCED" ? "text-decline" : "text-green"
                      }`}
                    >
                      {record.financing_status}
                    </span>
                  </td>
                  <td className="td code text-[11.5px]">{record.invoice.invoice_number}</td>
                  <td className="td max-w-[220px] break-words">{record.invoice.seller}</td>
                  <td className="td max-w-[220px] break-words">{record.invoice.buyer}</td>
                  <td className="td whitespace-nowrap text-right tabular-nums">
                    {money(record.invoice.amount, record.invoice.currency)}
                  </td>
                  <td className="td code text-[11.5px]">{record.invoice.issue_date}</td>
                  <td className="td code text-[10px] text-soft">{record.sha256_fingerprint.slice(0, 12)}…</td>
                </tr>
              ))}
            </tbody>
          </table>
          {filtered.length === 0 && <p className="px-4 py-6 text-[13px] text-soft">No records match this filter.</p>}
        </div>
      </div>
    </div>
  );
}
