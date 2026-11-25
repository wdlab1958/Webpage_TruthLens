"""
core/model_inventory.py — 탐지기별 모델 설치/연결 상태 인벤토리 (2026-11-26, 상용화 하드닝 T3)

원칙: **모델이 없으면 점수를 만들지 않는다.**
  * 각 탐지 모듈이 요구하는 산출물(학습 체크포인트, 사전학습 가중치, Ollama 모델, 파이썬 패키지, 모델 파일)을
    선언하고, 값싼 존재 검사(파일 존재 / HF 캐시 디렉터리 / 패키지 find_spec)로 상태를 계산한다.
    무거운 모델을 실제로 메모리에 올리지는 않는다 — `installed` 는 "산출물이 디스크에 있음"을 뜻하고,
    `import_ok` 는 모듈 import self-test 결과다. Ollama 모델은 `ollama_models` 인자로 받은 실제 태그 목록과 대조한다.
  * status:
      READY          판정 경로에 연결(wired) + 필요한 산출물 전부 존재 → 실제 추론 결과를 낸다
      NOT_INSTALLED  필요한 모델/체크포인트가 없다 (또는 코드에 가중치 로더 자체가 없다) → "모델 미설치 — 판정 불가"
      NOT_WIRED      코드는 있으나 판정 경로에 연결되지 않았다 → 판정에 기여하지 않음
      LOAD_FAILED    모듈 import 실패
  * /health/models 가 이 인벤토리를 그대로 노출하고, `/ai/detection/*` 패널은 abstain_payload() 만 반환한다.
    해시·난수 기반 시연 점수는 어떤 설정으로도 생성되지 않는다.

이 모듈은 LLM/네트워크를 호출하지 않는다 (Ollama 태그 목록은 호출자가 넘긴다).
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SRC_ROOT = Path(__file__).resolve().parents[1]

ABSTAIN_STATUS = "MODEL_NOT_INSTALLED"
ABSTAIN_MESSAGE_KO = "모델 미설치 — 판정 불가"
ABSTAIN_MESSAGE_EN = "Model not installed — no verdict can be given"

STATUS_READY = "READY"
STATUS_NOT_INSTALLED = "NOT_INSTALLED"
STATUS_NOT_WIRED = "NOT_WIRED"
STATUS_LOAD_FAILED = "LOAD_FAILED"


def _hf_cache_dirs() -> List[Path]:
    dirs = []
    for env in ("HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        if os.getenv(env):
            dirs.append(Path(os.environ[env]))
    if os.getenv("HF_HOME"):
        dirs.append(Path(os.environ["HF_HOME"]) / "hub")
    dirs.append(Path.home() / ".cache" / "huggingface" / "hub")
    return dirs


def _hf_present(repo_id: str) -> bool:
    name = "models--" + repo_id.replace("/", "--")
    return any((d / name).is_dir() for d in _hf_cache_dirs())


def _pkg_present(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _file_present(path: str) -> bool:
    p = Path(os.path.expanduser(path))
    if not p.is_absolute():
        # relative paths are resolved the way the detectors resolve them: CWD first, then src/
        return p.exists() or (SRC_ROOT / p).exists()
    return p.exists()


# ── requirement constructors ─────────────────────────────────────────
def _trained(name: str, note: str = "") -> Dict[str, Any]:
    """A task-specific trained checkpoint for which the code has NO loader/default path.
    It can never be 'present' until a loader and a checkpoint are shipped."""
    return {"kind": "trained_checkpoint", "name": name, "loader_in_code": False,
            "note": note or "코드에 가중치 로더가 없고 학습 체크포인트가 배포되지 않음"}


def _ckpt(name: str, env: str, default: str) -> Dict[str, Any]:
    return {"kind": "checkpoint_file", "name": name, "env": env, "default_path": default, "loader_in_code": True}


def _hf(repo: str) -> Dict[str, Any]:
    return {"kind": "hf_model", "name": repo}


def _pkg(name: str) -> Dict[str, Any]:
    return {"kind": "python_package", "name": name}


def _file(name: str, path: str) -> Dict[str, Any]:
    return {"kind": "model_file", "name": name, "path": path}


def _ollama(slot: str) -> Dict[str, Any]:
    return {"kind": "ollama_model", "name": slot}


def _whisper(size: str) -> Dict[str, Any]:
    return {"kind": "model_file", "name": f"whisper-{size}", "path": f"~/.cache/whisper/{size}.pt"}


_FACE_TASK = _file("mediapipe face_landmarker.task", "models/face_landmarker.task")

# module id → requirements. Derived from the loaders actually present in src/detectors (2026-11-26).
REQUIREMENTS: Dict[int, List[Dict[str, Any]]] = {
    1: [_trained("ViT/Swin 딥페이크 분류 헤드")],
    2: [_hf("runwayml/stable-diffusion-v1-5"), _trained("DIRE 재구성오차 분류기")],
    3: [_hf("runwayml/stable-diffusion-v1-5"), _trained("DiffusionFake 분류기")],
    4: [_trained("DM 오케스트레이터 하위 탐지기(DIRE/SeDID/DiffusionFake)")],
    5: [_hf("google/ddpm-cifar10-32"), _trained("SeDID 분류기")],
    6: [_trained("블렌딩 경계(Face X-ray 계열) 네트워크")],
    7: [],
    8: [],
    9: [_ollama("vlm.primary")],
    10: [_trained("Xception/EfficientNet 딥페이크 미세조정 가중치")],
    11: [_trained("앙상블 구성 모델 가중치")],
    12: [_hf("openai/clip-vit-base-patch32")],
    13: [_pkg("mediapipe"), _FACE_TASK],
    14: [_ckpt("3-Class 분류기", "THREECLASS_CKPT", "models/three_class_classifier.pt")],
    15: [_hf("facebook/wav2vec2-base-960h"), _hf("facebook/hubert-base-ls960"), _hf("microsoft/wavlm-base-plus"),
         _trained("SSL 임베딩 → 스푸핑 분류 헤드")],
    16: [_trained("AASIST/RawNet2 계열 오디오 E2E 가중치")],
    17: [_trained("보코더 핑거프린트 분류기")],
    18: [_pkg("mediapipe"), _FACE_TASK],
    19: [],
    20: [_pkg("mediapipe"), _FACE_TASK],
    21: [_pkg("mediapipe"), _FACE_TASK],
    22: [_pkg("mediapipe"), _FACE_TASK],
    23: [],
    24: [],
    25: [_ckpt("Head-pose CNN", "HEADPOSE_CKPT", "models/head_pose_cnn.pt")],
    26: [],
    27: [_ckpt("Micro-expression AU 분류기", "MICROEXPR_CKPT", "models/micro_expression_au.pt")],
    28: [_pkg("whisper"), _whisper("base")],
    29: [],
    30: [],
    31: [],
    32: [_pkg("paddleocr")],
    33: [],
    34: [_pkg("c2pa")],
    35: [{"kind": "external_decoder", "name": "Google SynthID 공식 디코더", "loader_in_code": False,
          "note": "공식 SynthID 검출기 미연동 — 현재 구현은 통계적 워터마크 휴리스틱이며 SynthID 검증이 아님"}],
    36: [],
    37: [_trained("실시간 경량 CNN 가중치")],
    38: [_trained("실시간 경량 CNN 가중치")],
    39: [],
    40: [_trained("T-GD 백본/탐지·귀속 헤드 가중치 (config 경로 미설정)")],
}

# Modules that run in the verdict path even though one requirement is an optional enhancement:
# missing optional artifacts degrade the module (reported) but do not make it NOT_INSTALLED.
OPTIONAL_KINDS_BY_MODULE: Dict[int, tuple] = {
    34: ("python_package",),      # C2PA: without c2pa-python only a JUMBF marker scan runs (no signature verification)
    35: ("external_decoder",),    # SynthID: heuristic only
}


# Modules that run inside the pipeline but whose output is NOT an input of the verdict fusion
# (they only add provenance information to the tracking report). They are never "verdict capable".
PROVENANCE_ONLY_MODULES = (34, 35)


def _ollama_present(slot: str, configured: Dict[str, Any], installed: Optional[Iterable[str]]) -> Dict[str, Any]:
    kind, _, role = slot.partition(".")
    model = ((configured or {}).get(kind) or {}).get(role)
    if not model:
        return {"present": False, "model": None, "detail": "모델 슬롯 미설정"}
    if installed is None:
        return {"present": None, "model": model, "detail": "Ollama 태그 목록 미확인"}
    names = set(installed)
    ok = model in names or (":" not in model and f"{model}:latest" in names)
    return {"present": bool(ok), "model": model, "detail": "" if ok else "Ollama 에 해당 모델 태그 없음"}


def evaluate_requirement(req: Dict[str, Any], configured_models: Optional[Dict[str, Any]] = None,
                         ollama_models: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    out = dict(req)
    kind = req["kind"]
    if kind in ("trained_checkpoint", "external_decoder"):
        out["present"] = False
    elif kind == "checkpoint_file":
        path = os.getenv(req["env"], req["default_path"])
        out["path"] = path
        out["present"] = _file_present(path)
    elif kind == "hf_model":
        out["present"] = _hf_present(req["name"])
    elif kind == "python_package":
        out["present"] = _pkg_present(req["name"])
    elif kind == "model_file":
        out["present"] = _file_present(req["path"])
    elif kind == "ollama_model":
        out.update(_ollama_present(req["name"], configured_models or {}, ollama_models))
    else:  # pragma: no cover - defensive
        out["present"] = False
    return out


def build_inventory(self_test: Optional[Dict[str, Any]] = None,
                    configured_models: Optional[Dict[str, Any]] = None,
                    ollama_models: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Return the per-detector inventory.

    self_test: core.module_registry.run_self_test() output (for import_ok); optional.
    configured_models: OllamaModelManager.get_model_info() (llm/vlm slots); optional.
    ollama_models: names actually installed in Ollama (None = could not be queried).
    """
    from core.module_registry import MODULES, DEMO_PANELS

    loaded = {}
    for r in (self_test or {}).get("modules", []):
        loaded[r["id"]] = (r.get("loaded"), r.get("error"))
    panels_by_module: Dict[int, List[str]] = {}
    for path, meta in DEMO_PANELS.items():
        for mid in meta.get("module_ids", []):
            panels_by_module.setdefault(mid, []).append(path)

    detectors = []
    for m in MODULES:
        reqs = [evaluate_requirement(r, configured_models, ollama_models) for r in REQUIREMENTS.get(m["id"], [])]
        optional_kinds = OPTIONAL_KINDS_BY_MODULE.get(m["id"], ())
        missing = [r for r in reqs if r.get("present") is False and r["kind"] not in optional_kinds]
        degraded = [r for r in reqs if r.get("present") is False and r["kind"] in optional_kinds]
        unknown = [r for r in reqs if r.get("present") is None]
        import_ok, import_err = loaded.get(m["id"], (None, None))
        if import_ok is False:
            status = STATUS_LOAD_FAILED
        elif missing:
            status = STATUS_NOT_INSTALLED
        elif not m["wired"]:
            status = STATUS_NOT_WIRED
        else:
            status = STATUS_READY
        detectors.append({
            "id": m["id"], "name": m["name"], "domain": m["domain"], "file": m["file"],
            "wired_into_verdict": bool(m["wired"]),
            "import_ok": import_ok, "import_error": import_err,
            "status": status,
            "verdict_capable": status == STATUS_READY and m["id"] not in PROVENANCE_ONLY_MODULES,
            "used_in_verdict": bool(m["wired"]) and m["id"] not in PROVENANCE_ONLY_MODULES,
            "degraded": bool(degraded),
            "requirements": reqs,
            "missing": [r["name"] for r in missing],
            "degraded_missing": [r["name"] for r in degraded],
            "unverified": [r["name"] for r in unknown],
            "panels": panels_by_module.get(m["id"], []),
            "message": ("판정 융합 미사용 — 출처 참고 정보만 제공 (검증 수준은 결과의 verification 필드)"
                        if status == STATUS_READY and m["id"] in PROVENANCE_ONLY_MODULES else
                        None if status == STATUS_READY else
                        ABSTAIN_MESSAGE_KO if status == STATUS_NOT_INSTALLED else
                        "판정 경로 미연결 — 판정에 기여하지 않음" if status == STATUS_NOT_WIRED else
                        "모듈 로드 실패 — 판정 불가"),
        })
    counts: Dict[str, int] = {}
    for d in detectors:
        counts[d["status"]] = counts.get(d["status"], 0) + 1
    return {
        "total": len(detectors),
        "counts": counts,
        "verdict_capable": [d["id"] for d in detectors if d["verdict_capable"]],
        "ollama_models_checked": ollama_models is not None,
        "detectors": detectors,
        "note": ("installed 는 산출물 존재 검사이며 모델을 메모리에 올려 검증한 것이 아니다. "
                 "READY 가 아닌 탐지기는 어떤 점수도 내지 않는다."),
    }


def abstain_payload(panel_path: str, module_ids: Optional[List[int]] = None,
                    inventory: Optional[Dict[str, Any]] = None, **extra: Any) -> Dict[str, Any]:
    """The only body an unavailable `/ai/detection/*` panel may return: an explicit abstention.

    No score, probability, heatmap or per-file row is ever included."""
    by_id = {d["id"]: d for d in (inventory or {}).get("detectors", [])}
    mods = []
    for mid in module_ids or []:
        d = by_id.get(mid)
        if d:
            mods.append({"id": mid, "name": d["name"], "status": d["status"], "missing": d["missing"]})
        else:
            mods.append({"id": mid})
    body: Dict[str, Any] = {
        "status": ABSTAIN_STATUS,
        "abstain": True,
        "verdict": None,
        "message": ABSTAIN_MESSAGE_KO,
        "message_en": ABSTAIN_MESSAGE_EN,
        "detail": ("이 패널이 요구하는 탐지 모델이 설치되어 있지 않거나 판정 경로에 연결되어 있지 않습니다. "
                   "점수·확률·히트맵은 생성되지 않습니다. 설치 상태는 GET /health/models 에서 확인하십시오."),
        "implemented": False,
        "demo": False,
        "data_source": "NONE",
        "panel": panel_path,
        "module_ids": list(module_ids or []),
        "modules": mods,
        "results": [],
        "total": 0,
        "summary": None,
    }
    body.update(extra)
    return body
