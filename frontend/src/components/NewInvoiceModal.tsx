import { useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { api } from "../api";
import type { ApplicationSummary } from "../types";
import { Drawer } from "./Drawer";

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: (app: ApplicationSummary) => void;
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const DATE_ERROR = "Enter a valid date as YYYY-MM-DD.";

/** Strict ISO-8601 calendar date: matches YYYY-MM-DD and is a real Gregorian date (rejects 2026-02-30). */
export function isValidIsoDate(value: string): boolean {
  if (!ISO_DATE.test(value)) return false;
  const [y, m, d] = value.split("-").map(Number);
  if (m < 1 || m > 12 || d < 1) return false;
  const date = new Date(Date.UTC(y, m - 1, d));
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d;
}

const EMPTY = {
  invoice_number: "",
  seller: "",
  buyer: "",
  amount: "",
  currency: "HKD",
  issue_date: "",
};

export function NewInvoiceModal({ open, onClose, onCreated }: Props) {
  const [form, setForm] = useState({ ...EMPTY });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const update = (key: keyof typeof form) => (event: ChangeEvent<HTMLInputElement>) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }));

  const dateInvalid = form.issue_date !== "" && !isValidIsoDate(form.issue_date);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!isValidIsoDate(form.issue_date)) {
      setError(DATE_ERROR);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const app = await api.createApplication(form);
      setForm({ ...EMPTY });
      onCreated(app);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create the application.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Drawer
      open={open}
      title="New test invoice"
      reference="Manual intake · six structured fields"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" form="new-invoice" className="btn-primary" disabled={busy}>
            {busy ? "Creating…" : "Create application"}
          </button>
        </>
      }
    >
      <p className="mb-5 text-[13px] leading-relaxed text-soft">
        Upstream OCR / SWIFT has already structured the invoice. Submit the six fields exactly as received to
        test the registry and the semantic screener.
      </p>
      <form id="new-invoice" onSubmit={submit} className="space-y-4" translate="no">
        {(
          [
            ["invoice_number", "Invoice number", "INV-5472"],
            ["seller", "Seller", "East Bridge Survey Equipment Limited"],
            ["buyer", "Buyer", "Coastal Water Supply Limited"],
            ["amount", "Amount", "86400.00"],
            ["currency", "Currency", "HKD"],
            ["issue_date", "Issue date", "YYYY-MM-DD"],
          ] as [keyof typeof form, string, string][]
        ).map(([key, label, placeholder]) => (
          <label key={key} className="block">
            <span className="label mb-1 block">{label}</span>
            <input
              required
              value={form[key]}
              onChange={update(key)}
              placeholder={placeholder}
              type="text"
              inputMode={key === "amount" ? "decimal" : key === "issue_date" ? "numeric" : undefined}
              maxLength={key === "issue_date" ? 10 : undefined}
              autoComplete="off"
              spellCheck={false}
              translate="no"
              aria-invalid={key === "issue_date" && dateInvalid ? true : undefined}
              className={`w-full rounded-[2px] border bg-white px-2.5 py-2 text-[13.5px] outline-none focus:border-accent ${
                key === "issue_date" ? "font-mono tracking-wide" : ""
              } ${key === "issue_date" && dateInvalid ? "border-decline" : "border-[#8293A4]"}`}
            />
            {key === "issue_date" && dateInvalid && (
              <span className="mt-1 block text-[12px] text-decline">{DATE_ERROR}</span>
            )}
          </label>
        ))}
        {error && (
          <p className="border-l-2 border-decline bg-declineSurface px-3 py-2 text-[12.5px] text-decline">{error}</p>
        )}
      </form>
    </Drawer>
  );
}
