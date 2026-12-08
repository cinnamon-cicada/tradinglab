import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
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
export type ResearchSnapshot = Schemas["ResearchSnapshot"];
export type SnapshotSummary = Schemas["SnapshotSummary"];
export type SnapshotCreate = Schemas["SnapshotCreate"];
export type SnapshotUpdate = Schemas["SnapshotUpdate"];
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

async function request<T>(method: string, path: string, query: Query = {}, body?: unknown): Promise<T> {
  const url = new URL(path, API_URL);
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
  }
  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "unreachable", "The research API is unreachable.");
  }
  const payload = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const envelope = payload as Schemas["ErrorEnvelope"] | null;
    throw new ApiError(response.status, envelope?.error.code ?? "unknown", envelope?.error.message ?? response.statusText);
  }
  return payload as T;
}

const get = <T,>(path: string, query: Query = {}) => request<T>("GET", path, query);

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
  return useQuery(narrativeQuery(id));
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

export function useMarket(timeRange: MarketRange) {
  return useQuery({
    queryKey: ["market", timeRange],
    queryFn: () => get<MarketOverview>("/api/market", { time_range: timeRange }),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });
}

const narrativeQuery = (id: string) => ({
  queryKey: ["narrative", id],
  queryFn: () => get<NarrativeDetail>(`/api/narratives/${encodeURIComponent(id)}`),
});

/** Detail and timeline for several narratives at once (Compare). */
export function useComparison(ids: string[], timeRange: TimeRange) {
  const narratives = useQueries({ queries: ids.map(narrativeQuery) });
  const timelines = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["timeline", id, timeRange],
      queryFn: () =>
        get<Schemas["TimelineResponse"]>(`/api/narratives/${encodeURIComponent(id)}/timeline`, { time_range: timeRange }),
      placeholderData: keepPreviousData,
    })),
  });
  return { narratives, timelines };
}

export function useSnapshots() {
  return useQuery({ queryKey: ["snapshots"], queryFn: () => get<Schemas["SnapshotListResponse"]>("/api/snapshots") });
}

export function useSnapshot(id: string) {
  return useQuery({
    queryKey: ["snapshot", id],
    queryFn: () => get<ResearchSnapshot>(`/api/snapshots/${encodeURIComponent(id)}`),
  });
}

export function useSnapshotMutations() {
  const client = useQueryClient();
  const settle = (snapshot?: ResearchSnapshot) => {
    client.invalidateQueries({ queryKey: ["snapshots"] });
    if (snapshot) client.setQueryData(["snapshot", snapshot.id], snapshot);
  };
  return {
    create: useMutation({
      mutationFn: (body: SnapshotCreate) => request<ResearchSnapshot>("POST", "/api/snapshots", {}, body),
      onSuccess: settle,
    }),
    update: useMutation({
      mutationFn: ({ id, patch }: { id: string; patch: SnapshotUpdate }) =>
        request<ResearchSnapshot>("PATCH", `/api/snapshots/${encodeURIComponent(id)}`, {}, patch),
      onSuccess: settle,
    }),
    remove: useMutation({
      mutationFn: (id: string) => request<null>("DELETE", `/api/snapshots/${encodeURIComponent(id)}`),
      onSuccess: () => settle(),
    }),
  };
}

export const snapshotExportUrl = (id: string) => new URL(`/api/snapshots/${encodeURIComponent(id)}/export`, API_URL).href;
