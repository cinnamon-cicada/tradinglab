"""Worker entry point.

tradinglab-worker run-once     run every job synchronously (local development)
tradinglab-worker sources enable|disable PREFIX
                               turn sources on or off, e.g. "reddit", "x:elonmusk"
tradinglab-worker schedule     enqueue the pipeline on a fixed interval via Redis
tradinglab-worker work         process queued jobs
"""

import argparse
import json
import logging
import time
from dataclasses import asdict

from redis import Redis
from rq import Queue, Worker

from tradinglab_core.settings import get_settings
from tradinglab_worker import jobs

QUEUE = "tradinglab"


def run_pipeline() -> dict:
    jobs.bootstrap()
    return {
        "ingest": [asdict(r) for r in jobs.ingest_news()],
        "social": [asdict(r) for r in jobs.ingest_social() if r.status != "disabled"],
        "analyzed": jobs.analyze_pending(),
        "narratives": jobs.aggregate(),
        "prices": jobs.fetch_prices(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="tradinglab-worker")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run-once")
    schedule = sub.add_parser("schedule")
    schedule.add_argument("--interval-minutes", type=int, default=60)
    sub.add_parser("work")
    sources = sub.add_parser("sources")
    sources.add_argument("action", choices=["enable", "disable"])
    sources.add_argument("prefix", help='source key or prefix: "reddit", "x", "reddit:stocks"')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # httpx logs full request URLs at INFO; Alpha Vantage requires its key in the query string.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = get_settings()

    if args.command == "sources":
        changed = jobs.set_sources_enabled(args.prefix, args.action == "enable")
        print("\n".join(changed) or f"no source matches {args.prefix!r}")
        return
    if args.command == "run-once":
        print(json.dumps(run_pipeline(), indent=2, default=str))
        return
    queue = Queue(QUEUE, connection=Redis.from_url(settings.redis_url))
    if args.command == "work":
        Worker([queue], connection=queue.connection).work()
        return
    while True:
        job = queue.enqueue(run_pipeline, job_timeout=1800)
        logging.info("enqueued pipeline job %s", job.id)
        time.sleep(args.interval_minutes * 60)
