"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

export const CHART_TOKENS = {
  ink: "#07080a",
  grid: "#22262d",
  axis: "#8a857b",
  paper: "#f2ede3",
  signal: "#ffb000",
  bull: "#3ddc84",
  bear: "#ff5a4f",
  neutral: "#8c95a3",
  mono: "JetBrains Mono, ui-monospace, Menlo, monospace",
  // Categorical slots for comparison series, in fixed order (validated against the ink surface).
  series: ["#338ced", "#e24d8b", "#9887ef", "#00a888"],
};

function prefersReducedMotion() {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

type Props = {
  option: echarts.EChartsCoreOption;
  label: string;
  className?: string;
  onClick?: (params: echarts.ECElementEvent) => void;
};

export function EChart({ option, label, className = "h-80", onClick }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  const handlers = useRef({ onClick });
  handlers.current = { onClick };

  useEffect(() => {
    if (!ref.current) return;
    const instance = echarts.init(ref.current, undefined, { renderer: "canvas" });
    chart.current = instance;
    instance.on("click", (p) => handlers.current.onClick?.(p as echarts.ECElementEvent));
    const observer = new ResizeObserver(() => instance.resize());
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      instance.dispose();
    };
  }, []);

  useEffect(() => {
    chart.current?.setOption({ animation: !prefersReducedMotion(), ...option }, { notMerge: true });
  }, [option]);

  return <div ref={ref} role="img" aria-label={label} className={className} />;
}
