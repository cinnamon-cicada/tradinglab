"use client";

import { useState } from "react";
import { useEvidence } from "@/lib/api";
import { signalColor, signed, utcStamp } from "@/lib/format";
import { EmptyState, ErrorState, Skeleton } from "./States";

const KIND_LABEL = { news: "NEWS", reddit: "REDDIT", x: "X" } as const;

/** Source evidence published up to the scrubber position, newest first. */
export function EvidenceDrawer({ narrativeId, before }: { narrativeId: string; before?: string }) {
  const query = useEvidence(narrativeId, before);
  const [open, setOpen] = useState<string | null>(null);
  const items = query.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <section aria-labelledby="evidence-title" className="flex flex-col">
      <h2 id="evidence-title" className="mb-1 font-mono text-xs uppercase tracking-[0.2em] text-signal">
        Evidence
      </h2>
      <p className="mb-3 text-xs text-paper-faint">{before ? `Published before ${utcStamp(before)}` : "Most recent"}</p>
      {query.isPending ? (
        <Skeleton rows={4} label="Loading evidence" />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState title="No evidence before this point." />
      ) : (
        <ul className="divide-y divide-ink-700 border-y border-ink-700">
          {items.map((item) => {
            const expanded = open === item.id;
            return (
              <li key={item.id}>
                <button
                  aria-expanded={expanded}
                  aria-controls={`ev-${item.id}`}
                  onClick={() => setOpen(expanded ? null : item.id)}
                  className="w-full px-1 py-3 text-left hover:bg-ink-900"
                >
                  <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-paper-faint">
                    <span className="text-paper">{KIND_LABEL[item.source_kind]}</span>
                    {item.source_name}
                    <span className="ml-auto tabular-nums">{utcStamp(item.published_at).slice(5)}</span>
                  </span>
                  <span className="mt-1 line-clamp-2 block text-sm">{item.title ?? item.excerpt}</span>
                  <span className={`mt-1 block font-mono text-xs ${signalColor(item.sentiment)}`}>
                    sentiment {signed(item.sentiment)} · conf {item.confidence.toFixed(2)}
                  </span>
                </button>
                <div
                  id={`ev-${item.id}`}
                  hidden={!expanded}
                  className="animate-rise border-l-2 border-signal bg-ink-900 px-3 py-3 text-sm text-paper-dim"
                >
                  <p>{item.excerpt}</p>
                  <p className="mt-2 font-mono text-[11px] text-paper-faint">
                    {item.author && <>by {item.author} · </>}
                    entities {item.entities.join(", ")} · {item.analysis_version}
                  </p>
                  <a href={item.url} target="_blank" rel="noreferrer noopener" className="mt-2 inline-block text-signal underline">
                    Open original source
                  </a>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {query.hasNextPage && (
        <button
          onClick={() => query.fetchNextPage()}
          disabled={query.isFetchingNextPage}
          className="mt-3 self-start border border-ink-600 px-3 py-1.5 text-xs hover:border-paper-faint"
        >
          {query.isFetchingNextPage ? "Loading…" : "Older evidence"}
        </button>
      )}
    </section>
  );
}
