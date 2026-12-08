"use client";

import Link from "next/link";
import { useEffect, useMemo } from "react";
import { useComparison, useSignals, type NarrativeDetail, type TimeRange } from "@/lib/api";
import { MAX_COMPARE, useCompareTray } from "@/lib/compareTray";
import { percent, signalColor, signalLabel, signed } from "@/lib/format";
import { useUrlState } from "@/lib/useUrlState";
import { CompareChart, type Scale } from "./CompareChart";
import { CHART_TOKENS } from "./EChart";
import { SaveSnapshot } from "./SaveSnapshot";
import { EmptyState, ErrorState, FlagBadges, Skeleton } from "./States";

const DEFAULTS = { ids: "", time_range: "7d", scale: "indexed" };
const RANGES: TimeRange[] = ["24h", "7d", "30d"];
const SCALES: { value: Scale; label: string }[] = [
  { value: "indexed", label: "Indexed" },
  { value: "raw", label: "Raw" },
];

function Toggle<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex">
      {options.map((o) => (
        <button
          key={o.value}
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className="-ml-px border border-ink-600 px-3 py-1 font-mono text-xs first:ml-0 aria-pressed:z-10 aria-pressed:border-signal aria-pressed:text-signal"
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function SummaryTable({ items }: { items: NarrativeDetail[] }) {
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Comparison table">
      <table className="w-full min-w-[820px] text-sm">
        <caption className="sr-only">Current 24-hour metrics for each compared narrative</caption>
        <thead className="border-b border-ink-600 text-left font-mono text-[10px] uppercase tracking-wider text-paper-faint">
          <tr>
            <th className="py-2 font-normal">Narrative</th>
            <th className="py-2 text-right font-normal">Attention 24h</th>
            <th className="py-2 text-right font-normal">Velocity</th>
            <th className="py-2 text-right font-normal">Sentiment</th>
            <th className="py-2 text-right font-normal">Shift</th>
            <th className="py-2 pl-4 font-normal">Signal</th>
            <th className="py-2 pl-4 font-normal">Source mix</th>
            <th className="py-2 text-right font-normal">Hit rate</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-800 font-mono text-xs tabular-nums">
          {items.map((n) => (
            <tr key={n.id}>
              <td className="max-w-80 py-2 font-sans text-sm">
                <Link href={`/narratives/${n.id}`} className="hover:text-signal">
                  <span className="font-mono text-paper-faint">{n.entities[0]?.symbol}</span> {n.title}
                </Link>
                <FlagBadges flags={n.flags} />
              </td>
              <td className="py-2 text-right">{n.metrics.attention}</td>
              <td className="py-2 text-right">{percent(n.metrics.velocity)}</td>
              <td className={`py-2 text-right ${signalColor(n.metrics.sentiment)}`}>{signed(n.metrics.sentiment)}</td>
              <td className="py-2 text-right">{signed(n.metrics.sentiment_shift)}</td>
              <td className={`py-2 pl-4 ${signalColor(n.daily_signal, 0)}`}>{signalLabel(n.daily_signal)}</td>
              <td className="py-2 pl-4 text-paper-dim">
                {Object.entries(n.source_mix)
                  .map(([k, v]) => `${k} ${v}`)
                  .join(" · ") || "—"}
              </td>
              <td className="py-2 text-right">
                {n.reaction?.hit_rate == null ? "—" : `${Math.round(n.reaction.hit_rate * 100)}%`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Compare() {
  const [state, setState] = useUrlState(DEFAULTS);
  const tray = useCompareTray();
  const ids = useMemo(() => state.ids.split(",").filter(Boolean).slice(0, MAX_COMPARE), [state.ids]);
  const timeRange = state.time_range as TimeRange;
  const { narratives, timelines } = useComparison(ids, timeRange);
  const options = useSignals({ time_range: "7d", limit: 50 });

  // Arriving without a selection: start from whatever is pinned in the tray.
  useEffect(() => {
    if (!ids.length && tray.ids.length) setState({ ids: tray.ids.join(",") });
  }, [ids.length, tray.ids, setState]);

  const setIds = (next: string[]) => setState({ ids: next.join(",") });
  const loaded = narratives.every((q) => q.isSuccess) && timelines.every((q) => q.isSuccess);
  const failed = [...narratives, ...timelines].find((q) => q.isError);
  const available = (options.data?.pages.flatMap((p) => p.items) ?? []).filter((n) => !ids.includes(n.id));
  const details = narratives.flatMap((q) => (q.data ? [q.data] : []));

  return (
    <section aria-labelledby="compare-title">
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Compare</p>
      <h1 id="compare-title" className="text-display font-semibold">
        Compare narratives
      </h1>
      <p className="mt-2 max-w-2xl text-paper-dim">
        Up to {MAX_COMPARE} narratives on one time axis. Hover moves through every panel together; drag the slider to
        select a window. Indexed attention shows each narrative against its own peak, so different volumes stay
        comparable.
      </p>

      <div className="mt-6 flex flex-wrap items-end gap-4 border-y border-ink-700 py-3">
        <ul aria-label="Compared narratives" className="flex flex-wrap gap-1.5">
          {ids.map((id, i) => (
            <li key={id} className="flex items-center border border-ink-600 font-mono text-xs">
              <span aria-hidden className="ml-2 inline-block h-2 w-3" style={{ background: CHART_TOKENS.series[i] }} />
              <span className="px-2 py-1">{details.find((n) => n.id === id)?.entities[0]?.symbol ?? id}</span>
              <button
                type="button"
                onClick={() => setIds(ids.filter((v) => v !== id))}
                aria-label={`Remove ${id} from comparison`}
                className="border-l border-ink-600 px-2 py-1 text-paper-faint hover:text-bear"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        <label className="flex flex-col gap-1">
          <span className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">Add narrative</span>
          <select
            value=""
            disabled={ids.length >= MAX_COMPARE}
            onChange={(e) => e.target.value && setIds([...ids, e.target.value])}
            className="max-w-72 border border-ink-600 bg-ink-900 px-2 py-1.5 text-sm text-paper disabled:opacity-40"
          >
            <option value="">{ids.length >= MAX_COMPARE ? `Limit of ${MAX_COMPARE} reached` : "Choose…"}</option>
            {available.map((n) => (
              <option key={n.id} value={n.id}>
                {n.entities[0]?.symbol} · {n.title}
              </option>
            ))}
          </select>
        </label>
        <div className="ml-auto flex flex-wrap items-center gap-3">
          <Toggle label="Attention scale" value={state.scale} options={SCALES} onChange={(scale) => setState({ scale })} />
          <Toggle
            label="Time range"
            value={state.time_range}
            options={RANGES.map((r) => ({ value: r, label: r }))}
            onChange={(time_range) => setState({ time_range })}
          />
        </div>
      </div>

      <div className="mt-6">
        {!ids.length ? (
          <EmptyState title="Nothing to compare yet.">
            Pin narratives from the Story Explorer, or add one above.
          </EmptyState>
        ) : failed ? (
          <ErrorState error={failed.error!} onRetry={() => [...narratives, ...timelines].forEach((q) => q.refetch())} />
        ) : !loaded ? (
          <Skeleton rows={6} label="Loading comparison" />
        ) : (
          <>
            <CompareChart
              series={details.map((narrative, i) => ({ narrative, buckets: timelines[i].data!.buckets }))}
              bucket={timelines[0].data!.bucket}
              scale={state.scale as Scale}
            />
            <div className="mt-6">
              <SummaryTable items={details} />
            </div>
            <div className="mt-6">
              <SaveSnapshot
                narrativeIds={ids}
                defaultTitle={`Comparison: ${details.map((n) => n.entities[0]?.symbol ?? n.id).join(" vs ")}`}
                filters={{ time_range: state.time_range, scale: state.scale }}
              />
            </div>
          </>
        )}
      </div>
      <p className="mt-10 font-mono text-[11px] text-paper-faint">Research aid, not a trade recommendation.</p>
    </section>
  );
}
