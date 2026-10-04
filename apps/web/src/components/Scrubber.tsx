"use client";

import { useEffect, useState } from "react";
import type { TimelineBucket } from "@/lib/api";
import { utcStamp } from "@/lib/format";

/** Time scrubber that replays how the narrative developed, bucket by bucket. */
export function Scrubber({
  buckets,
  value,
  onChange,
}: {
  buckets: TimelineBucket[];
  value: number;
  onChange: (index: number) => void;
}) {
  const [playing, setPlaying] = useState(false);
  const last = buckets.length - 1;

  useEffect(() => {
    if (!playing) return;
    if (value >= last) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => onChange(value + 1), 120);
    return () => window.clearTimeout(timer);
  }, [playing, value, last, onChange]);

  const current = buckets[value];
  return (
    <div className="flex flex-wrap items-center gap-4 border-y border-ink-700 py-3">
      <button
        onClick={() => {
          if (!playing && value >= last) onChange(0);
          setPlaying(!playing);
        }}
        aria-label={playing ? "Pause replay" : "Replay narrative"}
        className="w-20 border border-signal px-3 py-1.5 font-mono text-xs uppercase text-signal hover:bg-signal hover:text-ink-950"
      >
        {playing ? "Pause" : "Replay"}
      </button>
      <label className="flex min-w-60 flex-1 flex-col gap-1">
        <span className="sr-only">Time scrubber</span>
        <input
          type="range"
          min={0}
          max={last}
          value={value}
          onChange={(e) => {
            setPlaying(false);
            onChange(Number(e.target.value));
          }}
          aria-valuetext={current ? utcStamp(current.start) : undefined}
          className="w-full accent-[var(--color-signal)]"
        />
      </label>
      {current && (
        <output className="font-mono text-xs tabular-nums text-paper-dim">
          {utcStamp(current.start)} · {current.volume} items
        </output>
      )}
    </div>
  );
}
