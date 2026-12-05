import type { StatusKey } from "../types";

const STYLE: Record<StatusKey, string> = {
  UNSCREENED: "text-soft before:border-soft",
  NEEDS_REVIEW: "text-risk before:border-risk before:bg-risk",
  READY_TO_REGISTER: "text-green before:border-green",
  DECLINED: "text-decline before:border-decline before:bg-decline",
  REGISTERED: "text-green before:border-green before:bg-green",
  REGISTRY_REVIEW: "text-risk before:border-risk before:bg-amber",
  ALREADY_FINANCED: "text-decline before:border-decline before:bg-decline",
};

const LABEL: Record<StatusKey, string> = {
  UNSCREENED: "Unscreened",
  NEEDS_REVIEW: "Needs review",
  READY_TO_REGISTER: "Ready to register",
  DECLINED: "Declined",
  REGISTERED: "Registered",
  REGISTRY_REVIEW: "Registry review",
  ALREADY_FINANCED: "Already financed",
};

export function StatusPill({ status }: { status: StatusKey }) {
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap text-[11.5px] font-semibold before:mr-1.5 before:inline-block before:h-[6px] before:w-[6px] before:rounded-full before:border before:content-[''] ${STYLE[status] ?? "text-soft"}`}
    >
      {LABEL[status] ?? status}
    </span>
  );
}
