import { useMemo, useState } from "react";
import AppHeader from "@/components/AppHeader";
import { useDashboard } from "@/hooks/useDashboard";
import { TIME_PERIODS, loadPreferences, periodToDays } from "@/lib/preferences";
import type { Company, SignalType } from "@/types/dashboard";
import { SIGNAL_META, SIGNAL_TYPE_ORDER, STATUS_COLOR, STATUS_ORDER } from "@/lib/signal-meta";
import { Loader2, AlertCircle, Inbox } from "lucide-react";
import {
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  Legend,
} from "recharts";

// Single hue for the industry bars: the bars differ by length, not by kind.
const INDUSTRY_BAR_COLOR = "hsl(217, 91%, 53%)"; // --primary
// Theme variables, so grid and axes follow light/dark mode.
const GRID_STROKE = "hsl(var(--border))";
const AXIS_STROKE = "hsl(var(--muted-foreground))";
const TOOLTIP_STYLE = {
  backgroundColor: "hsl(var(--card))",
  color: "hsl(var(--card-foreground))",
  border: "1px solid hsl(var(--border))",
  borderRadius: "6px",
  fontSize: 12,
};

const emptyWeek = (): Record<SignalType, number> => ({
  funding: 0,
  hiring: 0,
  growth: 0,
  product_launch: 0,
  positioning_shift: 0,
  partnership: 0,
});

const NO_COMPANIES: Company[] = [];

// Recharts animates bars in with JavaScript, which ignores the OS setting.
const prefersReducedMotion = () =>
  typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

const Analytics = () => {
  const { data, isLoading, isError, error } = useDashboard();
  const companies = data ?? NO_COMPANIES;

  const animate = !prefersReducedMotion();

  const [periodDays, setPeriodDays] = useState<number>(() =>
    periodToDays(loadPreferences().defaultTimePeriod)
  );

  // Filter companies that have at least one signal within the period
  const cutoffDate = useMemo(() => {
    if (periodDays === Infinity) return new Date(0);
    const d = new Date();
    d.setDate(d.getDate() - periodDays);
    return d;
  }, [periodDays]);

  const filteredCompanies = useMemo(
    () => companies.filter((c) => c.signals.some((s) => new Date(s.date) >= cutoffDate)),
    [companies, cutoffDate]
  );

  const filteredSignals = useMemo(
    () => companies.flatMap((c) => c.signals.filter((s) => new Date(s.date) >= cutoffDate).map((s) => ({ ...s, companyName: c.name }))),
    [companies, cutoffDate]
  );

  // Signals over time (grouped by week)
  const signalsOverTime = useMemo(() => {
    const byWeek = new Map<string, Record<SignalType, number>>();
    filteredSignals.forEach((s) => {
      const d = new Date(s.date);
      const weekStart = new Date(d);
      weekStart.setDate(d.getDate() - d.getDay());
      const key = weekStart.toISOString().slice(0, 10);
      if (!byWeek.has(key)) byWeek.set(key, emptyWeek());
      const counts = byWeek.get(key)!;
      // Unknown types are ignored rather than producing NaN series.
      if (s.type in counts) counts[s.type]++;
    });
    return Array.from(byWeek.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([week, counts]) => ({
        week: new Date(week).toLocaleDateString("en-US", { month: "short", day: "numeric" }),
        ...counts,
      }));
  }, [filteredSignals]);

  // Only types that occur in the window get a series and a legend entry.
  const activeSeries = useMemo(
    () => SIGNAL_TYPE_ORDER.filter((t) => filteredSignals.some((s) => s.type === t)),
    [filteredSignals]
  );

  // Top industries by avg opportunity score
  const industryPerformance = useMemo(() => {
    const byIndustry = new Map<string, { totalScore: number; count: number }>();
    filteredCompanies.forEach((c) => {
      const industry = c.industry ?? "Unclassified";
      const existing = byIndustry.get(industry) || { totalScore: 0, count: 0 };
      existing.totalScore += c.opportunityScore;
      existing.count++;
      byIndustry.set(industry, existing);
    });
    return Array.from(byIndustry.entries())
      .map(([industry, data]) => ({
        industry,
        avgScore: Math.round(data.totalScore / data.count),
        companies: data.count,
      }))
      .sort((a, b) => b.avgScore - a.avgScore);
  }, [filteredCompanies]);

  // Summary stats
  const totalSignals = filteredSignals.length;
  const avgScore = filteredCompanies.length ? Math.round(filteredCompanies.reduce((sum, c) => sum + c.opportunityScore, 0) / filteredCompanies.length) : 0;
  const readyCount = filteredCompanies.filter((c) => c.status === "Ready for Outreach").length;

  if (isLoading) {
    return (
      <div className="min-h-screen bg-background">
        <AppHeader />
        <div className="flex flex-col items-center justify-center py-32 text-muted-foreground">
          <Loader2 size={24} className="animate-spin mb-3" />
          <p className="text-sm">Loading analytics...</p>
        </div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="min-h-screen bg-background">
        <AppHeader />
        <div className="flex flex-col items-center justify-center py-32 text-destructive">
          <AlertCircle size={24} className="mb-3" />
          <p className="text-sm font-medium">Failed to load analytics</p>
          <p className="text-xs text-muted-foreground mt-1">{error?.message || "Unknown error"}</p>
        </div>
      </div>
    );
  }

  if (companies.length === 0) {
    return (
      <div className="min-h-screen bg-background">
        <AppHeader />
        <div className="flex flex-col items-center justify-center py-32 text-muted-foreground">
          <Inbox size={24} className="mb-3" />
          <p className="text-sm font-medium">No accounts found</p>
          <p className="text-xs mt-1">Analytics appear once this workspace has accounts with signals.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />

      {/* Time Period Selector + Summary */}
      <div className="px-4 md:px-6 pt-6 pb-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-center gap-1 bg-secondary rounded-lg p-1 self-start">
          {TIME_PERIODS.map((p) => (
            <button
              key={p.value}
              onClick={() => setPeriodDays(p.days)}
              className={`text-xs px-3 py-1.5 rounded-md transition-colors font-medium ${
                periodDays === p.days
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {p.shortLabel}
            </button>
          ))}
        </div>
        <span className="text-xs text-muted-foreground font-mono">
          {filteredCompanies.length} companies · {totalSignals} signals in window
        </span>
      </div>
      <div className="px-4 md:px-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <StatCard label="Total Signals" value={String(totalSignals)} />
          <StatCard label="Companies Tracked" value={String(companies.length)} />
          <StatCard label="Avg Opp. Score" value={String(avgScore)} />
          <StatCard label="Ready for Outreach" value={String(readyCount)} />
        </div>
      </div>

      {/* Charts */}
      <div className="px-4 md:px-6 pt-6 pb-8 space-y-6">
        {/* Signals Over Time */}
        <ChartCard title="Signals Detected Over Time">
          {/* Weekly counts are discrete, so bars: a smoothed area drew values between weeks that don't exist. */}
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={signalsOverTime}>
              <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} vertical={false} />
              <XAxis dataKey="week" tick={{ fontSize: 11 }} stroke={AXIS_STROKE} />
              <YAxis tick={{ fontSize: 11 }} stroke={AXIS_STROKE} allowDecimals={false} width={32} />
              <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "hsl(var(--muted))", opacity: 0.5 }} />
              {activeSeries.map((type) => (
                <Bar
                  key={type}
                  dataKey={type}
                  name={SIGNAL_META[type].label}
                  stackId="signals"
                  fill={SIGNAL_META[type].chartColor}
                  maxBarSize={48}
                  isAnimationActive={animate}
                />
              ))}
              <Legend wrapperStyle={{ fontSize: 11 }} iconType="square" iconSize={8} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Accounts by status. Statuses are current state only (no history is
              stored), so this is a breakdown, not a conversion funnel. */}
          <ChartCard title="Accounts by Status">
            <StatusBreakdown companies={filteredCompanies} />
          </ChartCard>

          {/* Top Industries */}
          {/* Scores are an unbounded sum of signal weights, so the axis follows the data. */}
          <ChartCard title="Average Score by Industry">
            <ResponsiveContainer width="100%" height={Math.max(160, industryPerformance.length * 36 + 40)}>
              <BarChart data={industryPerformance} layout="vertical" margin={{ left: 0, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11 }} stroke={AXIS_STROKE} domain={[0, "auto"]} />
                <YAxis type="category" dataKey="industry" tick={IndustryTick} stroke={AXIS_STROKE} width={120} interval={0} />
                <Tooltip
                  contentStyle={TOOLTIP_STYLE}
                  cursor={{ fill: "hsl(var(--muted))", opacity: 0.5 }}
                  formatter={(value: number, _name, item) => [
                    `${value} pts · ${item.payload.companies} ${item.payload.companies === 1 ? "account" : "accounts"}`,
                    "Avg score",
                  ]}
                />
                <Bar dataKey="avgScore" name="Avg score" fill={INDUSTRY_BAR_COLOR} radius={[0, 4, 4, 0]} maxBarSize={20} isAnimationActive={animate} />
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>
        </div>
      </div>
    </div>
  );
};

/** Single-line axis label; recharts' default tick wrapped "Healthcare Tech". */
const IndustryTick = ({ x, y, payload }: { x?: number; y?: number; payload?: { value: string } }) => (
  <text x={x} y={y} dy={4} textAnchor="end" fontSize={11} fill={AXIS_STROKE}>
    {payload?.value}
  </text>
);

const StatusBreakdown = ({ companies }: { companies: Company[] }) => {
  const total = companies.length;
  return (
    <div>
      <ul className="space-y-4">
        {STATUS_ORDER.map((status) => {
          const count = companies.filter((c) => c.status === status).length;
          const pct = total ? Math.round((count / total) * 100) : 0;
          return (
            <li key={status}>
              <div className="flex items-baseline justify-between gap-3 mb-1.5">
                <span className="text-xs font-medium text-foreground">{status}</span>
                <span className="text-xs font-mono tabular-nums text-muted-foreground">
                  <span className="text-sm font-semibold text-foreground">{count}</span>
                  <span className="inline-block w-12 text-right">{pct}%</span>
                </span>
              </div>
              <div className="h-2 rounded-sm bg-secondary overflow-hidden">
                <div className="h-full rounded-sm" style={{ width: `${pct}%`, backgroundColor: STATUS_COLOR[status] }} />
              </div>
            </li>
          );
        })}
      </ul>
      <p className="text-xs text-muted-foreground mt-6">
        Current status of the {total} {total === 1 ? "account" : "accounts"} with signals in this window.
        Status history isn't stored yet, so stage-to-stage conversion can't be measured.
      </p>
    </div>
  );
};

const StatCard = ({ label, value }: { label: string; value: string }) => (
  <div className="bg-card border rounded-lg p-4">
    <p className="text-xs text-muted-foreground">{label}</p>
    <p className="text-2xl font-semibold font-mono tabular-nums text-foreground mt-1">{value}</p>
  </div>
);

const ChartCard = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <div className="bg-card border rounded-lg p-4">
    <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-4">{title}</h3>
    {children}
  </div>
);

export default Analytics;
