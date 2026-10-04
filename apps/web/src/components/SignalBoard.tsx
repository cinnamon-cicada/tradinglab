"use client";

import { useMemo } from "react";
import { useSignals, type RankMetric, type SignalParams, type TimeRange } from "@/lib/api";
import { useUrlState } from "@/lib/useUrlState";
import { utcStamp } from "@/lib/format";
import { MomentumMap } from "./MomentumMap";
import { SignalFilters } from "./SignalFilters";
import { SignalList } from "./SignalList";
import { SignalTimeline } from "./SignalTimeline";
import { EmptyState, ErrorState, Notice, Skeleton } from "./States";

const DEFAULTS = { time_range: "24h", rank_by: "attention", source: "", asset: "", min_diversity: "0", view: "list" };

export function SignalBoard() {
  const [filters, setFilters] = useUrlState(DEFAULTS);
  const params: SignalParams = {
    time_range: filters.time_range as TimeRange,
    rank_by: filters.rank_by as RankMetric,
    source: (filters.source || undefined) as SignalParams["source"],
    asset: filters.asset || undefined,
    min_diversity: Number(filters.min_diversity),
    limit: 25,
  };
  const query = useSignals(params);
  const items = useMemo(() => query.data?.pages.flatMap((p) => p.items) ?? [], [query.data]);
  const head = query.data?.pages[0];

  return (
    <section aria-labelledby="board-title">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Signal Board</p>
          <h1 id="board-title" className="text-display font-semibold">
            Emerging narratives
          </h1>
        </div>
        {head && (
          <p className="font-mono text-xs text-paper-faint">
            As of {utcStamp(head.generated_at)} · ranked by {filters.rank_by.replace("_", " ")}
            {query.isFetching && <span className="ml-2 text-signal">refreshing…</span>}
          </p>
        )}
      </div>
      <SignalFilters filters={filters} meta={head?.filters} onChange={setFilters} />
      <div className="mt-4">
        {head && <Notice flags={head.flags} />}
        {query.isPending ? (
          <Skeleton label="Loading signals" />
        ) : query.isError ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState title="No narratives match these filters.">Try a wider window or lower source diversity.</EmptyState>
        ) : filters.view === "map" ? (
          <MomentumMap items={items} />
        ) : filters.view === "timeline" ? (
          <SignalTimeline items={items} />
        ) : (
          <>
            <SignalList items={items} now={new Date(head!.generated_at)} />
            {query.hasNextPage && (
              <button
                onClick={() => query.fetchNextPage()}
                disabled={query.isFetchingNextPage}
                className="mt-4 border border-ink-600 px-4 py-2 text-sm hover:border-paper-faint"
              >
                {query.isFetchingNextPage ? "Loading…" : "Load more"}
              </button>
            )}
          </>
        )}
      </div>
    </section>
  );
}
