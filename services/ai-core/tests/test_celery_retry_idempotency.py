"""
F3 (formal/findings.json) — Celery analyze_media_task retry / redelivery safety.

Suspected 2026-10-29, reproduced and fixed 2026-11-26:
  * on an exception the job row was set to FAILED and then self.retry() was raised; a successful
    retry moved the job FAILED → DONE (non-monotonic status);
  * a second delivery of the same job (task_acks_late redelivery, or a retry after the first attempt
    had already committed) appended a second ANALYSIS_COMPLETE audit row and duplicate result rows.

The real task body (api/celery_tasks.py) is executed as-is. Celery itself, PostgreSQL and the
detector are replaced by in-memory fakes (no broker, no DB, no model).
"""
import asyncio
import importlib
import os
import sys
import types
import uuid

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

pytest.importorskip("sqlalchemy")


class RetryCalled(Exception):
    pass


class FakeRequest:
    def __init__(self):
        self.retries = 0


class FakeTask:
    """Minimal stand-in for a bound Celery task."""

    def __init__(self, fn, bind=False, max_retries=3, **_):
        self.fn, self.bind, self.max_retries = fn, bind, max_retries
        self.request = FakeRequest()

    def __call__(self, *a, **kw):
        return self.fn(self, *a, **kw) if self.bind else self.fn(*a, **kw)

    def update_state(self, **_):
        pass

    def retry(self, exc=None, **_):
        # Celery semantics: once max_retries is exhausted, retry() re-raises the original exception
        if self.request.retries >= self.max_retries:
            raise exc
        self.request.retries += 1
        return RetryCalled(str(exc))


class FakeCeleryApp:
    def task(self, *dargs, **dkw):
        def deco(fn):
            return FakeTask(fn, **dkw)
        return deco


class FakeDB:
    def __init__(self, job):
        self.job = job
        self.rows = []            # every object session.add()'ed and committed
        self.status_history = []  # job.status at each commit


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else None


class FakeSession:
    def __init__(self, db):
        self.db, self.pending = db, []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, model, pk):
        return self.db.job if pk == self.db.job.id else None

    def add(self, obj):
        self.pending.append(obj)

    async def execute(self, stmt):
        # the only query the task issues: existing ANALYSIS_COMPLETE audit rows of this job
        audits = [r for r in self.db.rows if type(r).__name__ == "AuditLog"
                  and r.action == "ANALYSIS_COMPLETE" and r.job_id == self.db.job.id]
        return FakeResult(audits)

    async def commit(self):
        self.db.rows.extend(self.pending)
        self.pending = []
        self.db.status_history.append(self.db.job.status)


@pytest.fixture
def celery_env(monkeypatch):
    fake_celery_app = types.ModuleType("core.celery_app")
    fake_celery_app.app = FakeCeleryApp()
    monkeypatch.setitem(sys.modules, "core.celery_app", fake_celery_app)
    # progress updates must never reach a live Redis from a unit test
    fake_redis = types.ModuleType("redis")
    fake_redis.from_url = lambda *a, **kw: types.SimpleNamespace(setex=lambda *a, **kw: None)
    monkeypatch.setitem(sys.modules, "redis", fake_redis)
    monkeypatch.delitem(sys.modules, "api.celery_tasks", raising=False)
    tasks = importlib.import_module("api.celery_tasks")

    from core import database
    job = database.AnalysisJob(id=uuid.uuid4(), file_hash="a" * 64, file_name="clip.mp4",
                               file_type="VIDEO", status="PENDING")
    db = FakeDB(job)
    monkeypatch.setattr(database, "async_session", lambda: FakeSession(db))

    class Detector:
        outcomes = []   # per call: Exception instance → raise, dict → return
        calls = 0

        async def detect(self, file_path, options=None):
            i = Detector.calls
            Detector.calls += 1
            o = Detector.outcomes[min(i, len(Detector.outcomes) - 1)]
            if isinstance(o, Exception):
                raise o
            return o

    orch = types.ModuleType("agents.langgraph_orchestrator")
    orch.TruthLensDeepfakeDetector = Detector
    monkeypatch.setitem(sys.modules, "agents.langgraph_orchestrator", orch)
    yield types.SimpleNamespace(task=tasks.analyze_media_task, db=db, job=job, Detector=Detector)
    sys.modules.pop("api.celery_tasks", None)


OK_RESULT = {"verdict": "FAKE", "confidence": 0.9,
             "modality_scores": {"visual": {"score": 0.9, "verdict": "FAKE"},
                                 "audio": {"score": 0.7, "verdict": "FAKE"}}}


def _deliver(env):
    """One broker delivery: run the task, following self.retry() like a worker would."""
    while True:
        try:
            return env.task(str(env.job.id), "/nonexistent/clip.mp4", {})
        except RetryCalled:
            continue


def _audits(db):
    return [r for r in db.rows if type(r).__name__ == "AuditLog" and r.action == "ANALYSIS_COMPLETE"]


def _results(db):
    return [r for r in db.rows if type(r).__name__ == "AnalysisResult"]


def test_F3_status_is_monotonic_across_a_successful_retry(celery_env):
    celery_env.Detector.outcomes = [RuntimeError("ollama timeout"), OK_RESULT]
    out = _deliver(celery_env)
    assert out["verdict"] == "FAKE"
    hist = celery_env.db.status_history
    assert celery_env.job.status == "DONE"
    assert "FAILED" not in hist, f"job went through FAILED before DONE: {hist}"
    assert celery_env.Detector.calls == 2


def test_F3_redelivery_does_not_duplicate_audit_or_result_rows(celery_env):
    celery_env.Detector.outcomes = [OK_RESULT]
    _deliver(celery_env)
    assert len(_audits(celery_env.db)) == 1 and len(_results(celery_env.db)) == 2
    # the broker redelivers the same message (acks_late + worker lost after commit)
    celery_env.task.request = FakeRequest()
    second = _deliver(celery_env)
    assert len(_audits(celery_env.db)) == 1, "duplicate ANALYSIS_COMPLETE audit row on redelivery"
    assert len(_results(celery_env.db)) == 2, "duplicate analysis_results rows on redelivery"
    assert celery_env.Detector.calls == 1, "a finished job must not be analysed again"
    assert second["verdict"] == "FAKE" and second.get("deduplicated") is True


def test_F3_failed_only_after_last_retry_and_stays_failed(celery_env):
    celery_env.Detector.outcomes = [RuntimeError("boom")]
    with pytest.raises(RuntimeError):
        _deliver(celery_env)
    hist = celery_env.db.status_history
    assert celery_env.Detector.calls == celery_env.task.max_retries + 1
    assert hist[-1] == "FAILED" and hist.count("FAILED") == 1, hist
    assert _audits(celery_env.db) == []
    # a late redelivery must not turn the terminal FAILED into DONE
    celery_env.Detector.outcomes = [OK_RESULT]
    celery_env.task.request = FakeRequest()
    out = _deliver(celery_env)
    assert celery_env.job.status == "FAILED" and out["status"] == "FAILED"
    assert _audits(celery_env.db) == []
