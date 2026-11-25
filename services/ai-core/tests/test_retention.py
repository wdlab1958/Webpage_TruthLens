"""
T6 (2026-11-26) — personal-data retention and deletion.

Uploaded media (faces, voices) and everything derived from it must disappear after the configured
retention period, and on request per analysis. Covers core/retention.py, core/result_cache.purge,
core/minio_client.StorageClient.purge and the API surface (DELETE history, /admin/retention*).
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from api import server  # noqa: E402
from api.server import app  # noqa: E402
from core import retention, result_cache  # noqa: E402

client = TestClient(app)
DAY = 86400.0


def _touch(path, age_days, content=b"x" * 10):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    t = time.time() - age_days * DAY
    os.utime(path, (t, t))
    return path


@pytest.fixture
def store(tmp_path, monkeypatch):
    up, pdf, cache = tmp_path / "uploads", tmp_path / "pdf", tmp_path / "cache"
    for d in (up, pdf, cache):
        d.mkdir()
    monkeypatch.setenv("TRUTHLENS_RESULT_CACHE_DIR", str(cache))
    monkeypatch.setattr(result_cache, "_ENABLED", True)
    result_cache._MEM.clear()
    yield {"up": up, "pdf": pdf, "cache": cache, "tmp": tmp_path}
    result_cache._MEM.clear()


def test_default_policy_is_30_days_and_configurable(monkeypatch):
    for k in ("TRUTHLENS_RETENTION_DAYS", "TRUTHLENS_REPORT_RETENTION_DAYS", "TRUTHLENS_HISTORY_RETENTION_DAYS"):
        monkeypatch.delenv(k, raising=False)
    assert retention.retention_days() == 30 == retention.DEFAULT_RETENTION_DAYS
    assert retention.report_retention_days() == 365 and retention.history_retention_days() == 1095
    pol = retention.policy()
    assert pol["enabled"] is True and pol["report_retention_days"] == 365 and pol["history_retention_days"] == 1095
    monkeypatch.setenv("TRUTHLENS_REPORT_RETENTION_DAYS", "90")
    monkeypatch.setenv("TRUTHLENS_HISTORY_RETENTION_DAYS", "bogus")
    assert retention.report_retention_days() == 90 and retention.history_retention_days() == 1095
    monkeypatch.setenv("TRUTHLENS_RETENTION_DAYS", "7")
    assert retention.retention_days() == 7
    monkeypatch.setenv("TRUTHLENS_RETENTION_DAYS", "0")
    assert retention.policy()["enabled"] is False
    monkeypatch.setenv("TRUTHLENS_RETENTION_DAYS", "nonsense")
    assert retention.retention_days() == 30          # a typo must not silently disable deletion


def test_purge_expired_deletes_only_what_is_older_than_the_period(store):
    up, pdf, cache = store["up"], store["pdf"], store["cache"]
    old_media = _touch(up / "job-old_face.mp4", 31)
    old_tmp = _touch(up / "fp_1234_voice.wav", 45)
    new_media = _touch(up / "job-new_face.mp4", 29)
    old_report = _touch(up / "reports" / "job-old.pdf", 31)
    new_report = _touch(up / "reports" / "job-new.pdf", 1)
    old_pdf = _touch(pdf / "truthlens_face.mp4_20261001_000000.pdf", 40)
    new_pdf = _touch(pdf / "truthlens_face.mp4_20261120_000000.pdf", 2)
    result_cache.put("k" * 64, {"input_sha256": "old", "verdict": "FAKE"})
    result_cache.put("n" * 64, {"input_sha256": "new", "verdict": "REAL"})
    t = time.time() - 31 * DAY
    os.utime(cache / f"{'k' * 64}.json", (t, t))
    now = datetime.now()
    history = [{"id": "job-old", "created_at": (now - timedelta(days=31)).isoformat()},
               {"id": "job-new", "created_at": (now - timedelta(days=2)).isoformat()},
               {"id": "job-undated"}]

    rep = retention.purge_expired(up, pdf, history=history, cache_purge=result_cache.purge, days=30,
                                  report_days=30, history_days=30)

    assert not old_media.exists() and not old_tmp.exists() and not old_report.exists() and not old_pdf.exists()
    assert new_media.exists() and new_report.exists() and new_pdf.exists()
    assert result_cache.get("k" * 64) is None, "expired cache entry must be gone from disk AND memory"
    assert result_cache.get("n" * 64) == {"input_sha256": "new", "verdict": "REAL"}
    assert [h["id"] for h in history] == ["job-new", "job-undated"]
    assert rep["uploaded_media"] == 2 and rep["generated_reports"] == 2 and rep["result_cache"] == 1
    assert rep["history_removed"] == 1 and rep["bytes_freed"] == 40 and rep["errors"] == 0
    # idempotent
    again = retention.purge_expired(up, pdf, history=history, cache_purge=result_cache.purge, days=30,
                                    report_days=30, history_days=30)
    assert (again["uploaded_media"], again["generated_reports"], again["result_cache"], again["history_removed"]) \
        == (0, 0, 0, 0)


def test_purge_disabled_deletes_nothing(store):
    f = _touch(store["up"] / "job-old_face.mp4", 400)
    history = [{"id": "x", "created_at": "2020-01-01T00:00:00"}]
    rep = retention.purge_expired(store["up"], store["pdf"], history=history, cache_purge=result_cache.purge, days=0,
                                  report_days=0, history_days=0)
    assert rep["enabled"] is False and f.exists() and len(history) == 1


def test_each_category_has_its_own_period(store):
    """Defaults: media 30 d, reports 365 d, history 1095 d (docs/compliance/data_processing_record.md §5)."""
    up, pdf = store["up"], store["pdf"]
    media_40 = _touch(up / "job-1_face.mp4", 40)
    report_40 = _touch(up / "reports" / "job-1.pdf", 40)
    report_400 = _touch(up / "reports" / "job-0.pdf", 400)
    pdf_400 = _touch(pdf / "truthlens_x_20250101_000000.pdf", 400)
    now = datetime.now()
    history = [{"id": "h40", "created_at": (now - timedelta(days=40)).isoformat()},
               {"id": "h400", "created_at": (now - timedelta(days=400)).isoformat()},
               {"id": "h1100", "created_at": (now - timedelta(days=1100)).isoformat()}]
    rep = retention.purge_expired(up, pdf, history=history, days=30, report_days=365, history_days=1095)
    assert not media_40.exists(), "media older than 30 days is deleted"
    assert report_40.exists() and not report_400.exists() and not pdf_400.exists()
    assert [h["id"] for h in history] == ["h40", "h400"]
    assert (rep["uploaded_media"], rep["generated_reports"], rep["history_removed"]) == (1, 2, 1)
    # disabling one category leaves the others active
    media2 = _touch(up / "job-2_face.mp4", 40)
    report2 = _touch(up / "reports" / "job-2.pdf", 400)
    retention.purge_expired(up, pdf, history=history, days=0, report_days=365, history_days=1095)
    assert media2.exists() and not report2.exists()


def test_purge_does_not_follow_symlinks_out_of_the_upload_dir(store):
    outside = _touch(store["tmp"] / "outside" / "keep.txt", 100)
    os.symlink(outside, store["up"] / "job-link_keep.txt")
    retention.purge_expired(store["up"], store["pdf"], days=30)
    assert outside.exists()


def test_purge_job_removes_media_reports_cache_and_nothing_else(store):
    up, pdf = store["up"], store["pdf"]
    mine = [_touch(up / "job-A_face.mp4", 1), _touch(up / "job-A_download.mp4", 1),
            _touch(up / "reports" / "job-A.pdf", 1), _touch(up / "reports" / "job-A.html", 1),
            _touch(pdf / "truthlens_face.mp4_20261120_101010_job-A.pdf", 1)]
    theirs = [_touch(up / "job-B_face.mp4", 1), _touch(up / "reports" / "job-B.pdf", 1),
              _touch(pdf / "truthlens_face.mp4_20261120_111111_job-B.pdf", 1),
              _touch(pdf / "truthlens_face.mp4_20261001_000000.pdf", 1)]      # legacy name: same file name, no job id
    result_cache.put("a" * 64, {"input_sha256": "sha-A", "verdict": "FAKE"})
    result_cache.put("b" * 64, {"input_sha256": "sha-B", "verdict": "REAL"})
    entry = {"id": "job-A", "job_id": "job-A", "file_name": "other-name.mp4", "input_sha256": "sha-A",
             "media_path": str(up / "job-A_face.mp4")}

    rep = retention.purge_job("job-A", up, pdf, entry=entry, cache_purge=result_cache.purge)

    assert all(not f.exists() for f in mine) and all(f.exists() for f in theirs)
    assert rep["uploaded_media"] == 2 and rep["generated_reports"] == 3 and rep["result_cache"] == 1
    assert result_cache.get("a" * 64) is None and result_cache.get("b" * 64) is not None


@pytest.mark.parametrize("bad", ["../etc", "a/b", "..", "", "x\\y"])
def test_purge_job_rejects_path_like_ids(store, bad):
    victim = _touch(store["up"] / "job-B_face.mp4", 1)
    rep = retention.purge_job(bad, store["up"], store["pdf"])
    assert rep["errors"] == 1 and victim.exists()


def test_purge_job_never_deletes_a_media_path_outside_the_upload_dir(store):
    outside = _touch(store["tmp"] / "elsewhere" / "important.mp4", 1)
    retention.purge_job("job-Z", store["up"], store["pdf"], entry={"media_path": str(outside)})
    assert outside.exists()


def test_storage_client_purge_local_fallback_and_minio(tmp_path, monkeypatch):
    from core import minio_client
    monkeypatch.setattr(minio_client, "LOCAL_STORAGE_PATH", tmp_path)
    sc = minio_client.StorageClient()
    sc._initialized = True        # local fallback, no MinIO
    old = _touch(tmp_path / "truthlens-uploads" / "job-A" / "face.mp4", 40)
    new = _touch(tmp_path / "truthlens-uploads" / "job-B" / "face.mp4", 1)
    assert sc.purge("truthlens-uploads", older_than_ts=time.time() - 30 * DAY) == 1
    assert not old.exists() and new.exists()
    assert sc.purge("truthlens-uploads", prefix="job-B/") == 1 and not new.exists()
    assert sc.purge("truthlens-uploads", prefix="../../") == 0            # cannot escape the bucket dir

    class Obj:
        def __init__(self, name, age_days):
            self.object_name = name
            self.last_modified = datetime.fromtimestamp(time.time() - age_days * DAY)

    class FakeMinio:
        def __init__(self):
            self.objects = {"truthlens-uploads": [Obj("job-A/face.mp4", 40), Obj("job-B/face.mp4", 1)]}
            self.removed = []

        def list_objects(self, bucket, prefix=None, recursive=False):
            return [o for o in self.objects.get(bucket, []) if not prefix or o.object_name.startswith(prefix)]

        def remove_object(self, bucket, name):
            self.removed.append((bucket, name))

    sc._client = FakeMinio()
    assert sc.purge("truthlens-uploads", older_than_ts=time.time() - 30 * DAY) == 1
    assert sc._client.removed == [("truthlens-uploads", "job-A/face.mp4")]
    assert sc.purge("truthlens-uploads", prefix="job-B/") == 1
    assert sc._client.removed[-1] == ("truthlens-uploads", "job-B/face.mp4")


def test_retention_passes_object_storage_through(store):
    calls = []

    def storage_purge(bucket, prefix="", older_than_ts=None):
        calls.append((bucket, prefix, older_than_ts is not None))
        return 2
    rep = retention.purge_expired(store["up"], store["pdf"], days=30, report_days=365, history_days=1095,
                                  storage_purge=storage_purge)
    assert rep["stored_objects"] == 6 and {c[0] for c in calls} == set(retention.STORAGE_BUCKETS)
    assert all(c[2] for c in calls)
    calls.clear()
    rep = retention.purge_job("job-A", store["up"], store["pdf"], storage_purge=storage_purge)
    assert rep["stored_objects"] == 6 and all(c[1] == "job-A/" for c in calls)


# ───────────────────────── API ─────────────────────────
@pytest.fixture
def api_store(store, monkeypatch):
    monkeypatch.setattr(server, "UPLOAD_DIR", store["up"])
    monkeypatch.setattr(server, "PDF_REPORT_DIR", store["pdf"])
    hist_file = store["tmp"] / "history.json"
    monkeypatch.setattr(server, "_HISTORY_FILE", hist_file)
    now = datetime.now()
    entries = [
        {"id": "job-A", "job_id": "job-A", "file_name": "face.mp4", "verdict": "FAKE", "confidence": 0.9,
         "created_at": (now - timedelta(days=40)).isoformat(), "input_sha256": "sha-A",
         "media_path": str(store["up"] / "job-A_face.mp4")},
        {"id": "job-B", "job_id": "job-B", "file_name": "voice.wav", "verdict": "REAL", "confidence": 0.8,
         "created_at": (now - timedelta(days=1)).isoformat(), "input_sha256": "sha-B",
         "media_path": str(store["up"] / "job-B_voice.wav")},
    ]
    monkeypatch.setattr(server, "_analysis_history", entries)
    monkeypatch.setattr(server, "_storage_purge_fn", lambda: None)
    _touch(store["up"] / "job-A_face.mp4", 40)
    _touch(store["up"] / "reports" / "job-A.pdf", 40)
    _touch(store["up"] / "job-B_voice.wav", 1)
    _touch(store["up"] / "reports" / "job-B.pdf", 1)
    result_cache.put("a" * 64, {"input_sha256": "sha-A"})
    result_cache.put("b" * 64, {"input_sha256": "sha-B"})
    t = time.time() - 40 * DAY
    os.utime(store["cache"] / f"{'a' * 64}.json", (t, t))
    return {**store, "entries": entries, "hist_file": hist_file}


def test_admin_retention_endpoints(api_store, monkeypatch):
    monkeypatch.setenv("TRUTHLENS_RETENTION_DAYS", "30")
    monkeypatch.setenv("TRUTHLENS_REPORT_RETENTION_DAYS", "30")
    monkeypatch.setenv("TRUTHLENS_HISTORY_RETENTION_DAYS", "30")
    pol = client.get("/admin/retention").json()
    assert pol["policy"]["retention_days"] == 30 and pol["policy"]["enabled"] is True
    rep = client.post("/admin/retention/purge").json()
    assert rep["uploaded_media"] == 1 and rep["generated_reports"] == 1 and rep["result_cache"] == 1
    assert rep["history_removed"] == 1
    up = api_store["up"]
    assert not (up / "job-A_face.mp4").exists() and not (up / "reports" / "job-A.pdf").exists()
    assert (up / "job-B_voice.wav").exists() and (up / "reports" / "job-B.pdf").exists()
    assert [e["id"] for e in server._analysis_history] == ["job-B"]
    assert [e["id"] for e in json.loads(api_store["hist_file"].read_text())] == ["job-B"], "history is persisted"
    assert client.get("/admin/retention").json()["last_run"]["history_removed"] == 1


def test_delete_history_entry_purges_the_media_and_derived_data(api_store):
    r = client.delete("/ai/detect/history/job-B")
    assert r.status_code == 200 and r.json()["purged"]["uploaded_media"] == 1
    assert r.json()["purged"]["generated_reports"] == 1 and r.json()["purged"]["result_cache"] == 1
    up = api_store["up"]
    assert not (up / "job-B_voice.wav").exists() and not (up / "reports" / "job-B.pdf").exists()
    assert result_cache.get("b" * 64) is None
    assert (up / "job-A_face.mp4").exists(), "other analyses are untouched"
    assert client.delete("/ai/detect/history/job-B").status_code == 404


def test_delete_history_entry_can_keep_media_when_asked(api_store):
    r = client.delete("/ai/detect/history/job-B?purge_media=false")
    assert r.status_code == 200 and r.json()["purged"] is None
    assert (api_store["up"] / "job-B_voice.wav").exists()


def test_clear_all_history_purges_everything(api_store):
    r = client.delete("/ai/detect/history")
    assert r.status_code == 200 and r.json()["deleted_count"] == 2 and r.json()["purged_files"] == 4
    assert r.json()["purged_cache_entries"] == 2
    assert [p.name for p in api_store["up"].iterdir() if p.is_file()] == []
    assert server._analysis_history == []


def test_deletion_requires_admin(api_store):
    from tests.conftest import token_for
    anon = TestClient(app)
    for role in ("VIEWER", "ANALYST"):
        r = anon.delete("/ai/detect/history/job-B", headers={"Authorization": f"Bearer {token_for(role)}"})
        assert r.status_code == 403
    assert (api_store["up"] / "job-B_voice.wav").exists()
