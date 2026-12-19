// Mirrors the Django API response shapes (routing/serializers.py). No `any`.

import type { RiskLevel } from "./risk";

export type FreightType = "dry_van" | "reefer" | "flatbed";
export type IntervalMiles = 10 | 25 | 50;
export type WeatherVariable = "wind" | "rain" | "snow";

export interface PlanRequest {
  origin: string;
  destination: string;
  departure_time: string; // ISO-8601
  load_lb: number;
  interval_miles: IntervalMiles;
  freight_type: FreightType;
  apply_hos: boolean;
}

export interface Checkpoint {
  index: number;
  lat: number;
  lon: number;
  mile_marker: number;
  eta: string;
  lead_hours: number;
  low_confidence: boolean;
  wind_mph: number;
  gust_mph: number;
  rain_in: number;
  snow_in: number;
  temp_f: number;
  risk: RiskLevel;
  risk_score: number;
  rule: string;
  advisories: string[];
}

export interface RestStop {
  kind: "break" | "rest";
  lat: number;
  lon: number;
  mile_marker: number;
  arrive: string;
  depart: string;
  duration_seconds: number;
}

export interface RouteSummary {
  distance_miles: number;
  duration_s: number;
  severe_miles: number;
  high_miles: number;
  avg_risk: number;
  drivable: boolean;
  advisories: number;
}

export interface Route {
  index: number;
  recommended: boolean;
  truck_aware: boolean;
  geometry: [number, number][]; // [lon, lat]
  summary: RouteSummary;
  checkpoints: Checkpoint[];
  rest_stops: RestStop[];
}

export interface PlanResponse {
  routes: Route[];
  recommended_index: number;
  reason: string;
  departure_line: string;
  no_travel_headline: string | null;
  departure: string;
  truck_aware: boolean;
  route_count: number;
}

export interface CorridorResponse {
  points: [number, number][]; // [lon, lat]
  hours: string[];
  wind_mph: number[][]; // [point][hour]
  rain_in: number[][];
  snow_in: number[][];
}

export interface ApiError {
  error: string;
}
