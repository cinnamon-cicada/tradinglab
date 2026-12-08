# Source policies

A connector may be enabled only after its policy page answers every question below.
`tradinglab_connectors.registry.build_adapter` refuses sources without an adapter.
Reddit and X sources ship with `enabled=False`. Turn them on with
`uv run tradinglab-worker sources enable reddit|x|<source key>` once credentials are set.

1. Access method (official API, RSS/Atom, licensed feed) and credentials required.
2. Terms of use, redistribution rights, and attribution requirements.
3. What may be stored (full text, excerpt, metadata only) and for how long.
4. Edit/deletion handling: how removed content is detected and purged.
5. Rate limits and the backoff policy the adapter applies.
6. Cursor semantics and the overlap used to tolerate late-arriving items.

| Source | Status | Policy |
| --- | --- | --- |
| Finnhub | Enabled (primary news) | [finnhub.md](finnhub.md) |
| Alpha Vantage | Enabled (fallback news) | [alphavantage.md](alphavantage.md) |
| GDELT DOC 2.0 | Retired: headline-only; replaced by Finnhub | — |
| Reddit communities | Off by default; one source per community | [reddit.md](reddit.md) |
| X accounts | Off by default; one source per account | [x.md](x.md) |
