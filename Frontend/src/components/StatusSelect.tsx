import { useState } from "react";
import type { Status } from "@/types/dashboard";

const allStatuses: Status[] = ["New", "Reviewing", "Ready for Outreach", "Dismissed"];

const styles: Record<Status, string> = {
  "New": "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/40 dark:text-blue-300 dark:border-blue-900",
  "Reviewing": "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-900",
  "Ready for Outreach": "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-900",
  "Dismissed": "bg-muted text-muted-foreground border-border",
};

interface StatusSelectProps {
  status: Status;
  onChange: (status: Status) => void;
  /** A change is being saved — show the control as busy and lock it. */
  saving?: boolean;
}

const StatusSelect = ({ status, onChange, saving = false }: StatusSelectProps) => {
  const [open, setOpen] = useState(false);

  return (
    <div className="relative">
      <button
        disabled={saving}
        aria-busy={saving}
        title={saving ? "Saving…" : undefined}
        onClick={(e) => { e.stopPropagation(); setOpen(!open); }}
        className={`whitespace-nowrap text-xs font-medium px-1.5 py-0.5 rounded border transition-opacity ${saving ? "opacity-60 cursor-wait" : "cursor-pointer hover:opacity-80"} ${styles[status]}`}
      >
        {status}
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-30" onClick={(e) => { e.stopPropagation(); setOpen(false); }} />
          <div className="absolute right-0 top-full mt-1 bg-card border rounded-md shadow-md z-40 min-w-[160px] py-1">
            {allStatuses.map(s => (
              <button
                key={s}
                onClick={(e) => { e.stopPropagation(); onChange(s); setOpen(false); }}
                className={`w-full whitespace-nowrap text-left px-3 py-1.5 text-xs hover:bg-surface-hover transition-colors ${s === status ? "font-semibold" : ""}`}
              >
                <span className={`inline-block w-2 h-2 rounded-full mr-2 ${s === "New" ? "bg-blue-500" : s === "Reviewing" ? "bg-amber-500" : s === "Ready for Outreach" ? "bg-emerald-500" : "bg-muted-foreground"}`} />
                {s}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
};

export default StatusSelect;
