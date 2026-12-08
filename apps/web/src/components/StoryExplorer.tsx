"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNarrative, useTimeline, type TimeRange } from "@/lib/api";
import { percent, signalColor, signalLabel, signed } from "@/lib/format";
import { useUrlState } from "@/lib/useUrlState";
import { EvidenceDrawer } from "./EvidenceDrawer";
import { PinButton } from "./PinButton";
import { ReactionPanel } from "./ReactionPanel";
import { SaveSnapshot } from "./SaveSnapshot";
import { Scrubber } from "./Scrubber";
import { ErrorState, FlagBadges, Notice, Skeleton } from "./States";
import { StoryCharts } from "./StoryCharts";

const DEFAULTS = { time_range: "7d", at: "" };
const RANGES: TimeRange[] = ["24h", "7d", "30d"];

function Stat({ label, value, sub, className = "" }: { label: string; value: string; sub?: string; className?: string }) {
  return (
    <div className="border-l border-ink-700 pl-4">
      <dt className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">{label}</dt>
      <dd className={`font-mono text-2xl tabular-nums ${className}`}>{value}</dd>
      {sub && <dd className="text-xs text-paper-faint">{sub}</dd>}
    </div>
  );
}

export function StoryExplorer({ id }: { id: string }) {
  const [state, setState] = useUrlState(DEFAULTS);
  const narrative = useNarrative(id);
  const timeline = useTimeline(id, state.time_range as TimeRange);
  const buckets = useMemo(() => timeline.data?.buckets ?? [], [timeline.data]);
  const fromUrl = buckets.findIndex((b) => b.start === state.at);
  const [selected, setSelected] = useState(-1);

  useEffect(() => {
    setSelected(fromUrl >= 0 ? fromUrl : buckets.length - 1);
    // Only re-seed when the bucket set changes; scrubbing is local until committed to the URL.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [timeline.data]);

  const select = useCallback(
    (index: number) => {
      setSelected(index);
      setState({ at: index === buckets.length - 1 ? "" : buckets[index]?.start });
    },
    [buckets, setState],
  );

  if (narrative.isPending) return <Skeleton rows={8} label="Loading narrative" />;
  if (narrative.isError) return <ErrorState error={narrative.error} onRetry={() => narrative.refetch()} />;
  const n = narrative.data;
  const current = buckets[selected];
  const attentionVsBaseline = n.baseline_attention ? n.metrics.attention / 24 / n.baseline_attention - 1 : null;

  return (
    <article aria-labelledby="story-title">
      <nav aria-label="Breadcrumb" className="mb-3 font-mono text-xs text-paper-faint">
        <Link href="/signals" className="hover:text-signal">
          ← Signal Board
        </Link>
      </nav>
      <header className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_auto]">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Story Explorer</p>
          <h1 id="story-title" className="text-display font-semibold">
            {n.title}
          </h1>
          <p className="mt-2 max-w-2xl text-paper-dim">{n.summary}</p>
          <div className="mt-4 flex flex-wrap items-start gap-2">
            <PinButton id={n.id} title={n.title} />
            <SaveSnapshot narrativeIds={[n.id]} defaultTitle={n.title} filters={{ time_range: state.time_range }} />
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
            {n.entities.map((e) => (
              <Link
                key={e.id}
                href={`/signals?asset=${e.symbol}`}
                className="border border-ink-600 px-1.5 py-0.5 font-mono hover:border-signal hover:text-signal"
                title={`${e.name} — show all narratives for ${e.symbol}`}
              >
                {e.symbol}
              </Link>
            ))}
            <span className="text-paper-faint">{n.topics.join(" · ")}</span>
            <FlagBadges flags={n.flags} />
          </div>
        </div>
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
          <Stat label="Signal" value={signalLabel(n.daily_signal)} sub={`conf ${n.confidence.toFixed(2)}`} className={signalColor(n.daily_signal, 0)} />
          <Stat label="Sentiment 24h" value={n.metrics.attention ? signed(n.metrics.sentiment) : "—"} sub={`baseline ${signed(n.baseline_sentiment)}`} className={signalColor(n.metrics.sentiment)} />
          <Stat label="Attention 24h" value={n.metrics.attention.toLocaleString("en-US")} sub={`${percent(attentionVsBaseline)} vs baseline`} />
          <Stat label="Sources" value={String(n.metrics.source_diversity)} sub={Object.entries(n.source_mix).map(([k, v]) => `${k} ${v}`).join(" · ")} />
        </dl>
      </header>

      <div className="mt-8 grid gap-8 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Development over time</h2>
            <div role="group" aria-label="Time range" className="flex">
              {RANGES.map((r) => (
                <button
                  key={r}
                  aria-pressed={state.time_range === r}
                  onClick={() => setState({ time_range: r, at: "" })}
                  className="-ml-px border border-ink-600 px-3 py-1 font-mono text-xs first:ml-0 aria-pressed:z-10 aria-pressed:border-signal aria-pressed:text-signal"
                >
                  {r}
                </button>
              ))}
            </div>
          </div>
          {timeline.data && <Notice flags={timeline.data.flags} />}
          {timeline.isPending ? (
            <Skeleton rows={5} label="Loading timeline" />
          ) : timeline.isError ? (
            <ErrorState error={timeline.error} onRetry={() => timeline.refetch()} />
          ) : (
            <>
              <StoryCharts
                buckets={buckets}
                bucket={timeline.data.bucket}
                selected={Math.max(0, selected)}
                baselineSentiment={n.baseline_sentiment}
                onSelect={select}
              />
              <Scrubber buckets={buckets} value={Math.max(0, selected)} onChange={select} />
            </>
          )}
          {n.reaction && (
            <div className="mt-8">
              <ReactionPanel reaction={n.reaction} />
            </div>
          )}
        </div>
        <EvidenceDrawer narrativeId={id} before={current?.end} />
      </div>
      <p className="mt-10 font-mono text-[11px] text-paper-faint">
        Analysis {n.analysis_version} · every metric links back to the evidence above. Research aid, not a trade recommendation.
      </p>
    </article>
  );
}
