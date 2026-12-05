import type { Evidence } from "../types";

const FIELD_LABEL: Record<string, string> = {
  invoice_number: "Invoice number",
  seller: "Seller",
  buyer: "Buyer",
  amount: "Amount",
  currency: "Currency",
  issue_date: "Issue date",
};

export function EvidenceTable({ evidence }: { evidence: Evidence[] }) {
  return (
    <div className="overflow-x-auto border border-line">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr>
            <th className="th w-[130px]">Field</th>
            <th className="th">This application</th>
            <th className="th">Registered record</th>
            <th className="th w-[74px] text-right">Check</th>
          </tr>
        </thead>
        <tbody>
          {evidence.map((row) => {
            const identical = row.current === row.registered;
            return (
              <tr key={row.field}>
                <td className="td font-medium text-soft">{FIELD_LABEL[row.field] ?? row.field}</td>
                <td className="td break-words font-mono text-[12px]">{row.current}</td>
                <td className="td break-words font-mono text-[12px]">{row.registered}</td>
                <td className={`td text-right font-mono text-[11px] ${identical ? "text-green" : "text-risk"}`}>
                  {identical ? "=" : "≠"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
