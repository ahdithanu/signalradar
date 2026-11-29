/**
 * Shapes returned by GET /accounts/dashboard.
 *
 * Nullability mirrors the backend schema (Backend/app/schemas/dashboard.py):
 * accounts created by feed ingestion have no industry, headcount, funding
 * stage, why-now text or strategic intelligence until they are enriched.
 */

export type SignalType =
  | "funding"
  | "hiring"
  | "growth"
  | "product_launch"
  | "positioning_shift"
  | "partnership";

export type Status = "New" | "Reviewing" | "Ready for Outreach" | "Dismissed";

export interface Signal {
  type: SignalType;
  description: string;
  date: string;
  daysAgo: number;
  scoreContribution: number;
  interpretation: string | null;
}

export interface StrategicIntelligence {
  strategicTheme?: string;
  managementTone?: string;
  commercialPressureScore?: "low" | "medium" | "high";
  narrativeShift?: string;
  suggestedGTMRelevance?: string;
}

export interface Company {
  id: string;
  name: string;
  website: string | null;
  industry: string | null;
  employeeCount: number | null;
  fundingStage: string | null;
  opportunityScore: number;
  opportunityProbability: number;
  signals: Signal[];
  whyNow: string | null;
  recommendedBuyerPersona: string[];
  suggestedOutreachAngle: string | null;
  status: Status;
  strategicIntelligence: StrategicIntelligence | null;
}
