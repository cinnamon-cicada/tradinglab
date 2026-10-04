"use client";

import { useRouter } from "next/navigation";
import { useMemo } from "react";
import type { NarrativeSummary } from "@/lib/api";
import { CHART_TOKENS as T, EChart } from "./EChart";

/** Velocity (x) against sentiment (y); bubble area tracks attention. */
export function MomentumMap({ items }: { items: NarrativeSummary[] }) {
  const router = useRouter();
  const option = useMemo(() => {
    const maxAttention = Math.max(1, ...items.map((n) => n.metrics.attention));
    return {
      backgroundColor: "transparent",
      textStyle: { fontFamily: T.mono, color: T.axis },
      grid: { left: 56, right: 24, top: 24, bottom: 48 },
      tooltip: {
        backgroundColor: T.ink,
        borderColor: T.grid,
        textStyle: { color: T.paper },
        formatter: (p: { data: { name: string; value: number[] } }) =>
          `${p.data.name}<br/>velocity ${(p.data.value[0] * 100).toFixed(0)}% · sentiment ${p.data.value[1].toFixed(2)}`,
      },
      xAxis: {
        name: "Attention velocity",
        nameLocation: "middle",
        nameGap: 30,
        axisLabel: { formatter: (v: number) => `${Math.round(v * 100)}%` },
        splitLine: { lineStyle: { color: T.grid } },
      },
      yAxis: { name: "Sentiment", min: -1, max: 1, splitLine: { lineStyle: { color: T.grid } } },
      series: [
        {
          type: "scatter",
          data: items.map((n) => ({
            id: n.id,
            name: n.title,
            value: [n.metrics.velocity, n.metrics.sentiment],
            symbolSize: 12 + 44 * Math.sqrt(n.metrics.attention / maxAttention),
            itemStyle: {
              color: n.metrics.sentiment > 0.15 ? T.bull : n.metrics.sentiment < -0.15 ? T.bear : T.neutral,
              opacity: 0.75,
              borderColor: T.paper,
              borderWidth: 0.5,
            },
            label: { show: true, formatter: n.entities[0]?.symbol, position: "top", color: T.paper, fontFamily: T.mono },
          })),
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: T.signal, type: "dashed", opacity: 0.4 },
            data: [{ xAxis: 0 }, { yAxis: 0 }],
          },
        },
      ],
    };
  }, [items]);

  return (
    <div>
      <EChart
        option={option}
        label="Momentum versus sentiment map of narratives"
        className="h-[520px]"
        onClick={(p) => router.push(`/narratives/${(p.data as { id: string }).id}`)}
      />
      <ul className="sr-only">
        {items.map((n) => (
          <li key={n.id}>
            <a href={`/narratives/${n.id}`}>{n.title}</a>
          </li>
        ))}
      </ul>
    </div>
  );
}
