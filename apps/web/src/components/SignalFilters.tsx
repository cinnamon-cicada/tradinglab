import type { Schemas } from "@/lib/api";

type Filters = { time_range: string; rank_by: string; source: string; asset: string; min_diversity: string; view: string };

const VIEWS = [
  { value: "list", label: "List" },
  { value: "map", label: "Momentum map" },
  { value: "timeline", label: "Timeline" },
];

function Select({
  label,
  value,
  options,
  onChange,
  allLabel,
}: {
  label: string;
  value: string;
  options: Schemas["FilterOption"][];
  onChange: (value: string) => void;
  allLabel?: string;
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="border border-ink-600 bg-ink-900 px-2 py-1.5 text-sm text-paper hover:border-paper-faint"
      >
        {allLabel && <option value="">{allLabel}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
            {o.count != null ? ` (${o.count})` : ""}
          </option>
        ))}
      </select>
    </label>
  );
}

export function SignalFilters({
  filters,
  meta,
  onChange,
}: {
  filters: Filters;
  meta?: Schemas["FilterMetadata"];
  onChange: (patch: Partial<Filters>) => void;
}) {
  return (
    <div className="flex flex-wrap items-end gap-3 border-y border-ink-700 py-3">
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1 font-mono text-[10px] uppercase tracking-wider text-paper-faint">Window</legend>
        <div className="flex">
          {(meta?.time_ranges ?? [{ value: "24h", label: "24h" }]).map((r) => (
            <button
              key={r.value}
              aria-pressed={filters.time_range === r.value}
              onClick={() => onChange({ time_range: r.value })}
              className="-ml-px border border-ink-600 px-3 py-1.5 font-mono text-xs first:ml-0 aria-pressed:z-10 aria-pressed:border-signal aria-pressed:text-signal"
            >
              {r.label}
            </button>
          ))}
        </div>
      </fieldset>
      <Select label="Rank by" value={filters.rank_by} options={meta?.rank_metrics ?? []} onChange={(v) => onChange({ rank_by: v })} />
      <Select label="Source" value={filters.source} options={meta?.sources ?? []} allLabel="All sources" onChange={(v) => onChange({ source: v })} />
      <Select label="Asset" value={filters.asset} options={meta?.assets ?? []} allLabel="All assets" onChange={(v) => onChange({ asset: v })} />
      <label className="flex flex-col gap-1">
        <span className="font-mono text-[10px] uppercase tracking-wider text-paper-faint">
          Min. source diversity: <span className="text-paper">{filters.min_diversity}</span>
        </span>
        <input
          type="range"
          min={0}
          max={12}
          value={filters.min_diversity}
          onChange={(e) => onChange({ min_diversity: e.target.value })}
          className="w-40 accent-[var(--color-signal)]"
        />
      </label>
      <fieldset className="ml-auto flex flex-col gap-1">
        <legend className="mb-1 font-mono text-[10px] uppercase tracking-wider text-paper-faint">View</legend>
        <div className="flex">
          {VIEWS.map((v) => (
            <button
              key={v.value}
              aria-pressed={filters.view === v.value}
              onClick={() => onChange({ view: v.value })}
              className="-ml-px border border-ink-600 px-3 py-1.5 text-xs first:ml-0 aria-pressed:z-10 aria-pressed:border-signal aria-pressed:text-signal"
            >
              {v.label}
            </button>
          ))}
        </div>
      </fieldset>
    </div>
  );
}
