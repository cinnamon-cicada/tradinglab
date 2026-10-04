export function Sparkline({ values, label, className = "" }: { values: number[]; label: string; className?: string }) {
  const max = Math.max(1, ...values);
  const width = 120;
  const height = 32;
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const points = values.map((v, i) => `${(i * step).toFixed(1)},${(height - (v / max) * (height - 2) - 1).toFixed(1)}`);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className={`h-8 w-28 ${className}`} role="img" aria-label={label}>
      <polyline points={`0,${height} ${points.join(" ")} ${width},${height}`} className="fill-signal/10 stroke-none" />
      <polyline points={points.join(" ")} className="fill-none stroke-signal" strokeWidth={1.5} />
    </svg>
  );
}
