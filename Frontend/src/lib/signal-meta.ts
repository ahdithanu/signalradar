import type { SignalType, Status } from "@/types/dashboard";

/**
 * One colour per signal type and per status, shared by the badges, the status
 * picker and the analytics charts so a type reads the same everywhere.
 * Chart colours are the 500 shade of the Tailwind palette each badge uses.
 */
export const SIGNAL_META: Record<SignalType, { label: string; chartColor: string }> = {
  funding: { label: "Funding", chartColor: "#10b981" }, // emerald-500
  hiring: { label: "Hiring", chartColor: "#3b82f6" }, // blue-500
  growth: { label: "Growth", chartColor: "#f59e0b" }, // amber-500
  product_launch: { label: "Product Launch", chartColor: "#a855f7" }, // purple-500
  positioning_shift: { label: "Positioning Shift", chartColor: "#f43f5e" }, // rose-500
  partnership: { label: "Partnership", chartColor: "#06b6d4" }, // cyan-500
};

export const SIGNAL_TYPE_ORDER: SignalType[] = [
  "funding",
  "hiring",
  "growth",
  "product_launch",
  "positioning_shift",
  "partnership",
];

export const STATUS_ORDER: Status[] = ["New", "Reviewing", "Ready for Outreach", "Dismissed"];

export const STATUS_COLOR: Record<Status, string> = {
  New: "#3b82f6", // blue-500
  Reviewing: "#f59e0b", // amber-500
  "Ready for Outreach": "#10b981", // emerald-500
  Dismissed: "#94a3b8", // slate-400
};

/**
 * Collapse repeated signal types into one entry with a count, in the order
 * each type first appears. Two hiring signals become `{ hiring, 2 }`, so a
 * row shows one "Hiring ×2" badge instead of two identical ones.
 */
export function countSignalTypes(signals: { type: SignalType }[]): { type: SignalType; count: number }[] {
  const counts = new Map<SignalType, number>();
  for (const s of signals) counts.set(s.type, (counts.get(s.type) ?? 0) + 1);
  return Array.from(counts, ([type, count]) => ({ type, count }));
}
