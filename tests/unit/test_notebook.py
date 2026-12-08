"""Research notebook against the prototype data set (in-memory notebook)."""


def create(client, **overrides):
    body = {
        "title": "Robotaxi scrutiny vs. AI capex",
        "narrative_ids": ["tsla-robotaxi-scrutiny", "nvda-blackwell-demand"],
        "thesis": "Regulatory risk is priced in; AI demand is not.",
        "invalidation": "NHTSA widens the probe to a recall.",
        "filters": {"time_range": "7d"},
        **overrides,
    }
    return client.post("/api/snapshots", json=body)


def test_snapshot_captures_metrics_and_evidence(fixture_client):
    response = create(fixture_client)
    assert response.status_code == 201
    snap = response.json()
    assert snap["symbols"] == ["TSLA", "NVDA"]
    assert [n["id"] for n in snap["narratives"]] == snap["narrative_ids"]
    assert 0 < len(snap["evidence"]["tsla-robotaxi-scrutiny"]) <= 10
    live = fixture_client.get("/api/narratives/tsla-robotaxi-scrutiny").json()
    assert snap["narratives"][0]["metrics"] == live["metrics"]

    listed = fixture_client.get("/api/snapshots").json()["items"]
    assert listed[0]["id"] == snap["id"] and "narratives" not in listed[0]


def test_notes_are_editable_but_captured_state_is_not(fixture_client):
    snap = create(fixture_client).json()
    patched = fixture_client.patch(
        f"/api/snapshots/{snap['id']}",
        json={"notes": "Watch deliveries.", "narratives": [], "created_at": "2000-01-01T00:00:00Z"},
    ).json()
    assert patched["notes"] == "Watch deliveries." and patched["thesis"] == snap["thesis"]
    assert patched["narratives"] == snap["narratives"] and patched["created_at"] == snap["created_at"]
    assert patched["updated_at"] >= snap["updated_at"]


def test_export_is_a_markdown_report_without_advice(fixture_client):
    snap = create(fixture_client, title="Pipes | in title").json()
    response = fixture_client.get(f"/api/snapshots/{snap['id']}/export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "attachment" in response.headers["content-disposition"]
    text = response.text
    assert text.startswith("# Pipes | in title")
    assert "not a trade recommendation" in text
    assert "## Invalidation condition\n\nNHTSA widens the probe to a recall." in text
    assert "| Robotaxi rollout meets regulator scrutiny | TSLA" in text
    assert "](https://" in text  # evidence links back to the original source


def test_snapshot_errors(fixture_client):
    assert create(fixture_client, narrative_ids=[]).status_code == 422
    assert create(fixture_client, narrative_ids=["a", "b", "c", "d", "e"]).status_code == 422
    missing = create(fixture_client, narrative_ids=["does-not-exist"])
    assert missing.status_code == 404 and "Narrative" in missing.json()["error"]["message"]
    gone = fixture_client.get("/api/snapshots/nope")
    assert gone.status_code == 404 and gone.json()["error"]["message"] == "Snapshot 'nope' does not exist"
    snap = create(fixture_client).json()
    assert fixture_client.delete(f"/api/snapshots/{snap['id']}").status_code == 204
    assert fixture_client.delete(f"/api/snapshots/{snap['id']}").status_code == 404
