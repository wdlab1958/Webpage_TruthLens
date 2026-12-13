"""
core/release_scope.py — 판매 릴리스 범위 게이트 (2026-11-26, 상용화 하드닝 T4)

판매 릴리스에 포함되지 않는 기능(Phase 3~7 미구현분, 합성/시뮬레이션 수치만 내는 화면, 연구용 도구)은
기본 설정에서 API 가 501 `FEATURE_NOT_IN_RELEASE` 를 반환하고 대시보드 메뉴에서 숨겨진다.
"동작하는 척하는" 버튼이 남지 않도록 서버가 단일 진실원이다 (GET /release/scope).

  TRUTHLENS_ENABLE_EXPERIMENTAL=1   개발·시연용으로 제외 기능을 연다 (기동 시와 요청마다 경고 로그,
                                    응답 헤더 X-TruthLens-Experimental: true). 운영 배포에서는 설정 금지.

주의: `/ai/detection/*` 패널(2026-12-13)은 experimental 에서 공개 사전학습 모델 점수·신호 측정값을 낸다.
     판정(REAL/FAKE)은 모델 카드(model_cards/detection)의 held-out 실측이 기준을 넘을 때만 낸다.
상세 설명은 docs/RELEASE_SCOPE.md.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

RELEASE_NAME = "TruthLens 4.5.0 (Commercial Release Candidate)"

# in_release=True  → 판매 릴리스 포함
# in_release=False → 제외 (기본 501, UI 숨김)
FEATURES: List[Dict[str, Any]] = [
    # ── 포함 ──────────────────────────────────────────────────────────
    {"id": "auth_rbac", "title": "인증·권한(JWT/API Key, ADMIN/ANALYST/VIEWER), 사용자·조직·API 키 관리",
     "in_release": True, "api_prefixes": ["/auth/", "/users", "/organizations"],
     "pages": ["/login", "/admin", "/admin/organizations", "/admin/api-keys", "/settings"]},
    {"id": "media_analysis", "title": "영상·이미지·오디오 업로드/URL 분석, 작업 상태, 판정(VerdictV2, 판정 보류 포함)",
     "in_release": True, "api_prefixes": ["/detect/", "/queue/", "/ws/"], "pages": ["/", "/results"]},
    {"id": "history_bi", "title": "분석 이력, 사용량·판정 분포 통계(BI)",
     "in_release": True, "api_prefixes": ["/ai/detect/", "/ai/usage/", "/analytics/"], "pages": ["/history", "/bi"]},
    {"id": "reports", "title": "분석 보고서(PDF/HTML/Excel)·포렌식 보고서 내보내기·컴플라이언스 보고서·감사 해시체인 검증",
     "in_release": True, "api_prefixes": ["/report/", "/ai/forensic-report/", "/compliance/", "/audit/"],
     "pages": ["/forensic-report"]},
    {"id": "health_inventory", "title": "헬스체크·모듈 self-test·모델 인벤토리·Prometheus 지표",
     "in_release": True, "api_prefixes": ["/health", "/metrics", "/models", "/release/"], "pages": []},
    {"id": "model_settings", "title": "LLM/VLM(Ollama·vLLM) 모델 설정, 파이프라인·에이전트 설정, 토론 이력",
     "in_release": True,
     "api_prefixes": ["/ai/ollama/", "/ai/inference/", "/ai/pipeline/", "/ai/agents/config", "/ai/autogen/",
                      "/ai/debate/", "/ai/multi-agent/frameworks", "/ai/multi-agent/config",
                      "/ai/multi-agent/agent-tree", "/ai/multi-agent/guardrails", "/ai/multi-agent/optimizations",
                      "/ai/multi-agent/rag/", "/ai/multi-agent/a2a/"],
     "pages": ["/llm-settings", "/agent-settings", "/autogen-debate", "/multi-agent"]},
    {"id": "fingerprint", "title": "콘텐츠 핑거프린트 DB, 생성모델 핑거프린터(노이즈 잔차 기반)",
     "in_release": True, "api_prefixes": ["/ai/fingerprint-db", "/ai/fingerprinter/"],
     "pages": ["/fingerprint-db", "/model-fingerprinter"]},
    {"id": "threat_intel", "title": "위협 인텔리전스 매트릭스·수집, 온톨로지 파이프라인 현황",
     "in_release": True, "api_prefixes": ["/ai/threat-intel/", "/ai/ontology/"],
     "pages": ["/threat-intel", "/ontology-pipeline"]},
    {"id": "data_retention", "title": "개인정보 보존기간·삭제(자동 삭제, 분석 건 단위 삭제, 수동 실행)",
     "in_release": True, "api_prefixes": ["/admin/retention"], "pages": []},
    {"id": "api_docs", "title": "API 문서", "in_release": True, "api_prefixes": ["/docs", "/redoc", "/openapi.json"],
     "pages": ["/api-docs"]},

    # ── 제외 ──────────────────────────────────────────────────────────
    {"id": "detection_panels", "title": "개별 탐지 워크스페이스 14종 + 3-Class (DM/ViT/블렌딩/주파수/파운데이션/시간/립/미세표정/시선/헤드포즈/오디오 SSL·포렌식·보코더)",
     "in_release": False, "phase": "Phase 3", "api_prefixes": ["/ai/detection/"],
     "pages": ["/dm-detection", "/vit-analysis", "/blending-analysis", "/frequency-analysis", "/foundation-models",
               "/temporal-analysis", "/lip-forensics", "/micro-expression", "/gaze-analysis", "/head-pose",
               "/audio-forensics", "/audio-ssl", "/vocoder-id", "/three-class"],
     "reason": "14종 구현·공개 데이터 실측 완료(2026-12-13, docs/DETECTION_PANELS.md). 판정 허용은 DM 생성 탐지 1종"
               "(held-out AUC 0.895, 실제→FAKE 오탐 5.3%). 얼굴 딥페이크(AUC 0.54)·3-Class·UnivFD(0.757)·음성(오탐 15.7%)은 "
               "기준 미달로 점수만, 신호 9종은 측정 전용. 판정 융합(VerdictV2) 미연결, 한국어 음성·최신 생성모델 미평가."},
    {"id": "xai_deep_dive", "title": "XAI 심층 분석(Grad-CAM 히트맵, Bayesian 불확실성)",
     "in_release": False, "phase": "Phase 4", "api_prefixes": ["/ai/xai/"], "pages": ["/xai-deep-dive"],
     "reason": "실제 Grad-CAM/어텐션 계산 미구현. 합성 히트맵·분산은 제거되었고 모듈 기여도만 제공."},
    {"id": "realtime_monitor", "title": "실시간 모니터(카메라/스트림)",
     "in_release": False, "phase": "Phase 6", "api_prefixes": ["/ai/realtime/"], "pages": ["/realtime-monitor"],
     "reason": "WebRTC·주입공격탐지(IAD)·챌린지-응답은 구현·시뮬레이션 실측 완료(2026-12-13, docs/REALTIME_MONITOR.md). "
               "남은 조건: 학습된 실시간 프레임 분류 모델 미설치(점수 미생성), 정상 카메라 오탐률(FPR) 미측정."},
    {"id": "model_distillation", "title": "모델 증류/ONNX·TensorRT 내보내기 화면",
     "in_release": False, "phase": "Phase 3/7", "api_prefixes": ["/ai/distillation/"], "pages": ["/model-distillation"],
     "reason": "실제 학습을 수행하지 않는 추정(projection) 화면."},
    {"id": "mc_fusion", "title": "MC Fusion 가중치 시뮬레이션·적용",
     "in_release": False, "phase": "Phase 2/3", "api_prefixes": ["/ai/mc-fusion/"], "pages": ["/mc-simulation"],
     "reason": "합성 데이터 시뮬레이션 — 실측 벤치마크 없이 운영 융합 가중치를 바꾸면 안 됨."},
    {"id": "adag_redteam", "title": "ADAG 레드팀(적대적 회피 생성) 하네스",
     "in_release": False, "phase": "Phase 7", "api_prefixes": ["/ai/adag/"], "pages": ["/adag-redteam"],
     "reason": "내부 연구용 도구. 고객 배포 대상 아님."},
    {"id": "proactive_defense", "title": "선제 방어(적대적 섭동 보호)",
     "in_release": False, "phase": "미검증", "api_prefixes": ["/ai/defense/"], "pages": ["/proactive-defense"],
     "reason": "보호 효과(생성모델 교란) 실측 검증 없음."},
    {"id": "tgd_attribution", "title": "T-GD 생성원 귀속",
     "in_release": False, "phase": "Phase 3", "api_prefixes": ["/ai/tgd/"], "pages": ["/tgd-attribution"],
     "reason": "백본/귀속 헤드 학습 가중치 미설치."},
    {"id": "agent_benchmark", "title": "에이전트 프레임워크 성능 비교·벤치마크, DSPy 최적화",
     "in_release": False, "phase": "Phase 2", "api_prefixes": ["/ai/agents/comparison", "/ai/agents/benchmark",
                                                               "/ai/multi-agent/dspy/"], "pages": [],
     "reason": "실측 벤치마크 실행기 없음 — 고정 수치는 제거됨."},
    {"id": "provenance_verification", "title": "C2PA 서명 검증 / SynthID 워터마크 검증",
     "in_release": False, "phase": "Phase 5", "api_prefixes": [], "pages": [],
     "reason": "C2PA 는 c2pa-python 설치 시 매니페스트 판독만, 미설치 시 JUMBF 표식 탐색만 수행. SynthID 는 공식 디코더 미연동 "
               "(통계적 휴리스틱). 결과는 판정 융합에 사용되지 않으며 응답에 verification 수준이 표기됨."},
    {"id": "i18n_full", "title": "대시보드 전 화면 다국어(en/ja/zh)",
     "in_release": False, "phase": "미완", "api_prefixes": [], "pages": [],
     "reason": "한국어 UI 만 릴리스 대상. 다수 화면에 한국어 하드코딩이 남아 있음."},
]


def experimental_enabled() -> bool:
    return os.getenv("TRUTHLENS_ENABLE_EXPERIMENTAL", "0").strip().lower() in ("1", "true", "yes")


def _match(prefix: str, path: str) -> bool:
    if prefix.endswith("/"):
        return path.startswith(prefix) or path == prefix[:-1]
    return path == prefix or path.startswith(prefix + "/")


def feature_for_path(path: str) -> Optional[Dict[str, Any]]:
    """Most specific feature whose API prefix matches the path (longest prefix wins)."""
    best, best_len = None, -1
    for f in FEATURES:
        for p in f.get("api_prefixes", []):
            if _match(p, path) and len(p) > best_len:
                best, best_len = f, len(p)
    return best


def blocked_feature(path: str) -> Optional[Dict[str, Any]]:
    """The excluded feature that blocks this API path in the current configuration, if any."""
    f = feature_for_path(path)
    if f is None or f["in_release"] or experimental_enabled():
        return None
    return f


def not_in_release_body(feature: Dict[str, Any], path: str) -> Dict[str, Any]:
    return {
        "error": "NotInRelease",
        "status": "FEATURE_NOT_IN_RELEASE",
        "feature": feature["id"],
        "title": feature["title"],
        "message": "이 기능은 판매 릴리스 범위에 포함되지 않아 비활성화되어 있습니다.",
        "reason": feature.get("reason", ""),
        "path": path,
        "docs": "docs/RELEASE_SCOPE.md",
    }


def scope_doc() -> Dict[str, Any]:
    exp = experimental_enabled()
    feats = []
    for f in FEATURES:
        feats.append({
            "id": f["id"], "title": f["title"], "in_release": f["in_release"],
            "enabled": bool(f["in_release"] or exp),
            "phase": f.get("phase"), "reason": f.get("reason"),
            "api_prefixes": f.get("api_prefixes", []), "pages": f.get("pages", []),
        })
    return {
        "release": RELEASE_NAME,
        "experimental_enabled": exp,
        "features": feats,
        "hidden_pages": sorted(p for f in feats if not f["enabled"] for p in f["pages"]),
        "excluded_pages": sorted(p for f in feats if not f["in_release"] for p in f["pages"]),
    }
