from coach import cache_contention, solve_disk


def test_contention_probe_queues_each_arm_and_measures_real_packing(tmp_path):
    result = cache_contention.run(solve_disk, tmp_path, 2)

    assert result["trials"] == 2
    assert set(result["summary"]) == {"before", "after"}
    for row in result["rows"]:
        assert set(row["order"]) == {"before", "after"}
        for measured in row["measurements"].values():
            assert measured["pack_ms"] > 0
            assert measured["revision_read_ms"] >= 0
