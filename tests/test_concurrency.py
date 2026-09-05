"""The composer's shared state is mutated from a threadpool; these guard the two race sites."""

import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

import compose  # noqa: E402
from compose import Composer  # noqa: E402


class Usage:
    input_tokens = 1000
    cache_read_input_tokens = 0
    output_tokens = 100


COST_PER_CALL = (1000 * compose.PRICE_IN + 100 * compose.PRICE_OUT) / 1_000_000


def composer(tmp_path: Path) -> Composer:
    """A Composer whose ledger and cache are scratch files, so tests never touch real spend."""
    compose.LEDGER_PATH = tmp_path / "spend.json"
    compose.CACHE_DIR = tmp_path / "cache"
    return Composer()


def run_all(threads: list[threading.Thread]) -> None:
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def test_concurrent_charges_are_all_recorded(tmp_path):
    """Read-modify-write on the ledger loses updates without a lock, and the cap never trips.

    Measured before the fix: 1 call recorded out of 50.
    """
    c = composer(tmp_path)
    n = 50
    run_all([threading.Thread(target=c._charge, args=(Usage(),)) for _ in range(n)])

    led = json.loads(compose.LEDGER_PATH.read_text())
    assert led["calls"] == n
    assert led["usd"] == round(n * COST_PER_CALL, 6)


def test_ledger_survives_a_corrupt_file(tmp_path):
    c = composer(tmp_path)
    compose.LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    compose.LEDGER_PATH.write_text("{ truncated")
    c._charge(Usage())
    assert json.loads(compose.LEDGER_PATH.read_text())["calls"] == 1


def test_concurrent_callers_for_one_key_produce_once(tmp_path, monkeypatch):
    """StrictMode's double effect, or two tabs, must not pay twice for the same question."""
    c = composer(tmp_path)
    monkeypatch.setattr(type(c), "available", property(lambda self: True))

    calls = []
    started = threading.Event()
    release = threading.Event()

    def produce():
        calls.append(1)
        started.set()
        release.wait(timeout=5)  # hold the slot open so the others must queue behind it
        return {"value": "composed"}

    results: list[dict | None] = [None] * 8
    threads = [
        threading.Thread(target=lambda i=i: results.__setitem__(i, c._memoize("k/one", produce)))
        for i in range(8)
    ]
    threads[0].start()
    started.wait(timeout=5)
    for t in threads[1:]:
        t.start()
    release.set()
    for t in threads:
        t.join(timeout=10)

    assert len(calls) == 1, f"produced {len(calls)} times, expected once"
    assert all(r == {"value": "composed"} for r in results)


def test_a_failed_production_does_not_wedge_the_key(tmp_path, monkeypatch):
    """If a call fails, the next caller must be able to try again rather than wait forever."""
    c = composer(tmp_path)
    monkeypatch.setattr(type(c), "available", property(lambda self: True))

    assert c._memoize("k/two", lambda: None) is None
    assert not c._inflight, "the key was left marked in-flight after a failure"
    assert c._memoize("k/two", lambda: {"value": "second attempt"}) == {"value": "second attempt"}
