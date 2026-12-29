import { beforeEach, describe, expect, it } from "vitest";
import { DEFAULT_PREFERENCES, loadPreferences, savePreferences } from "@/lib/preferences";

const KEY = "user_preferences";

describe("preferences", () => {
  beforeEach(() => localStorage.clear());

  it("returns defaults when nothing is stored", () => {
    expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
  });

  it("round-trips the default time period", () => {
    savePreferences({ defaultTimePeriod: "30" });
    expect(loadPreferences()).toEqual({ defaultTimePeriod: "30" });
  });

  it("drops keys saved by older versions", () => {
    localStorage.setItem(
      KEY,
      JSON.stringify({
        defaultTimePeriod: "7",
        notifications: { newSignals: true, weeklyDigest: false },
        display: { compactView: true },
      }),
    );
    expect(loadPreferences()).toEqual({ defaultTimePeriod: "7" });
  });

  it("falls back to the default period when the stored one is invalid", () => {
    localStorage.setItem(KEY, JSON.stringify({ defaultTimePeriod: "365" }));
    expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
  });

  it("falls back to defaults when storage holds malformed JSON", () => {
    localStorage.setItem(KEY, "{not json");
    expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
  });
});
