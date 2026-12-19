import type { CorridorResponse, PlanRequest, PlanResponse } from "./types";

export class ApiError extends Error {}

async function readError(res: Response): Promise<never> {
  let message = `Request failed (${res.status}).`;
  try {
    const body = (await res.json()) as { error?: string };
    if (body.error) message = body.error;
  } catch {
    // keep the status-based message
  }
  throw new ApiError(message);
}

export async function fetchPlan(req: PlanRequest, signal?: AbortSignal): Promise<PlanResponse> {
  const res = await fetch("/api/plan/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });
  if (!res.ok) return readError(res);
  return (await res.json()) as PlanResponse;
}

export async function fetchCorridor(
  req: PlanRequest,
  signal?: AbortSignal,
): Promise<CorridorResponse> {
  const params = new URLSearchParams({
    origin: req.origin,
    destination: req.destination,
    departure_time: req.departure_time,
    load_lb: String(req.load_lb),
    interval_miles: String(req.interval_miles),
    freight_type: req.freight_type,
    apply_hos: String(req.apply_hos),
  });
  const res = await fetch(`/api/corridor/?${params.toString()}`, { signal });
  if (!res.ok) return readError(res);
  return (await res.json()) as CorridorResponse;
}
