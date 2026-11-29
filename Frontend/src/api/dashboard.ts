import type { Company } from "@/types/dashboard";
import { api } from "./client";

export async function fetchDashboard(): Promise<Company[]> {
  const json = await api.dashboard();
  return json.data;
}
