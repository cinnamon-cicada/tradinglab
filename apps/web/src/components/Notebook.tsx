"use client";

import Link from "next/link";
import { useSnapshots } from "@/lib/api";
import { utcStamp } from "@/lib/format";
import { EmptyState, ErrorState, Skeleton } from "./States";

export function Notebook() {
  const query = useSnapshots();
  return (
    <section aria-labelledby="notebook-title">
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Research Notebook</p>
      <h1 id="notebook-title" className="text-display font-semibold">
        Saved snapshots
      </h1>
      <p className="mt-2 max-w-2xl text-paper-dim">
        Each snapshot keeps the metrics and evidence exactly as they stood when it was saved, with your thesis and the
        condition that would invalidate it.
      </p>
      <div className="mt-6">
        {query.isPending ? (
          <Skeleton label="Loading snapshots" />
        ) : query.isError ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : query.data.items.length === 0 ? (
          <EmptyState title="No snapshots yet.">Save one from the Story Explorer or the Compare page.</EmptyState>
        ) : (
          <ol className="divide-y divide-ink-700 border-y border-ink-700">
            {query.data.items.map((s) => (
              <li key={s.id}>
                <Link href={`/notebook/${s.id}`} className="group grid gap-1 px-1 py-4 hover:bg-ink-900 sm:grid-cols-[minmax(0,1fr)_auto]">
                  <div className="min-w-0">
                    <h2 className="text-lg font-medium group-hover:text-signal">{s.title}</h2>
                    <p className="truncate text-sm text-paper-dim">{s.thesis || "No thesis recorded."}</p>
                  </div>
                  <div className="flex items-center gap-3 font-mono text-xs text-paper-faint">
                    {s.symbols.map((symbol) => (
                      <span key={symbol} className="border border-ink-600 px-1.5 py-0.5 text-paper">
                        {symbol}
                      </span>
                    ))}
                    <span>{utcStamp(s.created_at)}</span>
                  </div>
                </Link>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
