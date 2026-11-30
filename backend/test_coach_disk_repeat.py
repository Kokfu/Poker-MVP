from coach.disk_repeat import summarize


def test_repeat_summary_keeps_cold_and_repeat_samples_paired():
    rows = [
        {"street": "turn", "cold_ms": 200, "repeat_ms": 50, "disk_hits": 1},
        {"street": "turn", "cold_ms": 100, "repeat_ms": 100, "disk_hits": 0},
        {"street": "river", "cold_ms": 300, "repeat_ms": 60, "disk_hits": 2},
    ]
    result = summarize(rows)

    assert result["turn"] == {
        "spots": 2, "repeats_with_disk_hits": 1,
        "cold_ms": {"median": 150, "p95": 200}, "repeat_ms": {"median": 75, "p95": 100},
    }
    assert result["river"]["repeats_with_disk_hits"] == 1
