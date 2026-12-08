"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { useSnapshotMutations } from "@/lib/api";

const FIELD = "w-full border border-ink-600 bg-ink-900 px-2 py-1.5 text-sm text-paper placeholder:text-paper-faint focus:border-signal";

/** Saves the narratives on screen, their evidence, and a thesis to the research notebook. */
export function SaveSnapshot({
  narrativeIds,
  defaultTitle,
  filters,
}: {
  narrativeIds: string[];
  defaultTitle: string;
  filters: Record<string, string>;
}) {
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState(defaultTitle);
  const [thesis, setThesis] = useState("");
  const [invalidation, setInvalidation] = useState("");
  const { create } = useSnapshotMutations();
  const router = useRouter();
  const formId = useId();

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        disabled={!narrativeIds.length}
        aria-expanded={false}
        aria-controls={formId}
        className="border border-signal px-3 py-1.5 font-mono text-xs uppercase tracking-wider text-signal hover:bg-signal hover:text-ink-950 disabled:opacity-40"
      >
        Save snapshot
      </button>
    );
  }
  return (
    <form
      id={formId}
      aria-label="Save snapshot"
      className="grid w-full max-w-xl gap-3 border border-ink-600 bg-ink-900/80 p-4"
      onSubmit={(event) => {
        event.preventDefault();
        create.mutate(
          { title, thesis, invalidation, notes: "", narrative_ids: narrativeIds, filters },
          { onSuccess: (snapshot) => router.push(`/notebook/${snapshot.id}`) },
        );
      }}
    >
      <p className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">
        Saves the current metrics and newest evidence for {narrativeIds.length} narrative{narrativeIds.length > 1 ? "s" : ""}.
      </p>
      <label className="grid gap-1 text-xs text-paper-dim">
        Title
        <input required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} className={FIELD} />
      </label>
      <label className="grid gap-1 text-xs text-paper-dim">
        Thesis
        <textarea rows={2} value={thesis} onChange={(e) => setThesis(e.target.value)} className={FIELD} placeholder="What do you expect, and why?" />
      </label>
      <label className="grid gap-1 text-xs text-paper-dim">
        Invalidation condition
        <textarea
          rows={2}
          value={invalidation}
          onChange={(e) => setInvalidation(e.target.value)}
          className={FIELD}
          placeholder="What would prove this wrong?"
        />
      </label>
      {create.isError && (
        <p role="alert" className="text-sm text-bear">
          {create.error.message}
        </p>
      )}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={create.isPending}
          className="border border-signal bg-signal px-3 py-1.5 font-mono text-xs uppercase text-ink-950 disabled:opacity-60"
        >
          {create.isPending ? "Saving…" : "Save to notebook"}
        </button>
        <button type="button" onClick={() => setOpen(false)} className="border border-ink-600 px-3 py-1.5 font-mono text-xs uppercase text-paper-dim">
          Cancel
        </button>
      </div>
    </form>
  );
}
