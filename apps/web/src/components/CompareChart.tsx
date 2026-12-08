"use client";

import { useMemo } from "react";
import type { NarrativeDetail, TimelineBucket } from "@/lib/api";
import { CHART_TOKENS as T, EChart } from "./EChart";

export type CompareSeries = { narrative: NarrativeDetail; buckets: TimelineBucket[] };
export type Scale = "raw" | "indexed";

/**
 * Attention and sentiment for up to four narratives on one shared time axis.
 * Hover is synchronised across both panels, and the slider selects the time window for both.
 * ``indexed`` shows attention as a share of each narrative's own peak, so a quiet narrative's
 * shape stays visible next to a loud one.
 */
export function CompareChart({ series, bucket, scale }: { series: CompareSeries[]; bucket: "hour" | "day"; scale: Scale }) {
  const option = useMemo(() => {
    const starts = [...new Set(series.flatMap((s) => s.buckets.map((b) => b.start)))].sort();
    const labels = starts.map((iso) => {
      const d = new Date(iso).toISOString();
      return bucket === "day" ? d.slice(5, 10) : `${d.slice(5, 10)} ${d.slice(11, 13)}h`;
    });
    const rows = series.map((s) => {
      const byStart = new Map(s.buckets.map((b) => [b.start, b]));
      const peak = Math.max(1, ...s.buckets.map((b) => b.volume));
      return {
        name: s.narrative.entities[0]?.symbol ?? s.narrative.id,
        attention: starts.map((t) => {
          const v = byStart.get(t)?.volume ?? 0;
          return scale === "indexed" ? Math.round((v / peak) * 100) : v;
        }),
        sentiment: starts.map((t) => byStart.get(t)?.sentiment ?? null),
      };
    });
    const axis = (gridIndex: number, show: boolean) => ({
      type: "category",
      gridIndex,
      data: labels,
      boundaryGap: false,
      axisLabel: { show, color: T.axis, hideOverlap: true },
      axisTick: { show: false },
      axisLine: { lineStyle: { color: T.grid } },
    });
    const value = (gridIndex: number, name: string, extra: object = {}) => ({
      type: "value",
      gridIndex,
      name,
      nameTextStyle: { color: T.axis, align: "left" },
      splitLine: { lineStyle: { color: T.grid } },
      axisLabel: { color: T.axis },
      ...extra,
    });
    const line = (r: (typeof rows)[number], i: number, key: "attention" | "sentiment", grid: number) => ({
      name: r.name,
      type: "line",
      xAxisIndex: grid,
      yAxisIndex: grid,
      data: r[key],
      showSymbol: false,
      symbolSize: 8,
      connectNulls: key === "sentiment",
      lineStyle: { width: 2, color: T.series[i] },
      itemStyle: { color: T.series[i], borderColor: T.ink, borderWidth: 2 },
      emphasis: { focus: "series" },
      // Direct label at the line's end so identity never rests on colour alone.
      endLabel: { show: true, formatter: r.name, color: T.paper, fontFamily: T.mono, fontSize: 11 },
    });
    return {
      backgroundColor: "transparent",
      textStyle: { fontFamily: T.mono },
      axisPointer: { link: [{ xAxisIndex: "all" }], lineStyle: { color: T.paper, opacity: 0.4 } },
      tooltip: {
        trigger: "axis",
        backgroundColor: T.ink,
        borderColor: T.grid,
        textStyle: { color: T.paper, fontFamily: T.mono, fontSize: 11 },
        valueFormatter: (v: number | null) => (v == null ? "—" : String(Math.round(v * 1000) / 1000)),
      },
      legend: { top: 0, right: 0, textStyle: { color: T.axis }, data: rows.map((r) => r.name) },
      grid: [
        { left: 56, right: 64, top: 32, height: "36%" },
        { left: 56, right: 64, top: "52%", height: "28%" },
      ],
      xAxis: [axis(0, false), axis(1, true)],
      yAxis: [
        value(0, scale === "indexed" ? "Attention, % of own peak" : "Attention (items)", scale === "indexed" ? { max: 100 } : {}),
        value(1, "Sentiment", { min: -1, max: 1, interval: 0.5 }),
      ],
      dataZoom: [
        { type: "inside", xAxisIndex: [0, 1] },
        {
          type: "slider",
          xAxisIndex: [0, 1],
          bottom: 8,
          height: 18,
          borderColor: T.grid,
          textStyle: { color: T.axis },
          fillerColor: "rgba(255,176,0,0.12)",
          handleStyle: { color: T.signal },
          dataBackground: { lineStyle: { color: T.axis }, areaStyle: { color: T.grid } },
        },
      ],
      series: rows.flatMap((r, i) => [
        line(r, i, "attention", 0),
        {
          ...line(r, i, "sentiment", 1),
          endLabel: { show: false },
          ...(i === 0
            ? {
                markLine: {
                  silent: true,
                  symbol: "none",
                  label: { show: false },
                  lineStyle: { color: T.axis, type: "dashed" },
                  data: [{ yAxis: 0.15 }, { yAxis: -0.15 }],
                },
              }
            : {}),
        },
      ]),
    };
  }, [series, bucket, scale]);

  return (
    <EChart
      option={option}
      label="Attention and sentiment of the compared narratives on one time axis. The table below lists the same figures."
      className="h-[480px]"
    />
  );
}
