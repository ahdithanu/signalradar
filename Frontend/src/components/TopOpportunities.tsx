import { type Company } from "@/types/dashboard";
import { countSignalTypes } from "@/lib/signal-meta";
import ScoreBadge from "./ScoreBadge";
import SignalBadge from "./SignalBadge";

interface TopOpportunitiesProps {
  companies: Company[];
  onCompanyClick: (companyId: string) => void;
}

const TopOpportunities = ({ companies, onCompanyClick }: TopOpportunitiesProps) => {
  const top = [...companies].sort((a, b) => b.opportunityScore - a.opportunityScore).slice(0, 3);

  return (
    <section className="px-4 md:px-6 pt-6 pb-8">
      <h2 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-3">Top Opportunities</h2>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
        {top.map((c) => (
          <OpportunityCard key={c.id} company={c} onClick={() => onCompanyClick(c.id)} />
        ))}
      </div>
    </section>
  );
};

// flex-col keeps content top-aligned: a <button> centres its content by
// default, which put card titles at different heights.
const OpportunityCard = ({ company: c, onClick }: { company: Company; onClick: () => void }) => (
  <button
    onClick={onClick}
    className="bg-card border rounded-lg p-4 text-left hover:bg-surface-hover transition-colors cursor-pointer w-full h-full flex flex-col items-stretch justify-start"
  >
    <div className="flex items-start justify-between gap-3 mb-3">
      <div className="min-w-0">
        <h3 className="text-sm font-semibold text-foreground truncate">{c.name}</h3>
        <p className="text-xs text-muted-foreground mt-0.5">
          {[c.industry, c.employeeCount != null ? `${c.employeeCount} employees` : null].filter(Boolean).join(" · ") || "No company details yet"}
        </p>
      </div>
      <ScoreBadge score={c.opportunityScore} />
    </div>
    <div className="flex flex-wrap gap-1">
      {countSignalTypes(c.signals).map(({ type, count }) => (
        <SignalBadge key={type} type={type} count={count} />
      ))}
    </div>
    {c.whyNow && <p className="text-xs text-muted-foreground mt-3 line-clamp-2">{c.whyNow}</p>}
  </button>
);

export default TopOpportunities;
