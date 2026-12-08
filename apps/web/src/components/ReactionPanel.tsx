import type { Schemas } from "@/lib/api";
import { percent, signalColor, signalLabel, signed } from "@/lib/format";

const KIND_SHORT: Record<string, string> = { news: "News", reddit: "Reddit", x: "X" };

/** Items per source kind behind a day's score, so a signal driven by one kind is visible. */
const sourceMix = (mix: Record<string, number> | undefined) =>
  Object.entries(mix ?? {})
    .sort(([, a], [, b]) => b - a)
    .map(([kind, n]) => `${KIND_SHORT[kind] ?? kind} ${n}`)
    .join(" · ") || "—";

/** Did the day's consolidated text sentiment match the direction the stock moved? */
export function ReactionPanel({ reaction }: { reaction: Schemas["ReactionSummary"] }) {
  const rows = [...reaction.history].reverse();
  return (
    <section aria-labelledby="reaction-title">
      <h2 id="reaction-title" className="font-mono text-xs uppercase tracking-[0.2em] text-signal">
        Sentiment vs. market reaction · {reaction.symbol}
      </h2>
      <dl className="mt-3 grid grid-cols-3 gap-4 border-y border-ink-700 py-3">
        <div>
          <dt className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">Hit rate</dt>
          <dd className="font-mono text-2xl tabular-nums">
            {reaction.hit_rate == null ? "—" : `${Math.round(reaction.hit_rate * 100)}%`}
          </dd>
          <dd className="text-xs text-paper-faint">{reaction.directional_days} directional days</dd>
        </div>
        <div>
          <dt className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">Correlation</dt>
          <dd className="font-mono text-2xl tabular-nums">{reaction.correlation == null ? "—" : signed(reaction.correlation)}</dd>
          <dd className="text-xs text-paper-faint">score vs. same-day return</dd>
        </div>
        <div>
          <dt className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">Days</dt>
          <dd className="font-mono text-2xl tabular-nums">{reaction.days}</dd>
          <dd className="text-xs text-paper-faint">descriptive, not predictive</dd>
        </div>
      </dl>
      <div className="mt-3 max-h-72 overflow-auto" tabIndex={0} role="region" aria-label="Daily reaction history">
        <table className="w-full font-mono text-xs tabular-nums">
          <caption className="sr-only">Daily sentiment signal and price return</caption>
          <thead className="sticky top-0 bg-ink-950 text-left text-paper-faint">
            <tr>
              <th className="py-1 font-normal">Day</th>
              <th className="py-1 font-normal">Signal</th>
              <th className="py-1 text-right font-normal">Score</th>
              <th className="py-1 text-right font-normal">Items</th>
              <th className="py-1 pl-3 font-normal">Sources</th>
              <th className="py-1 text-right font-normal">Return</th>
              <th className="py-1 text-right font-normal">Match</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-ink-800">
            {rows.map((d) => (
              <tr key={d.day}>
                <td className="py-1.5">{d.day}</td>
                <td className={`py-1.5 ${signalColor(d.sentiment_signal, 0)}`}>{signalLabel(d.sentiment_signal)}</td>
                <td className="py-1.5 text-right">{signed(d.sentiment_score)}</td>
                <td className="py-1.5 text-right">{d.items}</td>
                <td className="py-1.5 pl-3 text-paper-dim">{sourceMix(d.source_mix)}</td>
                <td className={`py-1.5 text-right ${signalColor(d.price_return, 0)}`}>{percent(d.price_return, 2)}</td>
                <td className="py-1.5 text-right">{d.agreement == null ? "—" : d.agreement ? "✓" : "✗"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
