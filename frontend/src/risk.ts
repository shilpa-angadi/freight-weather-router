// The one place risk colour is defined. Everything (map, cards, table, panel,
// legend) reads from here, so the palette is consistent and changeable in one
// edit. A graded green-to-red ramp, with No-Travel set apart in deep violet so
// it never reads as "just a worse Severe". The word always travels with the
// colour, so colour never carries meaning alone (accessibility, brief section 9).

export type RiskLevel = "Low" | "Moderate" | "High" | "Severe" | "No Travel";

export const RISK_ORDER: RiskLevel[] = ["Low", "Moderate", "High", "Severe", "No Travel"];

export const RISK_HEX: Record<RiskLevel, string> = {
  Low: "#2f7d32",
  Moderate: "#c99700",
  High: "#e4631a",
  Severe: "#c62121",
  "No Travel": "#5b2a86",
};

export const RISK_RGB: Record<RiskLevel, [number, number, number]> = {
  Low: [47, 125, 50],
  Moderate: [201, 151, 0],
  High: [228, 99, 26],
  Severe: [198, 33, 33],
  "No Travel": [91, 42, 134],
};

export function riskFromScore(score: number): RiskLevel {
  return RISK_ORDER[Math.max(0, Math.min(4, score))];
}
