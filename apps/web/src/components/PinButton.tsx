"use client";

import { MAX_COMPARE, useCompareTray } from "@/lib/compareTray";

/** Adds or removes a narrative from the comparison tray. */
export function PinButton({ id, title }: { id: string; title: string }) {
  const tray = useCompareTray();
  const pinned = tray.ids.includes(id);
  const blocked = !pinned && tray.full;
  return (
    <button
      type="button"
      aria-pressed={pinned}
      disabled={blocked}
      onClick={() => tray.toggle(id)}
      title={blocked ? `The comparison tray holds up to ${MAX_COMPARE} narratives` : undefined}
      aria-label={`${pinned ? "Unpin" : "Pin"} ${title} ${pinned ? "from" : "to"} comparison`}
      className="border border-ink-600 px-3 py-1.5 font-mono text-xs uppercase tracking-wider text-paper-dim hover:border-signal hover:text-signal disabled:opacity-40 aria-pressed:border-signal aria-pressed:text-signal"
    >
      {pinned ? "Pinned ✓" : "Pin to compare"}
    </button>
  );
}
