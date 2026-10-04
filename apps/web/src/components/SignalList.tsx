import Link from "next/link";
import type { NarrativeSummary } from "@/lib/api";
import { percent, relativeTime, signalColor, signalLabel, signed } from "@/lib/format";
import { Sparkline } from "./Sparkline";
import { FlagBadges } from "./States";

function Metric({ label, value, className = "" }: { label: string; value: string; className?: string }) {
  return (
    <div className="flex flex-col">
      <dt className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">{label}</dt>
      <dd className={`font-mono text-sm tabular-nums ${className}`}>{value}</dd>
    </div>
  );
}

/** Ranked narratives. ``compact`` drops the metric columns for summaries nested under a section heading. */
export function SignalList({ items, now, compact = false }: { items: NarrativeSummary[]; now: Date; compact?: boolean }) {
  const Title = compact ? "h3" : "h2";
  return (
    <ol className="divide-y divide-ink-700 border-b border-ink-700">
      {items.map((n, index) => (
        <li key={n.id} className="animate-rise" style={{ animationDelay: `${Math.min(index, 10) * 30}ms` }}>
          <Link
            href={`/narratives/${n.id}`}
            className={`group grid grid-cols-[2.5rem_1fr] gap-x-4 gap-y-3 px-1 py-4 hover:bg-ink-900 ${
              compact ? "sm:grid-cols-[2.5rem_minmax(0,1fr)_auto]" : "lg:grid-cols-[2.5rem_minmax(0,1fr)_auto_auto]"
            }`}
          >
            <span className="font-mono text-2xl tabular-nums text-paper-faint group-hover:text-signal">
              {String(index + 1).padStart(2, "0")}
            </span>
            <div className="min-w-0">
              <Title className="text-lg font-medium leading-tight group-hover:text-signal">{n.title}</Title>
              <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs">
                {n.entities.map((e) => (
                  <span key={e.id} className="border border-ink-600 px-1.5 py-0.5 font-mono text-paper">
                    {e.symbol}
                  </span>
                ))}
                <span className="text-paper-faint">{n.topics.join(" · ")}</span>
                <FlagBadges flags={n.flags} />
              </div>
            </div>
            {!compact && (
            <dl className="col-start-2 grid grid-cols-3 gap-x-6 gap-y-2 sm:grid-cols-6 lg:col-start-auto">
              <Metric label="Attention" value={n.metrics.attention.toLocaleString("en-US")} />
              <Metric label="Velocity" value={percent(n.metrics.velocity)} className={n.metrics.velocity > 0 ? "text-signal" : ""} />
              <Metric label="Sentiment" value={signed(n.metrics.sentiment)} className={signalColor(n.metrics.sentiment)} />
              <Metric label="Shift" value={signed(n.metrics.sentiment_shift)} className={signalColor(n.metrics.sentiment_shift, 0.05)} />
              <Metric label="Sources" value={String(n.metrics.source_diversity)} />
              <Metric label="Seen" value={relativeTime(n.metrics.last_seen_at, now)} />
            </dl>
            )}
            <div className={`col-start-2 flex items-center gap-4 ${compact ? "sm:col-start-auto" : "lg:col-start-auto"}`}>
              <Sparkline values={n.sparkline} label={`Attention trend for ${n.title}`} />
              <span className={`w-16 font-mono text-xs uppercase ${signalColor(n.daily_signal, 0)}`}>
                {signalLabel(n.daily_signal)}
              </span>
            </div>
          </Link>
        </li>
      ))}
    </ol>
  );
}
