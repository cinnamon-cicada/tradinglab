import type { ReactNode } from "react";
import type { DataFlag } from "@/lib/api";

const FLAG_COPY: Record<DataFlag, { label: string; title: string }> = {
  stale: { label: "Stale", title: "No new data has arrived recently; metrics may lag." },
  partial: { label: "Partial", title: "Some sources or time buckets are missing from this window." },
  low_confidence: { label: "Low confidence", title: "Too few items or weak model confidence behind this signal." },
};

export function FlagBadges({ flags }: { flags: DataFlag[] }) {
  if (!flags.length) return null;
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Data quality notices">
      {flags.map((flag) => (
        <li
          key={flag}
          title={FLAG_COPY[flag].title}
          className="border border-signal-dim/60 px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-signal"
        >
          {FLAG_COPY[flag].label}
        </li>
      ))}
    </ul>
  );
}

export function Notice({ flags }: { flags: DataFlag[] }) {
  if (!flags.length) return null;
  return (
    <div role="status" className="mb-4 border-l-2 border-signal bg-ink-800/70 px-4 py-2 text-sm text-paper-dim">
      {flags.map((f) => FLAG_COPY[f].title).join(" ")}
    </div>
  );
}

export function Skeleton({ rows = 6, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-label={label} className="space-y-2">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-16 animate-pulse bg-ink-800/80" style={{ animationDelay: `${i * 80}ms` }} />
      ))}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="border border-dashed border-ink-600 px-6 py-12 text-center">
      <p className="text-lg">{title}</p>
      {children && <div className="mt-2 text-sm text-paper-dim">{children}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div role="alert" className="border border-bear/50 bg-bear/5 px-6 py-8">
      <p className="font-mono text-xs uppercase tracking-wider text-bear">Error</p>
      <p className="mt-1 text-lg">{error.message}</p>
      {onRetry && (
        <button onClick={onRetry} className="mt-4 border border-paper-dim px-3 py-1.5 text-sm hover:border-paper">
          Retry
        </button>
      )}
    </div>
  );
}
