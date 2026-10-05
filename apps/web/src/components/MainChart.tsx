"use client";

import Link from "next/link";
import { useMemo } from "react";
import { useMarket, useSignals, type MarketRange } from "@/lib/api";
import { utcStamp } from "@/lib/format";
import { useUrlState } from "@/lib/useUrlState";
import { MarketChart } from "./MarketChart";
import { ReactionPanel } from "./ReactionPanel";
import { SignalList } from "./SignalList";
import { EmptyState, ErrorState, Notice, Skeleton } from "./States";
import { TickerWheel } from "./TickerWheel";

const DEFAULTS = { time_range: "30d", symbol: "" };
const RANGES: MarketRange[] = ["7d", "30d"];

/** Home page: did the day's consolidated text sentiment match how the market moved? */
export function MainChart() {
  const [state, setState] = useUrlState(DEFAULTS);
  const market = useMarket(state.time_range as MarketRange, state.symbol || undefined);
  const tickers = market.data?.tickers ?? [];
  // The benchmark leads the ticker list, so an empty selection means "the whole market".
  const selected = state.symbol || tickers[0]?.symbol || "";
  const selectedTicker = tickers.find((t) => t.symbol === selected);
  const isMarket = selected === tickers[0]?.symbol;
  const signals = useSignals({ time_range: "24h", rank_by: "attention", limit: 5 });
  const top = useMemo(() => signals.data?.pages[0]?.items ?? [], [signals.data]);

  return (
    <section aria-labelledby="main-title">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Main chart</p>
          <h1 id="main-title" className="text-display font-semibold">
            Sentiment vs. the market
          </h1>
          <p className="mt-2 max-w-2xl text-paper-dim">
            {isMarket
              ? `Each day, all relevant news is consolidated into one bullish, neutral, or bearish signal and set against how ${market.data?.name ?? "the market"} actually moved.`
              : `Each day, news about ${market.data?.name ?? selected} is consolidated into one bullish, neutral, or bearish signal and set against how its price actually moved.`}
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <div role="group" aria-label="Time range" className="flex">
            {RANGES.map((r) => (
              <button
                key={r}
                aria-pressed={state.time_range === r}
                onClick={() => setState({ time_range: r })}
                className="-ml-px border border-ink-600 px-3 py-1.5 font-mono text-xs first:ml-0 aria-pressed:z-10 aria-pressed:border-signal aria-pressed:text-signal"
              >
                {r}
              </button>
            ))}
          </div>
          {market.data && (
            <p className="font-mono text-xs text-paper-faint">
              As of {utcStamp(market.data.generated_at)}
              {market.isFetching && <span className="ml-2 text-signal">refreshing…</span>}
            </p>
          )}
        </div>
      </div>

      {market.data && <Notice flags={market.data.flags} />}
      <div className="grid gap-6 md:grid-cols-[220px_minmax(0,1fr)]">
        <aside aria-label="Ticker selector" className="md:sticky md:top-20 md:self-start">
          {tickers.length ? (
            <TickerWheel
              items={tickers}
              selected={selected}
              onSelect={(symbol) => setState({ symbol: symbol === tickers[0].symbol ? "" : symbol })}
            />
          ) : (
            market.isPending && <Skeleton rows={5} label="Loading tickers" />
          )}
        </aside>
        <div className="min-w-0">
          {market.data && (
            <div className="mb-2 flex items-baseline justify-between gap-4">
              <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-signal">
                {market.data.name} · {market.data.symbol}
              </h2>
              {selectedTicker?.narrative_id && (
                <Link href={`/narratives/${selectedTicker.narrative_id}`} className="font-mono text-xs text-paper-dim hover:text-signal">
                  Open story →
                </Link>
              )}
            </div>
          )}
          {market.isPending ? (
            <Skeleton rows={6} label="Loading main chart" />
          ) : market.isError ? (
            <ErrorState error={market.error} onRetry={() => market.refetch()} />
          ) : market.data.reaction.history.length === 0 ? (
            <EmptyState title="No analysed news in this window yet.">Run the worker to ingest and analyse news.</EmptyState>
          ) : (
            <MarketChart market={market.data} />
          )}
        </div>
      </div>
      {market.data && market.data.reaction.history.length > 0 && (
        <>
          <div className="mt-8 grid gap-10 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <ReactionPanel reaction={market.data.reaction} />
            <section aria-labelledby="top-title">
              <div className="flex items-baseline justify-between">
                <h2 id="top-title" className="font-mono text-xs uppercase tracking-[0.2em] text-signal">
                  Driving the last 24 hours
                </h2>
                <Link href="/signals" className="font-mono text-xs text-paper-dim hover:text-signal">
                  All signals →
                </Link>
              </div>
              {top.length ? (
                <SignalList items={top} now={new Date(signals.data!.pages[0].generated_at)} compact />
              ) : (
                <p className="mt-3 text-sm text-paper-faint">No narratives in the last 24 hours.</p>
              )}
            </section>
          </div>
        </>
      )}
    </section>
  );
}
