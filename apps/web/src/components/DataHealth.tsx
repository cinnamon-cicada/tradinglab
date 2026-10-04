"use client";

import { useSourceHealth } from "@/lib/api";
import { relativeTime, utcStamp } from "@/lib/format";
import { EmptyState, ErrorState, Skeleton } from "./States";

const STATUS_STYLE = {
  ok: "text-bull",
  degraded: "text-signal",
  down: "text-bear",
  disabled: "text-paper-faint",
  idle: "text-paper-dim",
} as const;

export function DataHealth() {
  const query = useSourceHealth();
  return (
    <section aria-labelledby="health-title">
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Data Health</p>
      <h1 id="health-title" className="text-display font-semibold">
        Source freshness
      </h1>
      <p className="mt-2 max-w-2xl text-paper-dim">
        Last successful fetch, lag, errors, and rate-limit state for every source. Degraded inputs are also flagged wherever
        derived metrics appear.
      </p>
      <div className="mt-6">
        {query.isPending ? (
          <Skeleton label="Loading source health" />
        ) : query.isError ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <EmptyState title="No sources are configured." />
        ) : (
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Source health table">
            <table className="w-full min-w-[760px] text-sm">
              <caption className="sr-only">Ingestion health per source</caption>
              <thead className="border-b border-ink-600 text-left font-mono text-[10px] uppercase tracking-wider text-paper-faint">
                <tr>
                  <th className="py-2 font-normal">Source</th>
                  <th className="py-2 font-normal">Status</th>
                  <th className="py-2 font-normal">Last success</th>
                  <th className="py-2 text-right font-normal">Lag</th>
                  <th className="py-2 text-right font-normal">Items 24h</th>
                  <th className="py-2 text-right font-normal">Errors 24h</th>
                  <th className="py-2 text-right font-normal">Rate limit left</th>
                  <th className="py-2 pl-4 font-normal">Last error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-800 font-mono text-xs tabular-nums">
                {query.data.items.map((s) => (
                  <tr key={s.id}>
                    <td className="py-2">
                      <span className="text-paper-faint">{s.kind.toUpperCase()}</span> {s.name}
                    </td>
                    <td className={`py-2 uppercase ${STATUS_STYLE[s.status]}`}>{s.status}</td>
                    <td className="py-2" title={s.last_success_at ? utcStamp(s.last_success_at) : undefined}>
                      {s.last_success_at ? relativeTime(s.last_success_at, new Date(query.data.generated_at)) : "never"}
                    </td>
                    <td className="py-2 text-right">{s.lag_minutes == null ? "—" : `${s.lag_minutes}m`}</td>
                    <td className="py-2 text-right">{s.items_24h}</td>
                    <td className={`py-2 text-right ${s.error_count_24h ? "text-bear" : ""}`}>{s.error_count_24h}</td>
                    <td className="py-2 text-right">{s.rate_limit_remaining ?? "—"}</td>
                    <td className="max-w-64 truncate py-2 pl-4 text-paper-dim">{s.last_error ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
