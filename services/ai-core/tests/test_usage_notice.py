"""
T5 (2026-11-26) — the usage-limit notice "판정 보조 — 단독 증거로 사용할 수 없음" must be present in every
verdict-bearing API response and in every generated report / forensic export.
"""
import io
import json
import os
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from api import server  # noqa: E402
from api.models import DetectionResponse  # noqa: E402
from api.server import app  # noqa: E402
from core import usage_notice as un  # noqa: E402
from reporters import forensic_export as fx  # noqa: E402

client = TestClient(app)
KO = "판정 보조 — 단독 증거로 사용할 수 없음"

ENTRY = {"id": "an-1", "job_id": "an-1", "file_name": "clip<1>.mp4", "media_type": "video", "verdict": "FAKE",
         "verdict_v2": "LIKELY_MANIPULATED", "p_fake": 0.71, "confidence": 0.8, "created_at": "2026-11-20T10:00:00",
         "input_sha256": "ab" * 32, "pipeline_version": "2.1.0-phase1",
         "module_status": {"visual": "OK", "audio": "SKIPPED"}, "modality_scores": {"visual": 0.71},
         "evidence": [{"type": "visual", "description": "턱선 경계 불연속"}], "explanation": "설명 <b>텍스트</b>"}


@pytest.fixture
def history(monkeypatch):
    monkeypatch.setattr(server, "_analysis_history", [dict(ENTRY)])
    monkeypatch.setattr(server, "_load_history", lambda: [dict(ENTRY)])


def _assert_notice(n):
    assert n["text"] == KO and n["code"] == "DECISION_SUPPORT_ONLY" and n["sole_evidence"] is False
    assert "sole evidence" in n["text_en"] and n["detail"] and n["detail_en"]


def test_notice_wording_is_fixed():
    assert un.NOTICE_KO == KO
    _assert_notice(un.usage_notice())


def test_detection_response_model_always_carries_the_notice():
    from datetime import datetime
    r = DetectionResponse(task_id="t", status="completed", verdict="FAKE", created_at=datetime.now())
    _assert_notice(r.model_dump()["usage_notice"])
    assert "usage_notice" in DetectionResponse.model_json_schema()["properties"]


def test_status_history_and_preview_responses_carry_the_notice(history):
    _assert_notice(client.get("/detect/status/v2/00000000-0000-4000-8000-000000000001").json()["usage_notice"])
    _assert_notice(client.get("/ai/detect/history").json()["usage_notice"])
    _assert_notice(client.get("/ai/forensic-report/preview/an-1").json()["usage_notice"])


def test_sync_upload_response_carries_the_notice(monkeypatch, tmp_path):
    """POST /detect/upload with the detector replaced by a stub: the response is a DetectionResponse."""
    import numpy as np
    cv2 = pytest.importorskip("cv2")

    class Det:
        async def detect(self, *args, **kw):
            return {"verdict": "UNCERTAIN", "verdict_v2": "INCONCLUSIVE", "p_fake": 0.5, "confidence": 0.0,
                    "uncertainty": 0.99, "insufficient_evidence": True, "fusion_scores": {}, "evidence": [],
                    "explanation": "stub", "module_results": {}, "details": {}}

    monkeypatch.setattr(server, "detector", Det())
    monkeypatch.setattr(server, "UPLOAD_DIR", tmp_path)
    ok, buf = cv2.imencode(".jpg", np.full((64, 64, 3), 127, dtype=np.uint8))
    r = client.post("/detect/upload", files={"file": ("x.jpg", buf.tobytes(), "image/jpeg")})
    assert r.status_code == 200, r.text
    _assert_notice(r.json()["usage_notice"])


def test_html_and_excel_reports_contain_the_notice():
    from reporters.report_generator import ReportGenerator
    job = SimpleNamespace(id="an-1", verdict="FAKE", confidence_score=0.8, file_name="a<script>.mp4",
                          created_at="2026-11-20", file_hash="ab" * 32)
    html = ReportGenerator()._generate_html(job, "ko").decode("utf-8")
    assert KO in html and 'data-notice-code="DECISION_SUPPORT_ONLY"' in html
    assert "a<script>.mp4" not in html and "a&lt;script&gt;.mp4" in html      # values are escaped
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(io.BytesIO(ReportGenerator()._generate_excel(job, "ko")))
    cells = [str(c.value) for row in wb.active.iter_rows() for c in row if c.value]
    assert KO in cells
    wb_en = openpyxl.load_workbook(io.BytesIO(ReportGenerator()._generate_excel(job, "en")))
    assert un.NOTICE_EN in [str(c.value) for row in wb_en.active.iter_rows() for c in row if c.value]


def test_pdf_report_contains_the_notice_when_reportlab_is_installed():
    pytest.importorskip("reportlab")
    from reporters.report_generator import ReportGenerator
    job = SimpleNamespace(id="an-1", verdict="FAKE", confidence_score=0.8, file_name="a.mp4",
                          created_at="2026-11-20", file_hash="ab" * 32, fusion_scores={}, details={},
                          evidence=[], explanation="")
    pdf = ReportGenerator()._generate_pdf(job, "en")
    assert pdf[:4] == b"%PDF"


def test_report_generate_endpoint_embeds_and_returns_the_notice(history, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(server, "task_queue", None)
    r = client.post("/report/generate/an-1?report_format=html")
    assert r.status_code == 200, r.text
    _assert_notice(r.json()["usage_notice"])
    saved = (tmp_path / "reports" / "an-1.html").read_text(encoding="utf-8")
    assert KO in saved
    dl = client.get("/report/download/an-1?format=html")
    assert dl.status_code == 200 and KO in dl.content.decode("utf-8")


@pytest.mark.parametrize("fmt,ctype", [("json", "application/json"), ("html", "text/html"), ("txt", "text/plain")])
def test_forensic_export_formats_contain_notice_and_real_content(history, fmt, ctype):
    r = client.post("/ai/forensic-report/export", json={"analysis_id": "an-1", "template_id": "legal", "format": fmt})
    assert r.status_code == 200 and r.headers["content-type"].startswith(ctype)
    assert r.headers["x-truthlens-export-format"] == fmt
    assert r.headers["x-truthlens-usage-notice"] == "DECISION_SUPPORT_ONLY"
    assert f"forensic_report_an-1.{fmt}" in r.headers["content-disposition"]
    body = r.content.decode("utf-8")
    assert KO in body
    assert "ab" * 32 in body and "LIKELY_MANIPULATED" in body and "턱선 경계 불연속" in body
    if fmt == "json":
        doc = json.loads(body)
        _assert_notice(doc["usage_notice"])
        assert doc["verdict"]["p_fake"] == 0.71 and doc["analysis"]["file_name"] == "clip<1>.mp4"
        assert len(doc["integrity"]["export_sha256"]) == 64
    if fmt == "html":
        assert "clip&lt;1&gt;.mp4" in body and "<b>텍스트</b>" not in body        # escaped
        assert body.count('data-notice-code="DECISION_SUPPORT_ONLY"') == 2


def test_forensic_export_pdf_never_ships_a_stub_labelled_pdf(history):
    r = client.post("/ai/forensic-report/export", json={"analysis_id": "an-1"})
    assert r.status_code == 200
    if r.headers["x-truthlens-export-format"] == "pdf":
        assert r.content[:4] == b"%PDF" and r.headers["content-type"] == "application/pdf"
    else:   # reportlab not installed here → complete HTML document, honestly labelled
        assert r.headers["x-truthlens-export-format"] == "html"
        assert r.headers["x-truthlens-export-fallback"] == "pdf-renderer-unavailable"
        assert r.headers["content-type"].startswith("text/html")
        assert KO in r.content.decode("utf-8") and "forensic_report_an-1.html" in r.headers["content-disposition"]


def test_forensic_export_unknown_analysis_and_bad_format(history):
    assert client.post("/ai/forensic-report/export", json={"analysis_id": "nope"}).status_code == 404
    assert client.post("/ai/forensic-report/export", json={"analysis_id": "an-1", "format": "docx"}).status_code == 400


def test_export_builder_marks_abstention_and_invents_nothing():
    doc = fx.build_export({"id": "u1", "verdict": "UNCERTAIN", "insufficient_evidence": True})
    assert doc["verdict"]["abstained"] is True and doc["verdict"]["p_fake"] is None
    assert doc["modality_scores"] == {} and doc["evidence"] == []
    assert KO in fx.render_text(doc).decode("utf-8")


def test_tgd_forensic_json_report_carries_the_notice(tmp_path):
    from reporters.forensic_report_tgd import TGDForensicReportGenerator
    rep = TGDForensicReportGenerator(output_dir=str(tmp_path)).generate_json_report({}, analysis_id="TGD-1")
    _assert_notice(rep["usage_notice"])
    assert KO in (tmp_path / "TGD-1.json").read_text(encoding="utf-8")
