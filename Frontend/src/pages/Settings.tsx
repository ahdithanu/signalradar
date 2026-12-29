import { useState, useEffect } from "react";
import AppHeader from "@/components/AppHeader";
import {
  TIME_PERIODS,
  loadPreferences,
  savePreferences,
  type UserPreferences,
} from "@/lib/preferences";

const Settings = () => {
  const [prefs, setPrefs] = useState<UserPreferences>(loadPreferences);

  useEffect(() => {
    savePreferences(prefs);
  }, [prefs]);

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <div className="max-w-2xl mx-auto px-4 py-8">
        <h1 className="text-lg font-semibold text-foreground mb-1">Settings</h1>
        <p className="text-sm text-muted-foreground mb-8">
          Preferences are saved in this browser only.
        </p>

        {/* Default Time Period */}
        <Section title="Default Time Period" description="Choose the default date range for analytics charts.">
          <div className="flex flex-wrap gap-2">
            {TIME_PERIODS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                aria-pressed={prefs.defaultTimePeriod === opt.value}
                onClick={() => setPrefs((p) => ({ ...p, defaultTimePeriod: opt.value }))}
                className={`text-xs px-4 py-2 rounded-md border font-medium transition-colors ${
                  prefs.defaultTimePeriod === opt.value
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-card text-muted-foreground border-border hover:bg-secondary hover:text-foreground"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </Section>
      </div>
    </div>
  );
};

const Section = ({ title, description, children }: { title: string; description: string; children: React.ReactNode }) => (
  <div className="mb-8">
    <h2 className="text-sm font-semibold text-foreground mb-0.5">{title}</h2>
    <p className="text-xs text-muted-foreground mb-4">{description}</p>
    {children}
  </div>
);

export default Settings;
