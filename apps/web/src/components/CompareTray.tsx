"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { MAX_COMPARE, useCompareTray } from "@/lib/compareTray";

/** Slim bar under the header listing pinned narratives, with a link to compare them. */
export function CompareTray() {
  const tray = useCompareTray();
  const pathname = usePathname();
  if (!tray.ids.length || pathname === "/compare") return null;
  return (
    <aside aria-label="Comparison tray" className="border-b border-ink-700 bg-ink-900/95">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-3 px-4 py-2 md:px-8">
        <span className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">
          Compare {tray.ids.length}/{MAX_COMPARE}
        </span>
        <ul className="flex flex-wrap gap-1.5">
          {tray.ids.map((id) => (
            <li key={id} className="flex items-center border border-ink-600 font-mono text-xs">
              <Link href={`/narratives/${id}`} className="px-2 py-0.5 hover:text-signal">
                {id}
              </Link>
              <button
                type="button"
                onClick={() => tray.toggle(id)}
                aria-label={`Remove ${id} from comparison`}
                className="border-l border-ink-600 px-1.5 py-0.5 text-paper-faint hover:text-bear"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        <Link
          href={`/compare?ids=${tray.ids.join(",")}`}
          className="ml-auto border border-signal px-3 py-1 font-mono text-xs uppercase text-signal hover:bg-signal hover:text-ink-950"
        >
          Compare →
        </Link>
      </div>
    </aside>
  );
}
