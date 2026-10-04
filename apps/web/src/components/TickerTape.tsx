import Link from "next/link";
import type { TickerItem } from "@/lib/api";
import { percent, signalColor, signalLabel } from "@/lib/format";

function Ticker({ item, hidden }: { item: TickerItem; hidden?: boolean }) {
  const href = item.narrative_id ? `/narratives/${item.narrative_id}` : `/signals?asset=${item.symbol}`;
  const move = item.change == null ? "" : item.change > 0 ? "▲" : item.change < 0 ? "▼" : "■";
  return (
    <li className="shrink-0">
      <Link
        href={href}
        tabIndex={hidden ? -1 : undefined}
        title={`${item.name}${item.signal == null ? "" : ` · ${signalLabel(item.signal)} sentiment (24h)`}`}
        className="flex items-baseline gap-2 border-r border-ink-700 px-5 py-2.5 font-mono text-xs tabular-nums hover:bg-ink-900"
      >
        <span className="text-sm text-paper">{item.symbol}</span>
        <span className="text-paper-dim">
          {item.close == null ? "—" : item.close.toLocaleString("en-US", { maximumFractionDigits: 2 })}
        </span>
        <span className={signalColor(item.change, 0)}>
          {move} {percent(item.change, 2)}
        </span>
        {item.signal != null && (
          <span className={`uppercase ${signalColor(item.signal, 0)}`}>{signalLabel(item.signal)}</span>
        )}
      </Link>
    </li>
  );
}

/** Scrolling tape of tracked assets: latest move plus 24h narrative sentiment. */
export function TickerTape({ items }: { items: TickerItem[] }) {
  if (!items.length) return null;
  return (
    <section aria-label="Ticker tape" className="ticker-viewport overflow-hidden border-y border-ink-700 bg-ink-900/60">
      {/* Two copies make the loop seamless; the second is hidden from assistive tech and the tab order. */}
      <div className="ticker-track flex w-max animate-ticker">
        <ul className="flex">
          {items.map((item) => (
            <Ticker key={item.symbol} item={item} />
          ))}
        </ul>
        <ul className="ticker-copy flex" aria-hidden>
          {items.map((item) => (
            <Ticker key={item.symbol} item={item} hidden />
          ))}
        </ul>
      </div>
    </section>
  );
}
