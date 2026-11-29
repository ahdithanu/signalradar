/**
 * User preferences — kept in localStorage and shared by Settings (writes)
 * and Analytics (reads the default time period).
 */

export type TimePeriod = "7" | "30" | "90" | "all";

export interface UserPreferences {
  defaultTimePeriod: TimePeriod;
  notifications: {
    newSignals: boolean;
    statusChanges: boolean;
    weeklyDigest: boolean;
    highScoreAlerts: boolean;
  };
  display: {
    compactView: boolean;
    showDismissed: boolean;
  };
}

const STORAGE_KEY = "user_preferences";

export const TIME_PERIODS: { value: TimePeriod; label: string; shortLabel: string; days: number }[] = [
  { value: "7", label: "7 days", shortLabel: "7d", days: 7 },
  { value: "30", label: "30 days", shortLabel: "30d", days: 30 },
  { value: "90", label: "90 days", shortLabel: "90d", days: 90 },
  { value: "all", label: "All time", shortLabel: "All", days: Infinity },
];

export const DEFAULT_PREFERENCES: UserPreferences = {
  defaultTimePeriod: "90",
  notifications: {
    newSignals: true,
    statusChanges: true,
    weeklyDigest: false,
    highScoreAlerts: true,
  },
  display: {
    compactView: false,
    showDismissed: true,
  },
};

export function periodToDays(period: TimePeriod): number {
  return TIME_PERIODS.find((p) => p.value === period)?.days ?? 90;
}

export function loadPreferences(): UserPreferences {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    const stored = JSON.parse(raw) as Partial<UserPreferences>;
    const period = TIME_PERIODS.some((p) => p.value === stored.defaultTimePeriod)
      ? (stored.defaultTimePeriod as TimePeriod)
      : DEFAULT_PREFERENCES.defaultTimePeriod;
    return {
      defaultTimePeriod: period,
      notifications: { ...DEFAULT_PREFERENCES.notifications, ...stored.notifications },
      display: { ...DEFAULT_PREFERENCES.display, ...stored.display },
    };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

export function savePreferences(prefs: UserPreferences): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
  } catch {
    // Storage unavailable (private mode / quota) — preferences stay in memory.
  }
}
