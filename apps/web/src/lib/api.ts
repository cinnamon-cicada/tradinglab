import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";
import type { components, operations } from "./api-types";

export type Schemas = components["schemas"];
export type NarrativeSummary = Schemas["NarrativeSummary"];
export type NarrativeDetail = Schemas["NarrativeDetail"];
export type TimelineBucket = Schemas["TimelineBucket"];
export type EvidenceItem = Schemas["EvidenceItem"];
export type DataFlag = Schemas["DataFlag"];
export type TimeRange = Schemas["TimeRange"];
export type RankMetric = Schemas["RankMetric"];
export type MarketOverview = Schemas["MarketOverview"];
export type TickerItem = Schemas["TickerItem"];
export type MarketRange = "7d" | "30d";
export type SignalParams = NonNullable<operations["signals_api_signals_get"]["parameters"]["query"]>;

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

type Query = Record<string, string | number | null | undefined>;

async function get<T>(path: string, query: Query = {}): Promise<T> {
  const url = new URL(path, API_URL);
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
  }
  let response: Response;
  try {
    response = await fetch(url);
  } catch {
    throw new ApiError(0, "unreachable", "The research API is unreachable.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const envelope = body as Schemas["ErrorEnvelope"] | null;
    throw new ApiError(response.status, envelope?.error.code ?? "unknown", envelope?.error.message ?? response.statusText);
  }
  return body as T;
}

export function useSignals(params: SignalParams) {
  return useInfiniteQuery({
    queryKey: ["signals", params],
    queryFn: ({ pageParam }) => get<Schemas["SignalsResponse"]>("/api/signals", { ...params, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });
}

export function useNarrative(id: string) {
  return useQuery({
    queryKey: ["narrative", id],
    queryFn: () => get<NarrativeDetail>(`/api/narratives/${encodeURIComponent(id)}`),
  });
}

export function useTimeline(id: string, timeRange: TimeRange) {
  return useQuery({
    queryKey: ["timeline", id, timeRange],
    queryFn: () =>
      get<Schemas["TimelineResponse"]>(`/api/narratives/${encodeURIComponent(id)}/timeline`, { time_range: timeRange }),
    placeholderData: keepPreviousData,
  });
}

export function useEvidence(id: string, before: string | undefined) {
  return useInfiniteQuery({
    queryKey: ["evidence", id, before],
    queryFn: ({ pageParam }) =>
      get<Schemas["EvidenceResponse"]>(`/api/narratives/${encodeURIComponent(id)}/evidence`, {
        before,
        cursor: pageParam,
        limit: 8,
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
  });
}

export function useSourceHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: () => get<Schemas["SourceHealthResponse"]>("/api/sources/health"),
    refetchInterval: 30_000,
  });
}

export function useMarket(timeRange: MarketRange, symbol?: string) {
  return useQuery({
    queryKey: ["market", timeRange, symbol ?? ""],
    queryFn: () => get<MarketOverview>("/api/market", { time_range: timeRange, symbol }),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });
}
