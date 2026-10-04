from datetime import UTC, date, datetime

from sqlalchemy import func, select

from tradinglab_analysis.sentiment import LexiconScorer
from tradinglab_connectors.base import TransientError
from tradinglab_connectors.finnhub import FinnhubAdapter
from tradinglab_connectors.replay import replay_client
from tradinglab_database.models import AnalysisResult, ContentItem, MetricBucket, Narrative, PriceBar
from tradinglab_database.session import session_scope
from tradinglab_worker.jobs import aggregate, analyze_pending, fetch_prices, ingest_source

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)
SCORER = LexiconScorer()


class DownProvider:
    name = "down"

    def daily_closes(self, symbol, start, end):
        raise TransientError("network blocked")


def snapshot(settings):
    with session_scope(settings.database_url) as s:
        buckets = s.execute(
            select(
                MetricBucket.narrative_id,
                MetricBucket.bucket_start,
                MetricBucket.source_kind,
                MetricBucket.volume,
                MetricBucket.weighted_sentiment,
            ).order_by(MetricBucket.narrative_id, MetricBucket.bucket_start)
        ).all()
        narratives = s.execute(select(Narrative.id, Narrative.title).order_by(Narrative.id)).all()
    return narratives, buckets


def run(settings):
    adapter = FinnhubAdapter(replay_client(settings.fixtures_dir, "news:finnhub"), "key", now=NOW)
    ingest_source("news:finnhub", settings, adapter, NOW)
    analyzed = analyze_pending(settings, SCORER)
    count = aggregate(settings, SCORER, NOW)
    return analyzed, count


def test_pipeline_produces_reproducible_traceable_narratives(settings):
    analyzed, count = run(settings)
    assert analyzed == 33 and count >= 8
    first = snapshot(settings)
    assert run(settings) == (0, count)  # nothing new to analyse; same narratives
    assert snapshot(settings) == first
    with session_scope(settings.database_url) as s:
        assert s.scalar(select(func.count()).select_from(AnalysisResult)) == 33
        versions = set(s.scalars(select(MetricBucket.analysis_version)))
        assert versions == {"p2+lex-1"}
    ids = [n for n, _ in first[0]]
    assert {"nvda", "tsla", "aapl", "fed"} <= set(ids)


def test_changed_item_is_reanalysed(settings):
    run(settings)
    with session_scope(settings.database_url) as s:
        item = s.scalars(select(ContentItem).where(ContentItem.title.like("Nvidia shares jump%"))).one()
        item.title = item.text = "Nvidia shares plunge as Blackwell orders are cancelled"
        item.updated_at = func.now()
    assert analyze_pending(settings, SCORER) == 1
    with session_scope(settings.database_url) as s:
        result = s.scalars(select(AnalysisResult).where(AnalysisResult.content_item_id == item.id)).one()
        assert result.sentiment_label == -1


def test_prices_fall_back_to_fixtures_when_provider_is_down(settings):
    used = fetch_prices(settings, DownProvider(), NOW)
    assert set(used.values()) == {"fixture"} and "BTC-USD" in used
    with session_scope(settings.database_url) as s:
        assert s.scalar(
            select(PriceBar.close).where(PriceBar.symbol == "NVDA", PriceBar.day == date(2026, 10, 2))
        )
        before = s.scalar(select(func.count()).select_from(PriceBar))
    fetch_prices(settings, DownProvider(), NOW)
    with session_scope(settings.database_url) as s:
        assert s.scalar(select(func.count()).select_from(PriceBar)) == before
