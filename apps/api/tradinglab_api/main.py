from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from tradinglab_api.notebook import (
    DatabaseNotebook,
    MemoryNotebook,
    NotebookStore,
    capture,
    revise,
    to_markdown,
)
from tradinglab_api.store import (
    RANGE_HOURS,
    FixtureStore,
    NotFoundError,
    ResearchStore,
    SignalQuery,
    coverage_flags,
    filter_metadata,
    paginate,
    rank_and_filter,
    rollup_daily,
)
from tradinglab_core.schemas import (
    DataFlag,
    EntitySearchResponse,
    ErrorEnvelope,
    EvidenceResponse,
    MarketOverview,
    NarrativeDetail,
    RankMetric,
    ResearchSnapshot,
    SignalsResponse,
    SnapshotCreate,
    SnapshotListResponse,
    SnapshotSummary,
    SnapshotUpdate,
    SourceHealthResponse,
    SourceKind,
    TimelineResponse,
    TimeRange,
)
from tradinglab_core.settings import Settings, get_settings

ERROR_RESPONSES = {
    400: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
}


def build_store(settings: Settings) -> ResearchStore:
    if settings.data_mode == "fixtures":
        return FixtureStore(settings.fixtures_dir / "prototype" / "dataset.json")
    from tradinglab_api.db_store import DatabaseStore

    return DatabaseStore(settings)


def error(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details}}
    return JSONResponse(status_code=status, content=body)


def build_notebook(settings: Settings) -> NotebookStore:
    if settings.data_mode == "fixtures":
        return MemoryNotebook()
    return DatabaseNotebook(settings.database_url)


def create_app(
    settings: Settings | None = None,
    store: ResearchStore | None = None,
    notebook: NotebookStore | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Tradinglab API", version="0.1.0")
    app.state.store = store or build_store(settings)
    app.state.notebook = notebook or build_notebook(settings)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"]
    )
    stale_after = timedelta(minutes=settings.stale_after_minutes)

    @app.exception_handler(NotFoundError)
    async def not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return error(404, "not_found", f"{exc.kind} '{exc.ident}' does not exist")

    @app.exception_handler(ValueError)
    async def bad_request(_: Request, exc: ValueError) -> JSONResponse:
        return error(400, "bad_request", str(exc))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error(422, "invalid_request", "Request parameters are invalid", {"errors": exc.errors()})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error(exc.status_code, "http_error", str(exc.detail))

    def get_store(request: Request) -> ResearchStore:
        return request.app.state.store

    def get_notebook(request: Request) -> NotebookStore:
        return request.app.state.notebook

    StoreDep = Annotated[ResearchStore, Depends(get_store)]
    NotebookDep = Annotated[NotebookStore, Depends(get_notebook)]

    @app.get("/api/signals", response_model=SignalsResponse, responses=ERROR_RESPONSES)
    def signals(
        store: StoreDep,
        time_range: TimeRange = TimeRange.h24,
        rank_by: RankMetric = RankMetric.attention,
        source: SourceKind | None = None,
        asset: str | None = None,
        language: str | None = None,
        min_diversity: Annotated[int, Query(ge=0)] = 0,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> SignalsResponse:
        query = SignalQuery(
            time_range, rank_by, source.value if source else None, asset, language, min_diversity
        )
        everything = store.narratives(query)
        page, next_cursor = paginate(rank_and_filter(everything, query), cursor, limit)
        now = store.now()
        flags = sorted({f for n in page for f in n.flags if f == DataFlag.partial})
        if any(now - n.metrics.last_seen_at > stale_after for n in page):
            flags.append(DataFlag.stale)
        return SignalsResponse(
            generated_at=now,
            window_start=now - timedelta(hours=RANGE_HOURS[time_range]),
            window_end=now,
            rank_by=rank_by,
            items=page,
            filters=filter_metadata(everything),
            flags=flags,
            next_cursor=next_cursor,
        )

    @app.get("/api/narratives/{narrative_id}", response_model=NarrativeDetail, responses=ERROR_RESPONSES)
    def narrative(narrative_id: str, store: StoreDep) -> NarrativeDetail:
        return store.narrative(narrative_id)

    @app.get(
        "/api/narratives/{narrative_id}/timeline", response_model=TimelineResponse, responses=ERROR_RESPONSES
    )
    def timeline(
        narrative_id: str, store: StoreDep, time_range: TimeRange = TimeRange.d7
    ) -> TimelineResponse:
        end = store.now()
        start = end - timedelta(hours=RANGE_HOURS[time_range])
        buckets = store.timeline(narrative_id, start, end)
        flags = coverage_flags(store, start, buckets, stale_after)
        daily = time_range == TimeRange.d30
        return TimelineResponse(
            narrative_id=narrative_id,
            bucket="day" if daily else "hour",
            buckets=rollup_daily(buckets) if daily else buckets,
            flags=flags,
        )

    @app.get(
        "/api/narratives/{narrative_id}/evidence", response_model=EvidenceResponse, responses=ERROR_RESPONSES
    )
    def evidence(
        narrative_id: str,
        store: StoreDep,
        before: datetime | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> EvidenceResponse:
        if before is not None and before.tzinfo is None:
            raise ValueError("'before' must include a time-zone offset")
        page, next_cursor = paginate(store.evidence(narrative_id, before), cursor, limit)
        return EvidenceResponse(narrative_id=narrative_id, items=page, next_cursor=next_cursor)

    @app.get("/api/entities/search", response_model=EntitySearchResponse, responses=ERROR_RESPONSES)
    def search_entities(store: StoreDep, q: Annotated[str, Query(min_length=1)]) -> EntitySearchResponse:
        needle = q.lower()
        hits = [e for e in store.entities() if needle in e.symbol.lower() or needle in e.name.lower()]
        return EntitySearchResponse(items=hits[:20])

    @app.get("/api/market", response_model=MarketOverview, responses=ERROR_RESPONSES)
    def market(store: StoreDep, time_range: Literal["7d", "30d"] = "30d") -> MarketOverview:
        days = RANGE_HOURS[TimeRange(time_range)] // 24
        return store.market(store.now().date() - timedelta(days=days - 1))

    @app.get("/api/sources/health", response_model=SourceHealthResponse)
    def sources_health(store: StoreDep) -> SourceHealthResponse:
        return SourceHealthResponse(generated_at=store.now(), items=store.source_health())

    @app.get("/api/snapshots", response_model=SnapshotListResponse)
    def list_snapshots(notebook: NotebookDep) -> SnapshotListResponse:
        fields = set(SnapshotSummary.model_fields)
        return SnapshotListResponse(
            items=[SnapshotSummary.model_validate(s.model_dump(include=fields)) for s in notebook.all()]
        )

    @app.post("/api/snapshots", response_model=ResearchSnapshot, status_code=201, responses=ERROR_RESPONSES)
    def create_snapshot(body: SnapshotCreate, store: StoreDep, notebook: NotebookDep) -> ResearchSnapshot:
        snapshot = capture(store, body, datetime.now(UTC))
        notebook.put(snapshot)
        return snapshot

    @app.get("/api/snapshots/{snapshot_id}", response_model=ResearchSnapshot, responses=ERROR_RESPONSES)
    def get_snapshot(snapshot_id: str, notebook: NotebookDep) -> ResearchSnapshot:
        return notebook.get(snapshot_id)

    @app.patch("/api/snapshots/{snapshot_id}", response_model=ResearchSnapshot, responses=ERROR_RESPONSES)
    def update_snapshot(snapshot_id: str, body: SnapshotUpdate, notebook: NotebookDep) -> ResearchSnapshot:
        snapshot = revise(notebook.get(snapshot_id), body, datetime.now(UTC))
        notebook.put(snapshot)
        return snapshot

    @app.delete("/api/snapshots/{snapshot_id}", status_code=204, responses=ERROR_RESPONSES)
    def delete_snapshot(snapshot_id: str, notebook: NotebookDep) -> Response:
        notebook.delete(snapshot_id)
        return Response(status_code=204)

    @app.get(
        "/api/snapshots/{snapshot_id}/export",
        response_class=PlainTextResponse,
        responses={200: {"content": {"text/markdown": {}}}, 404: {"model": ErrorEnvelope}},
    )
    def export_snapshot(snapshot_id: str, notebook: NotebookDep) -> PlainTextResponse:
        snapshot = notebook.get(snapshot_id)
        return PlainTextResponse(
            to_markdown(snapshot),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="tradinglab-{snapshot.id}.md"'},
        )

    return app


def app_factory() -> FastAPI:
    return create_app()
