"""
F4 (formal/findings.json) — result_cache.put() disk write atomicity.

Suspected 2026-10-29 (CANDIDATES C4), reproduced and fixed 2026-11-26: put() used Path.write_text(),
which truncates <key>.json and then writes it; a concurrent reader (another worker process reading the
shared logs/result_cache directory) could observe an empty or partial file, and a crash mid-write left
a corrupt entry in place of the previous valid one. Fix: temp file + fsync + os.replace.
"""
import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


@pytest.fixture
def cache(tmp_path, monkeypatch):
    from core import result_cache
    monkeypatch.setenv("TRUTHLENS_RESULT_CACHE_DIR", str(tmp_path / "rc"))
    monkeypatch.setattr(result_cache, "_ENABLED", True)
    result_cache._MEM.clear()
    yield result_cache
    result_cache._MEM.clear()


def test_F4_concurrent_reader_never_sees_a_torn_file(cache, tmp_path):
    """A reader that bypasses the in-process memory layer (= another worker process) must only ever
    see complete JSON documents while the entry is being rewritten."""
    key = "k" * 64
    big = {"verdict": "REAL", "blob": ["x" * 1000] * 3000}   # ~3 MB → wide write window
    cache.put(key, big)
    f = tmp_path / "rc" / f"{key}.json"
    assert f.exists()

    stop = threading.Event()
    torn, reads = [], [0]

    def reader():
        while not stop.is_set():
            try:
                raw = f.read_bytes()
            except FileNotFoundError:
                torn.append("missing")
                continue
            reads[0] += 1
            try:
                doc = json.loads(raw)
                if len(doc.get("blob", [])) != 3000:
                    torn.append("short")
            except Exception:
                torn.append(f"invalid json ({len(raw)} bytes)")

    t = threading.Thread(target=reader)
    t.start()
    try:
        for i in range(60):
            big["i"] = i
            cache.put(key, big)
    finally:
        stop.set()
        t.join()
    assert reads[0] > 0
    assert not torn, f"{len(torn)}/{reads[0]} reads saw a torn cache file, e.g. {torn[:3]}"


def test_F4_failed_write_keeps_previous_entry_and_leaves_no_partial_file(cache, tmp_path, monkeypatch):
    key = "c" * 64
    cache.put(key, {"verdict": "REAL", "n": 1})
    f = tmp_path / "rc" / f"{key}.json"
    before = f.read_bytes()

    import builtins
    real_open = builtins.open

    class Exploding:
        """File object whose write() stores half of the data and then fails (disk full / crash)."""

        def __init__(self, fh):
            self._fh = fh

        def write(self, data):
            self._fh.write(data[: len(data) // 2])
            self._fh.flush()
            raise OSError(28, "No space left on device")

        def __getattr__(self, name):
            return getattr(self._fh, name)

        def __enter__(self):
            self._fh.__enter__()
            return self

        def __exit__(self, *exc):
            return self._fh.__exit__(*exc)

    def exploding_open(file, mode="r", *a, **kw):
        fh = real_open(file, mode, *a, **kw)
        if "w" in mode and str(tmp_path / "rc") in str(file):
            return Exploding(fh)
        return fh

    monkeypatch.setattr(builtins, "open", exploding_open)
    monkeypatch.setattr("io.open", exploding_open)
    cache.put(key, {"verdict": "FAKE", "n": 2, "pad": "y" * 5000})   # must not raise
    monkeypatch.undo()
    monkeypatch.setenv("TRUTHLENS_RESULT_CACHE_DIR", str(tmp_path / "rc"))

    assert f.read_bytes() == before, "a failed write corrupted the previously stored entry"
    assert json.loads(f.read_text(encoding="utf-8")) == {"verdict": "REAL", "n": 1}
    leftovers = [p.name for p in (tmp_path / "rc").iterdir() if p.name != f.name]
    assert leftovers == [], f"partial temp files left behind: {leftovers}"


def test_put_get_roundtrip_and_stats(cache):
    cache.put("a" * 64, {"verdict": "FAKE", "p_fake": 0.9})
    cache._MEM.clear()                       # force the disk path
    assert cache.get("a" * 64) == {"verdict": "FAKE", "p_fake": 0.9}
    assert cache.stats()["disk_entries"] == 1
    assert cache.clear() >= 1
    assert cache.get("a" * 64) is None
