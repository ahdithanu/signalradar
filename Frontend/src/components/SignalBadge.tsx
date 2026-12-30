import { DollarSign, Users, TrendingUp, Rocket, Crosshair, Handshake } from "lucide-react";
import type { SignalType } from "@/types/dashboard";

interface SignalBadgeProps {
  type: SignalType;
  size?: "sm" | "md";
  /** How many signals of this type the badge stands for; shown when above 1. */
  count?: number;
}

const config: Record<SignalType, { label: string; icon: typeof DollarSign; className: string }> = {
  funding: { label: "Funding", icon: DollarSign, className: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-900" },
  hiring: { label: "Hiring", icon: Users, className: "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/40 dark:text-blue-300 dark:border-blue-900" },
  growth: { label: "Growth", icon: TrendingUp, className: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-900" },
  product_launch: { label: "Launch", icon: Rocket, className: "bg-purple-50 text-purple-700 border-purple-200 dark:bg-purple-950/40 dark:text-purple-300 dark:border-purple-900" },
  positioning_shift: { label: "Positioning", icon: Crosshair, className: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-900" },
  partnership: { label: "Partnership", icon: Handshake, className: "bg-cyan-50 text-cyan-700 border-cyan-200 dark:bg-cyan-950/40 dark:text-cyan-300 dark:border-cyan-900" },
};

const SignalBadge = ({ type, size = "sm", count = 1 }: SignalBadgeProps) => {
  const entry = config[type];
  if (!entry) return <span className="text-xs text-muted-foreground">{type}</span>;
  const { label, icon: Icon, className } = entry;
  const sizeClass = size === "sm" ? "text-xs px-1.5 py-0.5 gap-1" : "text-sm px-2 py-1 gap-1.5";

  return (
    <span className={`inline-flex items-center whitespace-nowrap rounded border font-medium ${className} ${sizeClass}`}>
      <Icon size={size === "sm" ? 10 : 12} aria-hidden="true" />
      {label}
      {count > 1 && <span className="font-mono tabular-nums opacity-80">×{count}</span>}
    </span>
  );
};

export default SignalBadge;
