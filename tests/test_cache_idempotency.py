from odds.weather.cache import NOAACache


def test_cache_idempotency(tmp_path) -> None:
    cache = NOAACache(str(tmp_path / "cache.db"))
    rows = [("2026-02-19", 60.0), ("2026-02-20", 61.0)]
    first = cache.upsert_values("GHCND:TEST", "TMAX", rows)
    second = cache.upsert_values("GHCND:TEST", "TMAX", rows)

    assert first == 2
    assert second == 0
