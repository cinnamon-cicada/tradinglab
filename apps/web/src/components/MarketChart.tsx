"use client";

import { useMemo } from "react";
import type { MarketOverview } from "@/lib/api";
import { percent, signalLabel, signed } from "@/lib/format";
import { CHART_TOKENS as T, EChart } from "./EChart";

const BAND = 0.15;

/**
 * The main chart: benchmark close (top) over consolidated daily text sentiment (bottom).
 * Two panels share one time axis instead of one dual-axis plot, so neither scale is distorted.
 */
export function MarketChart({ market }: { market: MarketOverview }) {
  const option = useMemo(() => {
    const byDay = new Map(market.reaction.history.map((d) => [d.day, d]));
    const closes = new Map(market.closes.map((p) => [p.day, p.close]));
    const days = [...new Set([...closes.keys(), ...byDay.keys()])].sort();
    // Symmetric about zero and never tighter than the signal thresholds, so polarity stays readable.
    const peak = Math.max(BAND * 1.5, ...market.reaction.history.map((d) => Math.abs(d.sentiment_score)));
    const limit = Math.ceil(peak * 10) / 10;
    const color = (score: number) => (score > BAND ? T.bull : score < -BAND ? T.bear : T.neutral);
    const axis = (gridIndex: number, show: boolean) => ({
      type: "category",
      gridIndex,
      data: days,
      axisLabel: { show, color: T.axis, formatter: (d: string) => d.slice(5), hideOverlap: true },
      axisTick: { show: false },
      axisLine: { lineStyle: { color: T.grid } },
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
        formatter: (params: { dataIndex: number }[]) => {
          const day = days[params[0]?.dataIndex ?? 0];
          const row = byDay.get(day);
          const close = closes.get(day);
          const lines = [
            `<b>${day}</b>`,
            `${market.symbol} close ${close == null ? "—" : close.toFixed(2)}`,
            `return ${percent(row?.price_return, 2)}`,
          ];
          if (row) {
            lines.push(
              `sentiment ${signed(row.sentiment_score)} · ${signalLabel(row.sentiment_signal)}`,
              `${row.items} items`,
              row.agreement == null ? "no verdict" : row.agreement ? "✓ matched the move" : "✗ missed the move",
            );
          }
          return lines.join("<br/>");
        },
      },
      grid: [
        { left: 64, right: 24, top: 28, height: "52%" },
        { left: 64, right: 24, top: "68%", height: "22%" },
      ],
      xAxis: [axis(0, false), axis(1, true)],
      yAxis: [
        {
          type: "value",
          gridIndex: 0,
          scale: true,
          name: `${market.symbol} close`,
          nameTextStyle: { color: T.axis, align: "left" },
          splitLine: { lineStyle: { color: T.grid } },
          axisLabel: { color: T.axis },
        },
        {
          type: "value",
          gridIndex: 1,
          min: -limit,
          max: limit,
          interval: limit / 2,
          name: "Daily text sentiment",
          nameTextStyle: { color: T.axis, align: "left" },
          splitLine: { lineStyle: { color: T.grid } },
          axisLabel: { color: T.axis, formatter: (v: number) => signed(v) },
        },
      ],
      series: [
        {
          name: `${market.symbol} close`,
          type: "line",
          xAxisIndex: 0,
          yAxisIndex: 0,
          connectNulls: true,
          showSymbol: days.length <= 31,
          symbolSize: 8,
          data: days.map((d) => closes.get(d) ?? null),
          lineStyle: { color: T.paper, width: 2 },
          itemStyle: { color: T.paper, borderColor: T.ink, borderWidth: 2 },
        },
        {
          name: "Daily text sentiment",
          type: "bar",
          xAxisIndex: 1,
          yAxisIndex: 1,
          barMaxWidth: 28,
          data: days.map((d) => {
            const row = byDay.get(d);
            if (!row) return null;
            const score = row.sentiment_score;
            return {
              value: score,
              itemStyle: {
                color: color(score),
                borderRadius: score >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4],
              },
            };
          }),
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: T.axis, type: "dashed", opacity: 0.6 },
            label: { position: "insideEndTop", color: T.axis, fontSize: 10, formatter: (p: { value: number }) => (p.value > 0 ? "bullish" : "bearish") },
            data: [{ yAxis: BAND }, { yAxis: -BAND }],
          },
        },
      ],
    };
  }, [market]);

  return (
    <EChart
      option={option}
      label={`${market.name} daily close above consolidated daily text sentiment. The table below lists every day.`}
      className="h-[520px]"
    />
  );
}
