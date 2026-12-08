"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { snapshotExportUrl, useSnapshot, useSnapshotMutations, type ResearchSnapshot } from "@/lib/api";
import { signalColor, signalLabel, signed, utcStamp } from "@/lib/format";
import { ErrorState, FlagBadges, Skeleton } from "./States";

const FIELD = "w-full border border-ink-600 bg-ink-900 px-3 py-2 text-sm text-paper focus:border-signal";
type Notes = Pick<ResearchSnapshot, "title" | "thesis" | "invalidation" | "notes">;

function NotesForm({ snapshot }: { snapshot: ResearchSnapshot }) {
  const { update } = useSnapshotMutations();
  const [draft, setDraft] = useState<Notes>(snapshot);
  useEffect(() => setDraft(snapshot), [snapshot]);
  const dirty = (Object.keys(draft) as (keyof Notes)[]).some((k) => draft[k] !== snapshot[k]);
  const field = (key: keyof Notes, label: string, rows: number, hint?: string) => (
    <label className="grid gap-1">
      <span className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">{label}</span>
      {hint && <span className="text-xs text-paper-faint">{hint}</span>}
      <textarea rows={rows} value={draft[key]} onChange={(e) => setDraft({ ...draft, [key]: e.target.value })} className={FIELD} />
    </label>
  );
  return (
    <form
      aria-label="Thesis and notes"
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        update.mutate({ id: snapshot.id, patch: draft });
      }}
    >
      {field("thesis", "Thesis", 3)}
      {field("invalidation", "Invalidation condition", 2, "What would prove the thesis wrong?")}
      {field("notes", "Notes", 6)}
      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={!dirty || update.isPending}
          className="border border-signal px-3 py-1.5 font-mono text-xs uppercase text-signal hover:bg-signal hover:text-ink-950 disabled:opacity-40"
        >
          {update.isPending ? "Saving…" : "Save notes"}
        </button>
        <span role="status" className="text-xs text-paper-faint">
          {update.isError ? update.error.message : dirty ? "Unsaved changes" : `Saved ${utcStamp(snapshot.updated_at)}`}
        </span>
      </div>
    </form>
  );
}

export function SnapshotView({ id }: { id: string }) {
  const query = useSnapshot(id);
  const { remove } = useSnapshotMutations();
  const router = useRouter();
  if (query.isPending) return <Skeleton rows={6} label="Loading snapshot" />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  const s = query.data;

  return (
    <article aria-labelledby="snapshot-title">
      <nav aria-label="Breadcrumb" className="mb-3 font-mono text-xs text-paper-faint">
        <Link href="/notebook" className="hover:text-signal">
          ← Research Notebook
        </Link>
      </nav>
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-signal">Snapshot · captured {utcStamp(s.created_at)}</p>
      <h1 id="snapshot-title" className="text-display font-semibold">
        {s.title}
      </h1>
      <div className="mt-4 flex flex-wrap gap-2">
        <a
          href={snapshotExportUrl(s.id)}
          download
          className="border border-ink-600 px-3 py-1.5 font-mono text-xs uppercase text-paper-dim hover:border-signal hover:text-signal"
        >
          Export Markdown
        </a>
        <Link
          href={`/compare?ids=${s.narrative_ids.join(",")}`}
          className="border border-ink-600 px-3 py-1.5 font-mono text-xs uppercase text-paper-dim hover:border-signal hover:text-signal"
        >
          Compare now
        </Link>
        <button
          type="button"
          onClick={() => {
            if (window.confirm(`Delete “${s.title}”? This cannot be undone.`))
              remove.mutate(s.id, { onSuccess: () => router.push("/notebook") });
          }}
          className="border border-ink-600 px-3 py-1.5 font-mono text-xs uppercase text-paper-dim hover:border-bear hover:text-bear"
        >
          Delete
        </button>
      </div>

      <div className="mt-8 grid gap-10 xl:grid-cols-[minmax(0,1fr)_420px]">
        <div className="min-w-0 space-y-8">
          <section aria-labelledby="captured-title">
            <h2 id="captured-title" className="font-mono text-xs uppercase tracking-[0.2em] text-signal">
              Narratives as captured
            </h2>
            <ul className="mt-3 divide-y divide-ink-700 border-y border-ink-700">
              {s.narratives.map((n) => (
                <li key={n.id} className="grid gap-2 py-4">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="font-mono text-xs text-paper-faint">{n.entities.map((e) => e.symbol).join(" ")}</span>
                    <Link href={`/narratives/${n.id}`} className="text-lg font-medium hover:text-signal">
                      {n.title}
                    </Link>
                    <FlagBadges flags={n.flags} />
                  </div>
                  <dl className="grid grid-cols-3 gap-4 font-mono text-xs tabular-nums sm:grid-cols-6">
                    {[
                      ["Attention 24h", String(n.metrics.attention), ""],
                      ["Sentiment", signed(n.metrics.sentiment), signalColor(n.metrics.sentiment)],
                      ["Shift", signed(n.metrics.sentiment_shift), ""],
                      ["Signal", signalLabel(n.daily_signal), signalColor(n.daily_signal, 0)],
                      ["Confidence", n.confidence.toFixed(2), ""],
                      ["Sources", Object.entries(n.source_mix).map(([k, v]) => `${k} ${v}`).join(" · ") || "—", ""],
                    ].map(([label, value, cls]) => (
                      <div key={label}>
                        <dt className="text-[10px] uppercase tracking-wider text-paper-faint">{label}</dt>
                        <dd className={cls}>{value}</dd>
                      </div>
                    ))}
                  </dl>
                </li>
              ))}
            </ul>
          </section>
          <section aria-labelledby="evidence-title">
            <h2 id="evidence-title" className="font-mono text-xs uppercase tracking-[0.2em] text-signal">
              Evidence as captured
            </h2>
            {s.narratives.map((n) => (
              <div key={n.id} className="mt-4">
                <h3 className="text-sm text-paper-dim">{n.title}</h3>
                <ul className="mt-2 divide-y divide-ink-800 border-y border-ink-800 text-sm">
                  {(s.evidence[n.id] ?? []).map((e) => (
                    <li key={e.id} className="grid gap-0.5 py-2">
                      <span className="font-mono text-[11px] text-paper-faint">
                        {utcStamp(e.published_at)} · {e.source_name} ·{" "}
                        <span className={signalColor(e.sentiment)}>{signed(e.sentiment)}</span>
                      </span>
                      <a href={e.url} target="_blank" rel="noreferrer" className="hover:text-signal">
                        {e.title ?? e.excerpt.slice(0, 160)}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </section>
        </div>
        <aside aria-label="Thesis and notes">
          <NotesForm snapshot={s} />
        </aside>
      </div>
      <p className="mt-10 font-mono text-[11px] text-paper-faint">
        Captured metrics never change after saving. Research aid, not a trade recommendation.
      </p>
    </article>
  );
}
