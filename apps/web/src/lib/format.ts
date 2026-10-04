export const signalLabel = (signal: number) => (signal > 0 ? "Bullish" : signal < 0 ? "Bearish" : "Neutral");

export const signalColor = (value: number | null | undefined, band = 0.15) =>
  value == null ? "text-paper-faint" : value > band ? "text-bull" : value < -band ? "text-bear" : "text-neutral";

export const signed = (value: number, digits = 2) => `${value > 0 ? "+" : ""}${value.toFixed(digits)}`;

export const percent = (value: number | null | undefined, digits = 0) =>
  value == null ? "—" : `${value > 0 ? "+" : ""}${(value * 100).toFixed(digits)}%`;

export function relativeTime(iso: string, now: Date = new Date()) {
  const minutes = Math.round((now.getTime() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  if (minutes < 60 * 24) return `${Math.round(minutes / 60)}h ago`;
  return `${Math.round(minutes / 1440)}d ago`;
}

export const utcStamp = (iso: string) =>
  new Date(iso).toISOString().replace("T", " ").slice(0, 16) + " UTC";
