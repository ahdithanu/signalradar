import { useState, useMemo } from "react";
import { type Company, type SignalType, type Status } from "@/types/dashboard";
import ScoreBadge from "./ScoreBadge";
import SignalBadge from "./SignalBadge";
import { ArrowUpDown, Download, FileText, Filter, Search, X } from "lucide-react";
import StatusSelect from "./StatusSelect";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { format } from "date-fns";
import { cn } from "@/lib/utils";
import { toast } from "@/hooks/use-toast";
import { useIsMobile } from "@/hooks/use-mobile";
import { countSignalTypes } from "@/lib/signal-meta";

// One look for every toolbar and filter control: same height, radius, fill.
const CONTROL = "h-8 text-xs border border-input rounded-md bg-card text-foreground focus:outline-none focus:ring-1 focus:ring-ring";
const TOOLBAR_BUTTON = "h-8 shrink-0 whitespace-nowrap inline-flex items-center gap-1.5 text-xs font-medium px-3 rounded-md border transition-colors";

interface DashboardTableProps {
  companies: Company[];
  onCompanyClick: (companyId: string) => void;
  /** Accounts whose status change is still being saved. */
  savingStatusIds: Set<string>;
  onStatusChange: (companyId: string, status: Status) => void;
}

const DashboardTable = ({ companies, onCompanyClick, savingStatusIds, onStatusChange }: DashboardTableProps) => {
  const [sortAsc, setSortAsc] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [selectedIndustry, setSelectedIndustry] = useState<string>("");
  const [selectedSignal, setSelectedSignal] = useState<string>("");
  const [selectedFunding, setSelectedFunding] = useState<string>("");
  const [minScore, setMinScore] = useState(0);
  const [employeeRange, setEmployeeRange] = useState<string>("");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState<Date | undefined>(undefined);
  const [dateTo, setDateTo] = useState<Date | undefined>(undefined);
  // Phones get a stacked list: the 9-column table hides the score off-screen.
  const isMobile = useIsMobile();

  const industries = useMemo(() => [...new Set(companies.map(c => c.industry).filter((v): v is string => !!v))], [companies]);
  const signalTypes = useMemo(() => [...new Set(companies.flatMap(c => c.signals.map(s => s.type)))] as SignalType[], [companies]);
  const fundingStages = useMemo(() => [...new Set(companies.map(c => c.fundingStage).filter((v): v is string => !!v))], [companies]);

  const filtered = useMemo(() => {
    let data = [...companies];
    if (search) data = data.filter(c => c.name.toLowerCase().includes(search.toLowerCase()));
    if (selectedIndustry) data = data.filter(c => c.industry === selectedIndustry);
    if (selectedSignal) data = data.filter(c => c.signals.some(s => s.type === selectedSignal));
    if (selectedFunding) data = data.filter(c => c.fundingStage === selectedFunding);
    if (minScore > 0) data = data.filter(c => c.opportunityScore >= minScore);
    if (employeeRange) {
      const [min, max] = employeeRange.split("-").map(Number);
      data = data.filter(c => c.employeeCount != null && c.employeeCount >= min && (!max || c.employeeCount <= max));
    }
    if (dateFrom || dateTo) {
      data = data.filter(c => {
        const hasSignalInRange = c.signals.some(s => {
          const signalDate = new Date(s.date);
          if (dateFrom && signalDate < dateFrom) return false;
          if (dateTo && signalDate > dateTo) return false;
          return true;
        });
        return hasSignalInRange;
      });
    }
    data.sort((a, b) => sortAsc ? a.opportunityScore - b.opportunityScore : b.opportunityScore - a.opportunityScore);
    return data;
  }, [companies, selectedIndustry, selectedSignal, selectedFunding, minScore, employeeRange, sortAsc, search, dateFrom, dateTo]);

  const hasFilters = selectedIndustry || selectedSignal || selectedFunding || minScore > 0 || employeeRange || dateFrom || dateTo;

  const toggleSelect = (id: string) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAll = () => {
    if (selectedIds.size === filtered.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(filtered.map(c => c.id)));
    }
  };

  const getExportData = () => {
    const data = selectedIds.size > 0 ? filtered.filter(c => selectedIds.has(c.id)) : filtered;
    return data;
  };

  const exportCSV = () => {
    const toExport = getExportData();
    if (!toExport.length) return;
    const headers = ["Company", "Industry", "Employees", "Funding Stage", "Score", "Status", "Signals", "Why Now", "Buyer Persona", "Outreach Angle"];
    const rows = toExport.map(c => [
      c.name, c.industry, c.employeeCount, c.fundingStage,
      c.opportunityScore,
      c.status,
      c.signals.map(s => s.description).join("; "),
      c.whyNow,
      c.recommendedBuyerPersona.join("; "),
      c.suggestedOutreachAngle,
    ]);
    // RFC 4180: quote every field, double embedded quotes, blank for null.
    const cell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const csv = [headers, ...rows].map(r => r.map(cell).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "signal-radar-export.csv";
    a.click();
    URL.revokeObjectURL(url);
    
    toast({
      title: "CSV Exported",
      description: `Successfully exported ${toExport.length} ${toExport.length === 1 ? 'company' : 'companies'} to CSV`,
    });
  };

  const exportPDF = async () => {
    const toExport = getExportData();
    if (!toExport.length) return;
    // Loaded on demand: jsPDF is ~400 kB and only needed for this button.
    const [{ default: jsPDF }, { default: autoTable }] = await Promise.all([
      import("jspdf"),
      import("jspdf-autotable"),
    ]);
    const doc = new jsPDF({ orientation: "landscape" });
    doc.setFontSize(16);
    doc.text("Signal Radar — Export Report", 14, 18);
    doc.setFontSize(9);
    doc.text(`Generated ${new Date().toLocaleDateString()} · ${toExport.length} companies`, 14, 25);

    autoTable(doc, {
      startY: 30,
      head: [["Company", "Industry", "Emp.", "Stage", "Score", "Status", "Why Now"]],
      body: toExport.map(c => {
        const whyNow = c.whyNow ?? "";
        return [
          c.name, c.industry ?? "", c.employeeCount ?? "", c.fundingStage ?? "",
          c.opportunityScore,
          c.status,
          whyNow.slice(0, 80) + (whyNow.length > 80 ? "…" : ""),
        ];
      }),
      styles: { fontSize: 7, cellPadding: 2 },
      headStyles: { fillColor: [30, 30, 30] },
    });

    doc.save("signal-radar-export.pdf");
    
    toast({
      title: "PDF Exported",
      description: `Successfully exported ${toExport.length} ${toExport.length === 1 ? 'company' : 'companies'} to PDF`,
    });
  };

  const clearFilters = () => {
    setSelectedIndustry("");
    setSelectedSignal("");
    setSelectedFunding("");
    setMinScore(0);
    setEmployeeRange("");
    setDateFrom(undefined);
    setDateTo(undefined);
  };

  return (
    <section className="px-4 md:px-6 pb-8">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between mb-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <h2 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider whitespace-nowrap">Opportunities Dashboard</h2>
          <div className="relative">
            <Search size={12} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search companies..."
              aria-label="Search companies"
              className={`${CONTROL} pl-7 pr-2 w-full sm:w-56`}
            />
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setFiltersOpen(!filtersOpen)}
            aria-expanded={filtersOpen}
            className={`${TOOLBAR_BUTTON} ${filtersOpen ? "bg-primary text-primary-foreground border-primary" : "bg-card text-foreground border-border hover:bg-surface-hover"}`}
          >
            <Filter size={12} />
            Filters
            {hasFilters && <span className="w-1.5 h-1.5 rounded-full bg-success" />}
          </button>
          <button
            onClick={exportCSV}
            className={`${TOOLBAR_BUTTON} bg-card text-foreground border-border hover:bg-surface-hover`}
            title={selectedIds.size > 0 ? `Export ${selectedIds.size} selected` : "Export all filtered"}
          >
            <Download size={12} />
            CSV {selectedIds.size > 0 ? `(${selectedIds.size})` : `(${filtered.length})`}
          </button>
          <button
            onClick={exportPDF}
            className={`${TOOLBAR_BUTTON} bg-card text-foreground border-border hover:bg-surface-hover`}
            title={selectedIds.size > 0 ? `Export ${selectedIds.size} selected` : "Export all filtered"}
          >
            <FileText size={12} />
            PDF {selectedIds.size > 0 ? `(${selectedIds.size})` : `(${filtered.length})`}
          </button>
        </div>
      </div>

      {filtersOpen && (
        <div className="bg-card border rounded-lg p-3 mb-3 grid grid-cols-2 sm:flex sm:flex-wrap sm:items-end gap-3">
          <FilterSelect label="Industry" value={selectedIndustry} onChange={setSelectedIndustry} options={industries} />
          <FilterSelect label="Signal Type" value={selectedSignal} onChange={setSelectedSignal} options={signalTypes.map(s => s)} displayMap={{ funding: "Funding", hiring: "Hiring", growth: "Growth", product_launch: "Product Launch", positioning_shift: "Positioning Shift", partnership: "Partnership" }} />
          <FilterSelect label="Funding Stage" value={selectedFunding} onChange={setSelectedFunding} options={fundingStages} />
          <FilterSelect label="Employees" value={employeeRange} onChange={setEmployeeRange} options={["1-50", "51-100", "101-200", "201-500"]} />
          <div>
            <label className="block text-xs text-muted-foreground mb-1">Min Score</label>
            <input
              type="number"
              value={minScore || ""}
              onChange={e => setMinScore(Number(e.target.value))}
              placeholder="0"
              className={`${CONTROL} w-full sm:w-20 px-2`}
            />
          </div>
          <DatePicker label="From" date={dateFrom} onSelect={setDateFrom} />
          <DatePicker label="To" date={dateTo} onSelect={setDateTo} />
          {hasFilters && (
            <button onClick={clearFilters} className="h-8 text-xs text-muted-foreground hover:text-foreground inline-flex items-center gap-1">
              <X size={12} /> Clear
            </button>
          )}
        </div>
      )}

      {isMobile ? (
        <MobileAccountList
          companies={filtered}
          selectedIds={selectedIds}
          onToggleSelect={toggleSelect}
          onCompanyClick={onCompanyClick}
          savingStatusIds={savingStatusIds}
          onStatusChange={onStatusChange}
        />
      ) : (
      <div className="bg-card border rounded-lg overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/50">
                <th className="w-8 px-3 py-2">
                  <input type="checkbox" aria-label="Select all" checked={selectedIds.size === filtered.length && filtered.length > 0} onChange={toggleAll} className="rounded" />
                </th>
                <th className="text-left px-3 py-2 text-xs font-medium text-muted-foreground">Company</th>
                <th className="text-left px-3 py-2 text-xs font-medium text-muted-foreground">Industry</th>
                <th className="text-right px-3 py-2 text-xs font-medium text-muted-foreground w-20">Emp.</th>
                <th className="text-right px-3 py-2 text-xs font-medium text-muted-foreground cursor-pointer select-none w-24" onClick={() => setSortAsc(!sortAsc)}>
                  <span className="inline-flex items-center gap-1">Score <ArrowUpDown size={10} aria-hidden="true" /></span>
                </th>
                <th className="text-left px-3 py-2 text-xs font-medium text-muted-foreground">Signals</th>
                <th className="text-left px-3 py-2 text-xs font-medium text-muted-foreground">Why Now</th>
                <th className="text-left px-3 py-2 text-xs font-medium text-muted-foreground">Buyer</th>
                <th className="text-left px-3 py-2 text-xs font-medium text-muted-foreground w-24">Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(c => (
                <tr key={c.id} onClick={() => onCompanyClick(c.id)} className="border-b last:border-0 hover:bg-surface-hover cursor-pointer transition-colors">
                  <td className="px-3 py-3" onClick={e => e.stopPropagation()}>
                    <input type="checkbox" aria-label={`Select ${c.name}`} checked={selectedIds.has(c.id)} onChange={() => toggleSelect(c.id)} className="rounded" />
                  </td>
                  <td className="px-3 py-3 font-medium text-foreground whitespace-nowrap">{c.name}</td>
                  <td className="px-3 py-3 text-muted-foreground whitespace-nowrap">{c.industry ?? "—"}</td>
                  <td className="px-3 py-3 font-mono tabular-nums text-xs text-muted-foreground text-right">{c.employeeCount ?? "—"}</td>
                  <td className="px-3 py-3 text-right"><ScoreBadge score={c.opportunityScore} /></td>
                  <td className="px-3 py-3">
                    {/* One line per row keeps row heights even; narrow screens scroll the table sideways. */}
                    <SignalBadges signals={c.signals} nowrap />
                  </td>
                  <td className="px-3 py-3 text-xs text-muted-foreground max-w-[200px] xl:max-w-[280px] truncate">{c.whyNow ?? "—"}</td>
                  <td className="px-3 py-3 text-xs text-muted-foreground whitespace-nowrap">{c.recommendedBuyerPersona[0] ?? "—"}</td>
                  <td className="px-3 py-3" onClick={e => e.stopPropagation()}>
                    <StatusSelect
                      status={c.status}
                      saving={savingStatusIds.has(c.id)}
                      onChange={(s) => onStatusChange(c.id, s)}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {filtered.length === 0 && <EmptyResult />}
      </div>
      )}
    </section>
  );
};

const EmptyResult = () => (
  <p className="px-4 py-8 text-center text-xs text-muted-foreground">No accounts match these filters.</p>
);

/** One badge per signal type, with a count when a type repeats. */
const SignalBadges = ({ signals, nowrap = false }: { signals: Company["signals"]; nowrap?: boolean }) => (
  <div className={`flex gap-1 ${nowrap ? "flex-nowrap" : "flex-wrap"}`}>
    {countSignalTypes(signals).map(({ type, count }) => (
      <SignalBadge key={type} type={type} count={count} />
    ))}
  </div>
);

interface MobileAccountListProps {
  companies: Company[];
  selectedIds: Set<string>;
  onToggleSelect: (id: string) => void;
  onCompanyClick: (companyId: string) => void;
  savingStatusIds: Set<string>;
  onStatusChange: (companyId: string, status: Status) => void;
}

/** Phone layout: score, signals and status stay visible without sideways scrolling. */
const MobileAccountList = ({ companies, selectedIds, onToggleSelect, onCompanyClick, savingStatusIds, onStatusChange }: MobileAccountListProps) => (
  <div className="bg-card border rounded-lg">
    {companies.length === 0 ? <EmptyResult /> : (
      <ul className="divide-y">
        {companies.map(c => (
          <li key={c.id} className="flex items-start gap-3 p-3">
            <input
              type="checkbox"
              aria-label={`Select ${c.name}`}
              checked={selectedIds.has(c.id)}
              onChange={() => onToggleSelect(c.id)}
              className="rounded mt-1"
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-start justify-between gap-3">
                <button onClick={() => onCompanyClick(c.id)} className="min-w-0 text-left">
                  <span className="block text-sm font-medium text-foreground truncate">{c.name}</span>
                  <span className="block text-xs text-muted-foreground truncate">
                    {[c.industry, c.employeeCount != null ? `${c.employeeCount} employees` : null].filter(Boolean).join(" · ") || "No company details yet"}
                  </span>
                </button>
                <ScoreBadge score={c.opportunityScore} />
              </div>
              <div className="flex items-center justify-between gap-3 mt-2">
                <SignalBadges signals={c.signals} />
                <StatusSelect
                  status={c.status}
                  saving={savingStatusIds.has(c.id)}
                  onChange={(s) => onStatusChange(c.id, s)}
                />
              </div>
            </div>
          </li>
        ))}
      </ul>
    )}
  </div>
);


const FilterSelect = ({ label, value, onChange, options, displayMap }: { label: string; value: string; onChange: (v: string) => void; options: string[]; displayMap?: Record<string, string> }) => (
  <div>
    <label className="block text-xs text-muted-foreground mb-1">{label}</label>
    <select value={value} onChange={e => onChange(e.target.value)} className={`${CONTROL} px-2 w-full sm:w-auto sm:min-w-[120px]`}>
      <option value="">All</option>
      {options.map(o => <option key={o} value={o}>{displayMap?.[o] || o}</option>)}
    </select>
  </div>
);

const DatePicker = ({ label, date, onSelect }: { label: string; date: Date | undefined; onSelect: (date: Date | undefined) => void }) => (
  <div>
    <label className="block text-xs text-muted-foreground mb-1">{label}</label>
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          className={cn(
            CONTROL,
            "w-full sm:w-[120px] justify-start text-left font-normal px-2 py-0 hover:bg-surface-hover",
            !date && "text-muted-foreground"
          )}
        >
          {date ? format(date, "PP") : <span>Pick date</span>}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="single"
          selected={date}
          onSelect={onSelect}
          initialFocus
          className={cn("p-3 pointer-events-auto")}
        />
      </PopoverContent>
    </Popover>
  </div>
);

export default DashboardTable;
