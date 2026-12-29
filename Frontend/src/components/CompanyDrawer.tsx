import { type Company, type Status } from "@/types/dashboard";
import StatusSelect from "./StatusSelect";
import SignalBadge from "./SignalBadge";
import { X, Globe, Users, ChevronDown, ChevronUp, Brain, Send, Loader2 } from "lucide-react";
import { useState } from "react";
import { format } from "date-fns";
import { Textarea } from "./ui/textarea";
import { useAccountNotes } from "@/hooks/useAccountNotes";
import { NOTE_MAX_LENGTH, type AccountNote } from "@/types/notes";

interface CompanyDrawerProps {
  companyId: string | null;
  companies: Company[];
  /** This account's status change is still being saved. */
  statusSaving: boolean;
  onStatusChange: (companyId: string, status: Status) => void;
  onClose: () => void;
}

const CompanyDrawer = ({ companyId, companies, statusSaving, onStatusChange, onClose }: CompanyDrawerProps) => {
  const [intelOpen, setIntelOpen] = useState(false);
  const [noteInput, setNoteInput] = useState("");
  const company = companies.find(c => c.id === companyId);
  const { notes, addNote, isAdding } = useAccountNotes(companyId, company?.name ?? "this account");
  const canAddNote = noteInput.trim().length > 0 && !isAdding;

  const submitNote = () => {
    if (!canAddNote) return;
    // Clear the box only once the server has the note; on failure it stays.
    addNote(noteInput, { onSuccess: () => setNoteInput("") });
  };

  if (!company) return null;

  return (
    <>
      <div className="fixed inset-0 bg-foreground/10 z-40" onClick={onClose} />
      <div role="dialog" aria-modal="true" aria-label={company.name} className="fixed right-0 top-0 h-full w-full max-w-[420px] bg-card border-l z-50 overflow-y-auto animate-slide-in-right motion-reduce:animate-none">
        <div className="sticky top-0 bg-card border-b px-4 py-3 flex items-center justify-between z-10">
          <h2 className="text-sm font-semibold text-foreground">{company.name}</h2>
          <div className="flex items-center gap-2">
            <StatusSelect status={company.status} saving={statusSaving} onChange={(s) => onStatusChange(company.id, s)} />
            <button onClick={onClose} aria-label="Close" className="p-1 hover:bg-surface-hover rounded transition-colors">
              <X size={16} className="text-muted-foreground" />
            </button>
          </div>
        </div>

        <div className="p-4 space-y-6">
          {/* Overview */}
          <Section title="Company Overview">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2 text-xs">
              <InfoRow icon={<Globe size={12} />} label="Website" value={company.website} />
              <InfoRow label="Industry" value={company.industry} />
              <InfoRow icon={<Users size={12} />} label="Employees" value={company.employeeCount != null ? String(company.employeeCount) : null} />
              <InfoRow label="Funding" value={company.fundingStage} />
            </div>
          </Section>

          {/* Score */}
          <Section title="Opportunity Score">
            {/* The drawer's key figure: large, full-strength, tabular. */}
            <div className="flex items-center gap-4">
              <span className="font-mono tabular-nums text-3xl font-semibold text-foreground leading-none">
                {company.opportunityScore}
              </span>
              <p className="text-xs text-muted-foreground">
                Sum of each signal's weight, reduced as the signal ages. A ranking, not a
                probability; see the breakdown below.
              </p>
            </div>
          </Section>

          {/* Signals */}
          <Section title="Signal Breakdown">
            <div className="space-y-2">
              {company.signals.map((s, i) => (
                <div key={i} className="flex items-start justify-between border rounded p-2.5">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <SignalBadge type={s.type} />
                      <span className="text-xs text-muted-foreground font-mono">{s.daysAgo}d ago</span>
                    </div>
                    <p className="text-xs text-foreground">{s.description}</p>
                    {s.interpretation && <p className="text-xs text-muted-foreground mt-0.5">{s.interpretation}</p>}
                  </div>
                  <span className="text-xs font-mono tabular-nums font-semibold text-success ml-2">+{s.scoreContribution}</span>
                </div>
              ))}
              <div className="flex justify-between items-center pt-2 border-t">
                <span className="text-xs font-medium text-muted-foreground">Total Score</span>
                <span className="font-mono tabular-nums text-sm font-semibold text-foreground">{company.opportunityScore}</span>
              </div>
            </div>
          </Section>

          {/* Why Now */}
          <Section title="Why Now">
            <p className="text-xs text-foreground leading-relaxed">{company.whyNow || <span className="text-muted-foreground italic">No summary yet — see the signal breakdown above.</span>}</p>
          </Section>

          {/* Outreach */}
          <Section title="Suggested Outreach Strategy">
            {company.recommendedBuyerPersona.length === 0 && !company.suggestedOutreachAngle ? (
              <p className="text-xs text-muted-foreground italic">No outreach guidance for this account yet.</p>
            ) : (
              <>
                {company.recommendedBuyerPersona.length > 0 && (
                  <div className="mb-2">
                    <span className="text-xs text-muted-foreground">Recommended Buyer Personas</span>
                    <div className="flex flex-wrap gap-1 mt-1">
                      {company.recommendedBuyerPersona.map((p, i) => (
                        <span key={i} className="text-xs bg-muted text-foreground px-2 py-0.5 rounded">{p}</span>
                      ))}
                    </div>
                  </div>
                )}
                {company.suggestedOutreachAngle && (
                  <div>
                    <span className="text-xs text-muted-foreground">Outreach Angle</span>
                    <p className="text-xs text-foreground mt-0.5">{company.suggestedOutreachAngle}</p>
                  </div>
                )}
              </>
            )}
          </Section>

          {/* Notes */}
          <Section title="Notes & Comments">
            <NoteList query={notes} />
            <div className="flex gap-2">
              <Textarea
                value={noteInput}
                onChange={(e) => setNoteInput(e.target.value)}
                readOnly={isAdding}
                maxLength={NOTE_MAX_LENGTH}
                aria-label="New note"
                placeholder="Add a note..."
                className="min-h-[60px] text-xs resize-none"
              />
              <button
                onClick={submitNote}
                disabled={!canAddNote}
                aria-busy={isAdding}
                aria-label="Add note"
                title={isAdding ? "Saving…" : undefined}
                className="self-end p-2 rounded bg-primary text-primary-foreground hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isAdding ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
              </button>
            </div>
          </Section>

          {/* Strategic Intelligence — only for accounts that have it */}
          {company.strategicIntelligence && (
          <div className="border rounded-md overflow-hidden">
            <button
              onClick={() => setIntelOpen(!intelOpen)}
              className="w-full flex items-center justify-between px-3 py-2.5 bg-intelligence-bg hover:opacity-90 transition-opacity"
            >
              <div className="flex items-center gap-2">
                <Brain size={14} className="text-intelligence" />
                <span className="text-xs font-semibold text-intelligence">Strategic Intelligence</span>
              </div>
              {intelOpen ? <ChevronUp size={14} className="text-intelligence" /> : <ChevronDown size={14} className="text-intelligence" />}
            </button>
            {intelOpen && (
              <div className="bg-intelligence-bg p-3 border-t border-intelligence/10 space-y-2">
                <IntelRow label="Strategic Theme" value={company.strategicIntelligence.strategicTheme} />
                <IntelRow label="Management Tone" value={company.strategicIntelligence.managementTone} />
                <IntelRow label="Commercial Pressure" value={company.strategicIntelligence.commercialPressureScore} />
                <IntelRow label="Narrative Shift" value={company.strategicIntelligence.narrativeShift} />
                <IntelRow label="GTM Relevance" value={company.strategicIntelligence.suggestedGTMRelevance} />
              </div>
            )}
          </div>
          )}
        </div>
      </div>
    </>
  );
};

type NotesQuery = ReturnType<typeof useAccountNotes>["notes"];

const NoteList = ({ query }: { query: NotesQuery }) => {
  if (query.isPending) {
    return <p className="text-xs text-muted-foreground italic mb-3">Loading notes…</p>;
  }
  if (query.isError) {
    return (
      <div className="flex items-center justify-between gap-2 border border-destructive/30 rounded p-2.5 mb-3">
        <p className="text-xs text-destructive">Couldn't load notes: {query.error.message}</p>
        <button
          onClick={() => void query.refetch()}
          disabled={query.isFetching}
          className="text-xs font-medium underline disabled:opacity-50"
        >
          Retry
        </button>
      </div>
    );
  }
  if (query.data.length === 0) {
    return <p className="text-xs text-muted-foreground italic mb-3">No notes yet.</p>;
  }
  return (
    <ul className="space-y-2 mb-3">
      {query.data.map((note) => (
        <NoteItem key={note.id} note={note} />
      ))}
    </ul>
  );
};

const NoteItem = ({ note }: { note: AccountNote }) => (
  <li className="border rounded p-2.5 bg-muted/30">
    <p className="text-xs text-foreground whitespace-pre-wrap break-words">{note.body}</p>
    <div className="text-[10px] text-muted-foreground mt-1 flex gap-1">
      <span>{note.author?.name ?? "Unknown author"}</span>
      <span aria-hidden="true">·</span>
      <time dateTime={note.createdAt} className="font-mono">{formatNoteTime(note.createdAt)}</time>
    </div>
  </li>
);

/** "Nov 20, 2026, 3:04 PM" in the viewer's time zone; the raw value if unparseable. */
function formatNoteTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : format(date, "PP, p");
}

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <div>
    <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-2">{title}</h3>
    {children}
  </div>
);

const InfoRow = ({ label, value, icon }: { label: string; value: string | null; icon?: React.ReactNode }) => (
  <div className="flex items-center gap-1.5 min-w-0">
    {icon && <span className="text-muted-foreground shrink-0">{icon}</span>}
    <span className="text-muted-foreground shrink-0">{label}:</span>
    <span className="text-foreground font-medium truncate" title={value ?? undefined}>{value || "—"}</span>
  </div>
);

/**
 * First letter upper-case, the rest as stored. CSS `capitalize` title-cased
 * every word, which made whole sentences read like headings.
 */
const sentenceCase = (v: string) => v.charAt(0).toUpperCase() + v.slice(1);

const IntelRow = ({ label, value }: { label: string; value?: string }) =>
  value ? (
    <div>
      <span className="text-xs text-muted-foreground">{label}</span>
      <p className="text-xs text-foreground">{sentenceCase(value)}</p>
    </div>
  ) : null;

export default CompanyDrawer;
