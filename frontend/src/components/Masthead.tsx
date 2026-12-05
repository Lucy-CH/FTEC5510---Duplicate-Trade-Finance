import { useLocation, useNavigate } from "react-router-dom";

type View = "review" | "register" | "evaluate";

interface Props {
  llmConfigured: boolean;
}

const TABS: { key: View; label: string; path: string }[] = [
  { key: "review", label: "Invoice review", path: "/applications" },
  { key: "register", label: "Live register", path: "/register" },
  { key: "evaluate", label: "Evaluation", path: "/evaluate" },
];

function viewFromPath(pathname: string): View {
  if (pathname.startsWith("/register")) return "register";
  if (pathname.startsWith("/evaluate")) return "evaluate";
  return "review";
}

export function Masthead({ llmConfigured }: Props) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const view = viewFromPath(pathname);

  return (
    <header className="flex h-[57px] shrink-0 items-center gap-5 bg-mast px-5 text-white lg:px-10">
      <div className="flex items-center gap-3">
        <span className="relative block h-[22px] w-[22px] border-2 border-[#B6C9DC] border-r-0">
          <span className="absolute left-1 top-1 h-[2px] w-[17px] -skew-x-[25deg] bg-[#B6C9DC]" />
          <span className="absolute left-1 top-[9px] h-[2px] w-[11px] -skew-x-[25deg] bg-[#B6C9DC]" />
        </span>
        <span className="text-[17px] font-semibold tracking-[0.02em]">Duplicate Financing</span>
      </div>
      <span className="hidden border-l border-[#52677C] pl-5 text-[13px] text-[#D8E1EB] md:inline">
        Trade-finance registry screening
      </span>

      <nav className="ml-auto flex items-center gap-1" aria-label="Primary">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            type="button"
            aria-current={view === tab.key ? "page" : undefined}
            onClick={() => navigate(tab.path)}
            className={`h-8 rounded-[3px] px-3 text-[12.5px] font-semibold transition-colors ${
              view === tab.key
                ? "bg-white/10 text-white"
                : "text-[#C9D5E2] hover:bg-white/5 hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
        <span
          className={`ml-2 hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10.5px] font-semibold uppercase tracking-[0.06em] sm:flex ${
            llmConfigured
              ? "border-[#7FA892] text-[#D6EBDD]"
              : "border-[#A47025] text-[#F3DDB6]"
          }`}
          title={llmConfigured ? "Tool-calling LLM agent configured" : "LLM_API_KEY not configured"}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${llmConfigured ? "bg-[#9AD1B1]" : "bg-[#E0A84C]"}`} />
          {llmConfigured ? "LLM live" : "Baseline only"}
        </span>
      </nav>
    </header>
  );
}
