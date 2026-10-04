# Source policies

A connector may be enabled only after its policy page answers every question below.
`tradinglab_connectors.registry.build_adapter` refuses sources without an adapter, and
catalog entries for Reddit and X ship with `enabled=False`.

1. Access method (official API, RSS/Atom, licensed feed) and credentials required.
2. Terms of use, redistribution rights, and attribution requirements.
3. What may be stored (full text, excerpt, metadata only) and for how long.
4. Edit/deletion handling: how removed content is detected and purged.
5. Rate limits and the backoff policy the adapter applies.
6. Cursor semantics and the overlap used to tolerate late-arriving items.

| Source | Status | Policy |
| --- | --- | --- |
| GDELT DOC 2.0 | Enabled | [gdelt.md](gdelt.md) |
| Reddit communities | Disabled: policy pending (Slice 5) | — |
| X accounts | Disabled: policy pending (Slice 5) | — |
