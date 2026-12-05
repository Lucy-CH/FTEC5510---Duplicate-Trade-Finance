import type { ReactNode } from "react";

interface Props {
  open: boolean;
  title: string;
  reference?: string;
  onClose: () => void;
  footer?: ReactNode;
  children: ReactNode;
}

export function Drawer({ open, title, reference, onClose, footer, children }: Props) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button
        type="button"
        aria-label="Close panel"
        onClick={onClose}
        className="absolute inset-0 cursor-default bg-[#101F30]/40"
      />
      <aside className="relative flex h-full w-full max-w-[640px] flex-col border-l border-line bg-white shadow-[-8px_0_36px_rgba(20,40,63,0.14)]">
        <header className="flex items-center justify-between gap-3 border-b border-line px-6 pb-4 pt-5">
          <div className="min-w-0">
            {reference && <div className="code mb-1 text-[11px] text-soft">{reference}</div>}
            <h2 className="truncate text-[20px] font-semibold tracking-[-0.02em]">{title}</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="h-8 w-8 shrink-0 rounded-[2px] border border-line text-[20px] leading-none text-soft hover:bg-wash"
            aria-label="Close"
          >
            ×
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-auto px-6 py-5">{children}</div>
        {footer && (
          <footer className="flex items-center justify-end gap-2 border-t border-line px-6 py-3">{footer}</footer>
        )}
      </aside>
    </div>
  );
}
