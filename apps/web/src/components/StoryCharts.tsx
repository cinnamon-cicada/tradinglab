"use client";

import { useMemo } from "react";
import type { TimelineBucket } from "@/lib/api";
import { CHART_TOKENS as T, EChart } from "./EChart";

type Props = {
  buckets: TimelineBucket[];
  bucket: "hour" | "day";
  selected: number;
  baselineSentiment: number;
  onSelect: (index: number) => void;
};

/** Price, attention (split by sentiment class), and sentiment on one synchronised time axis. */
export function StoryCharts({ buckets, bucket, selected, baselineSentiment, onSelect }: Props) {
  const option = useMemo(() => {
    const labels = buckets.map((b) => {
      const d = new Date(b.start);
      return bucket === "day"
        ? d.toISOString().slice(5, 10)
        : `${d.toISOString().slice(5, 10)} ${d.toISOString().slice(11, 13)}h`;
    });
    const axis = (gridIndex: number, show: boolean) => ({
      type: "category",
      gridIndex,
      data: labels,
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
    const cursor = {
      silent: true,
      symbol: "none",
      lineStyle: { color: T.signal, width: 1.5 },
      label: { show: false },
      data: [{ xAxis: selected }],
    };
    // Sparse series would vanish as unconnected single points, so draw markers for them.
    const sparse = buckets.filter((b) => b.sentiment != null).length < buckets.length * 0.3;
    return {
      backgroundColor: "transparent",
      textStyle: { fontFamily: T.mono },
      axisPointer: { link: [{ xAxisIndex: "all" }], lineStyle: { color: T.paper, opacity: 0.4 } },
      tooltip: {
        trigger: "axis",
        backgroundColor: T.ink,
        borderColor: T.grid,
        textStyle: { color: T.paper, fontFamily: T.mono, fontSize: 11 },
      },
      legend: {
        top: 0,
        right: 0,
        textStyle: { color: T.axis },
        data: ["Price", "Bullish", "Neutral", "Bearish", "Sentiment"],
      },
      grid: [
        { left: 56, right: 16, top: 32, height: "24%" },
        { left: 56, right: 16, top: "38%", height: "24%" },
        { left: 56, right: 16, top: "70%", height: "20%" },
      ],
      xAxis: [axis(0, false), axis(1, false), axis(2, true)],
      yAxis: [
        value(0, "Price", { scale: true }),
        value(1, "Items"),
        value(2, "Sentiment", { min: -1, max: 1, interval: 0.5 }),
      ],
      dataZoom: [{ type: "inside", xAxisIndex: [0, 1, 2] }],
      series: [
        {
          name: "Price",
          type: "line",
          xAxisIndex: 0,
          yAxisIndex: 0,
          showSymbol: false,
          connectNulls: true,
          data: buckets.map((b) => b.price_close),
          lineStyle: { color: T.paper, width: 1.5 },
          itemStyle: { color: T.paper },
          markLine: cursor,
        },
        ...(["bullish", "neutral", "bearish"] as const).map((key) => ({
          name: key[0].toUpperCase() + key.slice(1),
          type: "bar",
          stack: "volume",
          xAxisIndex: 1,
          yAxisIndex: 1,
          barCategoryGap: "20%",
          data: buckets.map((b) => b[key]),
          itemStyle: { color: { bullish: T.bull, neutral: T.neutral, bearish: T.bear }[key], opacity: 0.85 },
          ...(key === "bullish" ? { markLine: cursor } : {}),
        })),
        {
          name: "Sentiment",
          type: "line",
          xAxisIndex: 2,
          yAxisIndex: 2,
          showSymbol: sparse,
          symbolSize: 6,
          connectNulls: false,
          data: buckets.map((b) => b.sentiment),
          lineStyle: { color: T.signal, width: 1.5 },
          itemStyle: { color: T.signal },
          areaStyle: { color: T.signal, opacity: 0.08 },
          markLine: {
            ...cursor,
            data: [
              { xAxis: selected },
              { yAxis: baselineSentiment, lineStyle: { color: T.axis, type: "dashed" } },
            ],
          },
        },
      ],
    };
  }, [buckets, bucket, selected, baselineSentiment]);

  return (
    <EChart
      option={option}
      label="Synchronised price, attention, and sentiment charts. Use the time scrubber to select a point."
      className="h-[460px]"
      onClick={(p) => typeof p.dataIndex === "number" && onSelect(p.dataIndex)}
    />
  );
}
