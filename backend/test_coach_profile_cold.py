from coach import profile_cold


def test_nested_component_time_is_charged_once(monkeypatch):
    timestamps = iter((10.0, 12.0, 18.0, 20.0))
    monkeypatch.setattr(profile_cold, "perf_counter", lambda: next(timestamps))
    clock = profile_cold.ComponentClock()
    inner = clock.wrap("locks", lambda: "fitted")
    outer = clock.wrap("CFR", inner)

    assert outer() == "fitted"
    assert clock.seconds == {"locks": 6.0, "CFR": 4.0}


def test_profile_sample_is_repeatable_and_balanced_by_street():
    streets = ("turn", "river")
    fixture = {"spots": [{"id": f"{street}-{index}"} for street in streets for index in range(16)]}
    sample = profile_cold.sampled_spots(fixture, streets, 12)

    assert sample == profile_cold.sampled_spots(fixture, streets, 12)
    assert len({spot["id"] for _, spot in sample}) == 24
    assert [street for street, _ in sample] == ["turn"] * 12 + ["river"] * 12


def test_timing_speedup_uses_paired_ratios():
    rows = [{"street": "river", "milliseconds": {"before": a, "candidate": b}}
            for a, b in ((10, 5), (20, 30), (100, 60))]
    summary = profile_cold.summarize_timings(rows, ("before", "candidate"), ("river",))

    assert summary["river"]["candidate"] == {
        "median_ms": 30, "p95_ms": 60, "median_speedup_percent": 40,
    }
