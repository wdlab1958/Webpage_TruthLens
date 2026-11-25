"""
reporters/forensic_export.py — 포렌식 보고서 내보내기 (JSON / HTML / TXT, PDF 는 reportlab 설치 시)

2026-11-26: 기존 `/ai/forensic-report/export` 는 존재하지 않는 `ReportGenerator.generate_pdf()` 를 호출해
항상 4줄짜리 텍스트 대체물만 내려보냈다. 이 모듈은 분석 이력 항목에서 실제 내용을 담은 내보내기 문서를 만든다.
모든 형식에 "판정 보조 — 단독 증거로 사용할 수 없음" 고지가 들어간다 (core.usage_notice).
LLM·네트워크 미사용. 점수는 이력에 저장된 실제 파이프라인 출력만 사용하며 없는 값은 만들지 않는다.
"""
from __future__ import annotations

import hashlib
import html
import json
from datetime import datetime
from typing import Any, Dict, List

from core import usage_notice
from core.version import __version__

TEMPLATES = {"standard": "표준 포렌식 보고서", "legal": "법적 제출용 요약", "technical": "기술 상세 보고서"}


def build_export(entry: Dict[str, Any], template_id: str = "standard") -> Dict[str, Any]:
    scores = entry.get("modality_scores") or entry.get("scores") or {}
    evidence: List[Any] = list(entry.get("evidence") or [])
    doc: Dict[str, Any] = {
        "report_type": "TRUTHLENS_FORENSIC_EXPORT",
        "template_id": template_id,
        "template_title": TEMPLATES.get(template_id, template_id),
        "product_version": __version__,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "usage_notice": usage_notice.usage_notice(),
        "analysis": {
            "id": entry.get("id"),
            "job_id": entry.get("job_id") or entry.get("id"),
            "file_name": entry.get("file_name"),
            "media_type": entry.get("media_type"),
            "created_at": entry.get("created_at"),
            "input_sha256": entry.get("input_sha256"),
            "pipeline_version": entry.get("pipeline_version"),
            "processing_time_ms": entry.get("processing_time_ms"),
        },
        "verdict": {
            "verdict": entry.get("verdict", "UNCERTAIN"),
            "verdict_v2": entry.get("verdict_v2"),
            "p_fake": entry.get("p_fake"),
            "confidence": entry.get("confidence"),
            "uncertainty": entry.get("uncertainty"),
            "insufficient_evidence": entry.get("insufficient_evidence"),
            "abstained": bool(entry.get("insufficient_evidence")) or
                         str(entry.get("verdict", "")).upper() in ("UNCERTAIN", ""),
        },
        "module_status": entry.get("module_status") or {},
        "modality_scores": scores,
        "evidence": evidence,
        "explanation": entry.get("explanation", ""),
        "limitations": [
            "탐지 정확도는 공인 벤치마크로 검증되지 않았습니다 (docs/ACCURACY_STATUS.md).",
            "C2PA 서명 검증·SynthID 공식 검증은 수행되지 않습니다 (docs/RELEASE_SCOPE.md).",
            "module_status 가 OK 가 아닌 모듈은 판정에 기여하지 않았습니다.",
        ],
    }
    body = json.dumps(doc, sort_keys=True, ensure_ascii=False, default=str)
    doc["integrity"] = {"export_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                        "note": "integrity 필드를 제외한 본문(JSON, sort_keys)의 SHA-256"}
    return doc


def render_json(doc: Dict[str, Any]) -> bytes:
    return json.dumps(doc, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def _fmt(v: Any) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.4f}"
    return str(v)


def render_text(doc: Dict[str, Any]) -> bytes:
    a, v = doc["analysis"], doc["verdict"]
    lines = [
        f"TruthLens 포렌식 보고서 — {doc['template_title']}",
        "=" * 72,
        f"*** {usage_notice.NOTICE_KO} ***",
        usage_notice.NOTICE_DETAIL_KO,
        "=" * 72,
        f"생성 시각: {doc['generated_at']}   제품 버전: {doc['product_version']}",
        f"분석 ID: {_fmt(a['id'])}   파일: {_fmt(a['file_name'])}   유형: {_fmt(a['media_type'])}",
        f"입력 SHA-256: {_fmt(a['input_sha256'])}",
        f"파이프라인 버전: {_fmt(a['pipeline_version'])}   분석 시각: {_fmt(a['created_at'])}",
        "",
        f"판정: {_fmt(v['verdict'])} ({_fmt(v['verdict_v2'])})   p_fake: {_fmt(v['p_fake'])}   "
        f"신뢰도: {_fmt(v['confidence'])}   판정 보류: {'예' if v['abstained'] else '아니오'}",
        "",
        "[모듈 상태]",
    ]
    lines += [f"  - {k}: {_fmt(s)}" for k, s in (doc["module_status"] or {}).items()] or ["  (기록 없음)"]
    lines += ["", "[모달리티 점수]"]
    lines += [f"  - {k}: {_fmt(s)}" for k, s in (doc["modality_scores"] or {}).items()] or ["  (기록 없음)"]
    lines += ["", "[근거]"]
    for i, e in enumerate(doc["evidence"], 1):
        desc = e.get("description") or e.get("finding") or json.dumps(e, ensure_ascii=False, default=str) \
            if isinstance(e, dict) else str(e)
        lines.append(f"  {i}. {desc}")
    if not doc["evidence"]:
        lines.append("  (기록 없음)")
    lines += ["", "[설명]", str(doc.get("explanation") or "(없음)"), "", "[한계]"]
    lines += [f"  - {x}" for x in doc["limitations"]]
    lines += ["", f"export_sha256: {doc['integrity']['export_sha256']}", "",
              f"*** {usage_notice.NOTICE_KO} / {usage_notice.NOTICE_EN} ***", ""]
    return "\n".join(lines).encode("utf-8")


def render_html(doc: Dict[str, Any]) -> bytes:
    e = html.escape
    a, v = doc["analysis"], doc["verdict"]

    def rows(d: Dict[str, Any]) -> str:
        if not d:
            return '<tr><td colspan="2">(기록 없음)</td></tr>'
        return "".join(f"<tr><th>{e(str(k))}</th><td>{e(_fmt(val))}</td></tr>" for k, val in d.items())

    ev = "".join(
        "<li>%s</li>" % e(str((x.get("description") or x.get("finding") or json.dumps(x, ensure_ascii=False, default=str))
                              if isinstance(x, dict) else x))
        for x in doc["evidence"]) or "<li>(기록 없음)</li>"
    lim = "".join(f"<li>{e(x)}</li>" for x in doc["limitations"])
    out = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8"><title>TruthLens 포렌식 보고서</title>
<style>body{{font-family:sans-serif;max-width:860px;margin:auto;padding:24px;color:#1f2937}}
table{{border-collapse:collapse;width:100%;margin:8px 0}}td,th{{border:1px solid #d1d5db;padding:6px 10px;text-align:left}}
th{{background:#f3f4f6;width:32%}}h2{{border-bottom:1px solid #d1d5db;padding-bottom:4px}}
footer{{margin-top:24px;font-size:12px;color:#6b7280}}</style></head><body>
<h1>TruthLens 포렌식 보고서 — {e(str(doc['template_title']))}</h1>
{usage_notice.notice_html()}
<h2>분석 대상</h2><table>{rows(a)}</table>
<h2>판정</h2><table>{rows(v)}</table>
<h2>모듈 상태</h2><table>{rows(doc['module_status'])}</table>
<h2>모달리티 점수</h2><table>{rows(doc['modality_scores'])}</table>
<h2>근거</h2><ol>{ev}</ol>
<h2>설명</h2><p>{e(str(doc.get('explanation') or '(없음)'))}</p>
<h2>한계</h2><ul>{lim}</ul>
{usage_notice.notice_html()}
<footer>TruthLens {e(str(doc['product_version']))} · 생성 {e(str(doc['generated_at']))} ·
export_sha256 {e(doc['integrity']['export_sha256'])}</footer>
</body></html>"""
    return out.encode("utf-8")


RENDERERS = {
    "json": (render_json, "application/json; charset=utf-8", "json"),
    "html": (render_html, "text/html; charset=utf-8", "html"),
    "txt": (render_text, "text/plain; charset=utf-8", "txt"),
}
