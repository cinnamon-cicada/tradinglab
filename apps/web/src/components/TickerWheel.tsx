"use client";

import { useEffect, useRef } from "react";
import type { TickerItem } from "@/lib/api";
import { percent, signalColor, signalLabel } from "@/lib/format";

const VISIBLE = 5;
const HALF = Math.floor(VISIBLE / 2);
// Styling by distance from the selected row: the selection is largest, the outer edge is faded.
const ROW = [
  "h-24 opacity-100",
  "h-14 opacity-100",
  "h-12 opacity-40",
];

function Row({ item, distance, onSelect }: { item: TickerItem; distance: number; onSelect: () => void }) {
  const selected = distance === 0;
  return (
    <li
      id={`ticker-${item.symbol}`}
      role="option"
      aria-selected={selected}
      onClick={onSelect}
      className={`flex cursor-pointer flex-col justify-center border-l-2 px-4 transition-all duration-200 ${ROW[distance]} ${
        selected ? "border-signal bg-ink-900" : "border-transparent hover:bg-ink-900/60"
      }`}
    >
      <span className="flex items-baseline gap-2">
        <span className={`font-mono ${selected ? "text-3xl font-bold text-paper" : distance === 1 ? "text-base text-paper" : "text-sm text-paper-dim"}`}>
          {item.symbol}
        </span>
        <span className={`font-mono tabular-nums ${selected ? "text-sm" : "text-xs"} ${signalColor(item.change, 0)}`}>
          {percent(item.change, 2)}
        </span>
      </span>
      {selected && (
        <span className="mt-1 flex flex-wrap items-baseline gap-x-2 font-mono text-xs text-paper-dim">
          <span className="font-sans text-sm text-paper">{item.name}</span>
          {item.close != null && <span className="tabular-nums">{item.close.toLocaleString("en-US", { maximumFractionDigits: 2 })}</span>}
          {item.signal != null && <span className={`uppercase ${signalColor(item.signal, 0)}`}>{signalLabel(item.signal)}</span>}
        </span>
      )}
    </li>
  );
}

/**
 * Vertical ticker selector: five rows visible, the rest hidden behind, wrapping around.
 * Arrow keys, Home/End, the mouse wheel, the buttons, or a click change the selection.
 */
export function TickerWheel({
  items,
  selected,
  onSelect,
}: {
  items: TickerItem[];
  selected: string;
  onSelect: (symbol: string) => void;
}) {
  const listRef = useRef<HTMLUListElement>(null);
  const index = Math.max(0, items.findIndex((t) => t.symbol === selected));
  const wraps = items.length >= VISIBLE;
  const step = (delta: number) => {
    const next = wraps ? (index + delta + items.length) % items.length : Math.min(items.length - 1, Math.max(0, index + delta));
    onSelect(items[next].symbol);
  };
  const stepRef = useRef(step);
  stepRef.current = step;

  useEffect(() => {
    // Wheel scrolling moves the selection instead of the page while the pointer is over the column.
    const list = listRef.current;
    if (!list) return;
    let last = 0;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const now = Date.now();
      if (Math.abs(event.deltaY) < 4 || now - last < 120) return;
      last = now;
      stepRef.current(event.deltaY > 0 ? 1 : -1);
    };
    list.addEventListener("wheel", onWheel, { passive: false });
    return () => list.removeEventListener("wheel", onWheel);
  }, []);

  if (!items.length) return null;
  const rows = [];
  for (let offset = -HALF; offset <= HALF; offset++) {
    const at = wraps ? (index + offset + items.length) % items.length : index + offset;
    if (at >= 0 && at < items.length) rows.push({ item: items[at], distance: Math.abs(offset) });
  }
  const current = items[index];

  return (
    <div className="flex flex-col">
      <button
        onClick={() => step(-1)}
        aria-label="Previous ticker"
        className="border border-b-0 border-ink-700 py-1 font-mono text-xs text-paper-dim hover:text-signal"
      >
        ▲
      </button>
      <ul
        ref={listRef}
        role="listbox"
        tabIndex={0}
        aria-label={`Tickers, ${items.length} total; ${index + 1} of ${items.length} selected`}
        aria-activedescendant={`ticker-${current.symbol}`}
        onKeyDown={(event) => {
          const keys: Record<string, () => void> = {
            ArrowDown: () => step(1),
            ArrowUp: () => step(-1),
            Home: () => onSelect(items[0].symbol),
            End: () => onSelect(items[items.length - 1].symbol),
          };
          if (keys[event.key]) {
            event.preventDefault();
            keys[event.key]();
          }
        }}
        className="divide-y divide-ink-800 overflow-hidden border border-ink-700"
      >
        {rows.map(({ item, distance }) => (
          <Row key={item.symbol} item={item} distance={distance} onSelect={() => onSelect(item.symbol)} />
        ))}
      </ul>
      <button
        onClick={() => step(1)}
        aria-label="Next ticker"
        className="border border-t-0 border-ink-700 py-1 font-mono text-xs text-paper-dim hover:text-signal"
      >
        ▼
      </button>
      <p className="mt-2 text-center font-mono text-[10px] uppercase tracking-wider text-paper-faint">
        {index + 1} / {items.length} · scroll or ↑↓
      </p>
    </div>
  );
}
