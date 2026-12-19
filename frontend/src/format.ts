// Consistent formatting in one place (brief section 9): miles to the nearest
// mile, wind to one decimal, times as local 24h with the timezone named.

const TZ_ABBR = new Intl.DateTimeFormat("en-US", { timeZoneName: "short" })
  .formatToParts(new Date())
  .find((p) => p.type === "timeZoneName")?.value;

export const LOCAL_TZ = TZ_ABBR ?? "local";

export function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function dayClock(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function miles(value: number): string {
  return `${Math.round(value)} mi`;
}

export function hoursMinutes(seconds: number): string {
  const total = Math.round(seconds / 60);
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h && m) return `${h}h ${String(m).padStart(2, "0")}m`;
  if (h) return `${h}h`;
  return `${m}m`;
}

export function wind(value: number): string {
  return `${value.toFixed(1)} mph`;
}

export function leadTime(hours: number): string {
  if (hours < 1) return "<1h out";
  return `${Math.round(hours)}h out`;
}
