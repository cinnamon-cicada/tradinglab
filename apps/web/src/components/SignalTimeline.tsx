"use client";

import { useMemo } from "react";
import type { NarrativeSummary } from "@/lib/api";
import { CHART_TOKENS as T, EChart } from "./EChart";

/** Heat strip of attention per narrative over the last 48 hours (6h buckets). */
export function SignalTimeline({ items }: { items: NarrativeSummary[] }) {
  const option = useMemo(() => {
    const buckets = items[0]?.sparkline.length ?? 0;
    const data = items.flatMap((n, row) => n.sparkline.map((v, col) => [col, row, v]));
    return {
      backgroundColor: "transparent",
      textStyle: { fontFamily: T.mono, color: T.axis },
      grid: { left: 240, right: 24, top: 8, bottom: 40 },
      tooltip: { backgroundColor: T.ink, borderColor: T.grid, textStyle: { color: T.paper } },
      xAxis: {
        type: "category",
        data: Array.from({ length: buckets }, (_, i) => `-${(buckets - i) * 6}h`),
        splitLine: { show: false },
      },
      yAxis: {
        type: "category",
        data: items.map((n) => n.title),
        inverse: true,
        axisLabel: { width: 220, overflow: "truncate", color: T.paper },
      },
      visualMap: {
        min: 0,
        max: Math.max(1, ...data.map((d) => d[2])),
        show: false,
        inRange: { color: [T.ink, "#4d3500", T.signal] },
      },
      series: [{ type: "heatmap", data, itemStyle: { borderColor: T.ink, borderWidth: 2 } }],
    };
  }, [items]);
  return <EChart option={option} label="Attention timeline per narrative" className="h-[520px]" />;
}
