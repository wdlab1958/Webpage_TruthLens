"""
detectors/panels/runner.py — 개별 탐지 패널 14종 실행·모델 카드·결과 저장 (2026-12-13)

패널 종류
  model      공개 사전학습 모델의 p_fake 를 낸다. 판정(REAL/FAKE/UNCERTAIN)은 모델 카드가
             verdict_enabled=true 이고 임계값(tune 분할에서 결정)이 있을 때만 낸다. 아니면 verdict=None.
  composite  3-Class: 생성 탐지(dm) + 얼굴 조작 탐지(vit) 점수를 합쳐 실제/조작/완전합성 확률을 낸다.
  signal     측정 전용. 확률·판정 없이 측정값과 그래프만 낸다.

모델 카드: services/ai-core/model_cards/detection/<panel>.json — 평가 데이터, held-out 지표, 임계값.
결과 저장: logs/panel_results/<panel>.json (최근 200건). 업로드 파일은 분석 후 지운다(파일 이름만 남김).
판정 융합(VerdictV2)에는 아직 연결하지 않는다 — 패널은 독립 분석 도구다 (MC Fusion 단계에서 실측 후 연결).
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from detectors.panels import media, models, signals

CARD_DIR = Path(__file__).resolve().parents[3] / "model_cards" / "detection"
MAX_STORED = 200

PANELS: Dict[str, Dict[str, Any]] = {
    "dm": {"title": "확산모델(DM) 생성 이미지 탐지", "kind": "model", "media": ["image", "video"],
           "components": ["aigen_swin_umm", "aigen_swinv2_hs"],
           "desc": "이미지 전체를 보고 AI 생성(확산모델 등) 여부를 추정하는 공개 Swin 계열 분류기 2종"},
    "vit-analysis": {"title": "ViT 얼굴 딥페이크 분석", "kind": "model", "media": ["image", "video"],
                     "components": ["deepfake_vit_v2", "deepfake_vit_dima"], "attention": "deepfake_vit_v2",
                     "desc": "얼굴 영역을 잘라 ViT 딥페이크 분류기 2종으로 점수를 내고, 어텐션 롤아웃으로 주목 영역을 보여준다"},
    "foundation-models": {"title": "파운데이션 모델(UnivFD) 탐지", "kind": "model", "media": ["image", "video"],
                          "components": ["univfd_clip_l14"],
                          "desc": "CLIP ViT-L/14 고정 특징 위의 선형 분류기 (Ojha et al., CVPR 2023)"},
    "three-class": {"title": "3-Class 분류 (실제 / 얼굴 조작 / 완전 합성)", "kind": "composite", "media": ["image", "video"],
                    "components": ["aigen_swin_umm", "aigen_swinv2_hs", "deepfake_vit_v2", "deepfake_vit_dima"],
                    "groups": {"synthetic": ["aigen_swin_umm", "aigen_swinv2_hs"], "manipulated": ["deepfake_vit_v2", "deepfake_vit_dima"]},
                    "desc": "생성 탐지 점수와 얼굴 조작 점수를 합쳐 세 범주 확률을 낸다"},
    "audio-ssl": {"title": "SSL 음성 딥페이크 탐지", "kind": "model", "media": ["audio", "video"],
                  "components": ["audio_w2v2_melody", "audio_w2v2_mo", "audio_xlsr_gustking", "audio_w2v2_gary"],
                  "eval_exclude": ["audio_w2v2_gary"],  # 평가 데이터로 학습된 모델 — 앙상블·임계값 결정에서 제외
                  "desc": "wav2vec2 / XLS-R 자기지도 음성 모델을 미세조정한 공개 분류기 4종 (4초 창 평균)"},
    "frequency-analysis": {"title": "주파수 도메인 분석", "kind": "signal", "media": ["image", "video"],
                           "desc": "2D FFT 방사 스펙트럼, 고주파 비율, 주기 피크(업샘플링 격자 후보)"},
    "blending-analysis": {"title": "블렌딩 경계 분석", "kind": "signal", "media": ["image", "video"],
                          "desc": "얼굴 윤곽 안/밖의 색·잡음·기울기 차이 측정"},
    "temporal-analysis": {"title": "시간 일관성 분석", "kind": "signal", "media": ["video"],
                          "desc": "광학 흐름(Farneback)과 프레임 차이의 시간 변화"},
    "lip-forensics": {"title": "립싱크 포렌식", "kind": "signal", "media": ["video"],
                      "desc": "입 벌림과 음성 크기의 지연별 상관"},
    "micro-expression": {"title": "미세 표정 분석", "kind": "signal", "media": ["video"],
                         "desc": "MediaPipe blendshape 52종 시계열에서 0.5초 이내 짧은 표정 변화 측정"},
    "gaze-analysis": {"title": "양안 시선 분석", "kind": "signal", "media": ["video"],
                      "desc": "홍채 위치로 좌·우 눈 시선의 동조성과 도약 운동 측정"},
    "head-pose": {"title": "머리 자세 역학", "kind": "signal", "media": ["video"],
                  "desc": "얼굴 변환 행렬에서 yaw/pitch/roll, 각속도, 떨림 측정"},
    "audio-forensics": {"title": "오디오 포렌식", "kind": "signal", "media": ["audio", "video"],
                        "desc": "대역 제한, 잡음 바닥, 디지털 무음, 기본주파수 흔들림 측정"},
    "vocoder-id": {"title": "보코더 흔적 측정", "kind": "signal", "media": ["audio", "video"],
                   "desc": "스펙트럼 물결·고대역 에너지·위상 일관성 측정 (보코더 종류 귀속은 하지 않음)"},
}


# ── model cards ──────────────────────────────────────────────────────
def card(panel: str) -> Optional[Dict[str, Any]]:
    p = CARD_DIR / f"{panel}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def panel_status(panel: str) -> Dict[str, Any]:
    cfg = PANELS[panel]
    comps = [models.describe(c) for c in cfg.get("components", [])]
    missing = [c["repo"] for c in comps if not c["installed"]]
    c = card(panel)
    if cfg["kind"] == "signal":
        state = "MEASUREMENT_ONLY"
    elif missing:
        state = "MODEL_NOT_INSTALLED"
    elif c and c.get("verdict_enabled"):
        state = "READY"
    else:
        state = "SCORE_ONLY"
    return {"panel": panel, "title": cfg["title"], "kind": cfg["kind"], "media": cfg["media"], "desc": cfg["desc"],
            "state": state, "components": comps, "missing": missing,
            "model_card": _card_summary(c), "in_verdict_fusion": False}


def _card_summary(c: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not c:
        return None
    keep = ("version", "evaluated_at", "dataset", "split", "heldout", "per_component", "thresholds",
            "verdict_enabled", "verdict_rule", "limitations", "caveats", "ensemble")
    return {k: c[k] for k in keep if k in c}


# ── analysis ─────────────────────────────────────────────────────────
def _frames_for_models(path: str, mtype: str) -> List[np.ndarray]:
    if mtype == "image":
        im = media.load_image_rgb(path)
        return [] if im is None else [im]
    return media.read_video(path, n_even=8, max_seconds=30).frames


def _score_images(cfg: Dict[str, Any], frames: List[np.ndarray], want_attention: Optional[str]) -> Dict[str, Any]:
    comps = cfg["components"]
    need_face = any(models.SPECS[c].get("input") == "face" for c in comps)
    crops: List[Optional[np.ndarray]] = [media.face_crop(f) for f in frames] if need_face else []
    face_frames = [c for c in crops if c is not None]
    out: Dict[str, Any] = {"components": {}, "frames_used": len(frames), "faces_found": len(face_frames) if need_face else None}
    for cid in comps:
        spec = models.SPECS[cid]
        imgs = face_frames if spec.get("input") == "face" else frames
        if not imgs:
            out["components"][cid] = {"p_fake": None, "note": "얼굴 없음" if spec.get("input") == "face" else "프레임 없음"}
            continue
        r = models.get(cid).predict_images(imgs, attention=(cid == want_attention))
        ps = r["p_fake"]
        out["components"][cid] = {"p_fake": round(float(np.mean(ps)), 4), "per_frame": [round(p, 4) for p in ps],
                                  "device": models.get(cid).device}
        if r.get("attention"):
            k = int(np.argmax(ps))
            out["attention"] = {"model": cid, "frame_index": k, "grid": r["attention"][k],
                                "method": "attention rollout (Abnar & Zuidema, 2020) — 얼굴 크롭 기준"}
    return out


def _score_audio(cfg: Dict[str, Any], wave: np.ndarray, sr: int) -> Dict[str, Any]:
    out: Dict[str, Any] = {"components": {}, "audio_seconds": round(len(wave) / sr, 2)}
    for cid in cfg["components"]:
        r = models.get(cid).predict_audio(wave, sr)
        ps = r["p_fake"]
        out["components"][cid] = {"p_fake": round(float(np.mean(ps)), 4) if ps else None,
                                  "per_window": [round(p, 4) for p in ps], "window_s": r.get("window_s"),
                                  "device": models.get(cid).device}
    return out


def ensemble(comp: Dict[str, Dict[str, Any]], ids: List[str]) -> Optional[float]:
    vals = [comp[c]["p_fake"] for c in ids if c in comp and comp[c].get("p_fake") is not None]
    return round(float(np.mean(vals)), 4) if vals else None


def decide(score: Optional[float], c: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if score is None:
        return {"verdict": None, "verdict_reason": "점수를 만들 입력이 없습니다 (얼굴·음성 없음 등)."}
    if not c:
        return {"verdict": None, "verdict_reason": "모델 카드(실측 평가)가 없어 판정하지 않습니다. 점수는 참고용입니다."}
    if not c.get("verdict_enabled"):
        return {"verdict": None, "verdict_reason": c.get("verdict_disabled_reason") or "실측 기준 미달로 판정을 끄고 점수만 보여줍니다."}
    t = c["thresholds"]
    if score >= t["fake_at"]:
        v = "FAKE"
    elif score <= t["real_at"]:
        v = "REAL"
    else:
        v = "UNCERTAIN"
    return {"verdict": v, "verdict_reason": f"held-out 실측 기준 임계값 (FAKE ≥ {t['fake_at']}, REAL ≤ {t['real_at']})"}


def decide_three(p_synth: Optional[float], p_manip: Optional[float], c: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if p_synth is None and p_manip is None:
        return {"verdict": None, "probs": None, "verdict_reason": "점수를 만들 입력이 없습니다."}
    ps = p_synth if p_synth is not None else 0.0
    pm = p_manip if p_manip is not None else 0.0
    probs = {"real": round((1 - ps) * (1 - pm), 4), "manipulated": round((1 - ps) * pm, 4), "synthetic": round(ps, 4)}
    if not c or not c.get("verdict_enabled"):
        return {"verdict": None, "probs": probs,
                "verdict_reason": (c or {}).get("verdict_disabled_reason") or "모델 카드(실측 평가)가 없어 판정하지 않습니다."}
    t = c["thresholds"]
    if ps >= t["synthetic_at"]:
        v = "SYNTHETIC"
    elif p_manip is not None and pm >= t["manipulated_at"]:
        v = "MANIPULATED"
    elif ps <= t["real_synth_max"] and (p_manip is None or pm <= t["real_manip_max"]):
        v = "REAL"
    else:
        v = "UNCERTAIN"
    return {"verdict": v, "probs": probs, "verdict_reason": "held-out 실측 기준 임계값"}


_run_lock = threading.Lock()   # one heavy analysis at a time (GPU memory)


def analyze(panel: str, path: str, filename: str, owner: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = PANELS[panel]
    mtype = media.media_type(path)
    if mtype not in cfg["media"]:
        raise ValueError(f"이 패널은 {', '.join(cfg['media'])} 만 받습니다 (받은 형식: {mtype}).")
    st = panel_status(panel)
    if st["state"] == "MODEL_NOT_INSTALLED":
        raise RuntimeError("모델 미설치 — 판정 불가: " + ", ".join(st["missing"]))
    t0 = time.time()
    c = card(panel)
    rec: Dict[str, Any] = {"id": uuid.uuid4().hex[:12], "panel": panel, "filename": filename, "media_type": mtype,
                           "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": cfg["kind"],
                           "owner_id": (owner or {}).get("id"), "model_card_version": (c or {}).get("version")}
    with _run_lock:
        if cfg["kind"] in ("model", "composite"):
            if mtype == "audio" or panel == "audio-ssl":
                wave, sr = media.load_audio(path)
                if wave is None or len(wave) < sr:
                    raise ValueError("1초 이상의 음성을 읽지 못했습니다.")
                body = _score_audio(cfg, wave, sr)
            else:
                frames = _frames_for_models(path, mtype)
                if not frames:
                    raise ValueError("이미지/프레임을 읽지 못했습니다.")
                body = _score_images(cfg, frames, cfg.get("attention"))
            rec.update(body)
            if cfg["kind"] == "composite":
                g = cfg["groups"]
                ps, pm = ensemble(body["components"], g["synthetic"]), ensemble(body["components"], g["manipulated"])
                rec["scores"] = {"p_synthetic": ps, "p_manipulated": pm}
                rec.update(decide_three(ps, pm, c))
                rec["score"] = None
            else:
                ids = (c or {}).get("ensemble") or cfg["components"]
                rec["score"] = ensemble(body["components"], ids)
                rec["ensemble"] = ids
                rec.update(decide(rec["score"], c))
        else:
            rec.update(_run_signal(panel, path, mtype))
            rec["score"] = None
            rec["verdict"] = None
            rec["verdict_reason"] = "측정 전용 패널 — 확률·판정을 만들지 않습니다."
    rec["elapsed_s"] = round(time.time() - t0, 2)
    _store(panel, rec)
    return rec


def _run_signal(panel: str, path: str, mtype: str) -> Dict[str, Any]:
    if panel in ("frequency-analysis", "blending-analysis"):
        if mtype == "image":
            im = media.load_image_rgb(path)
        else:  # first of 8 evenly spaced frames that shows a face (else the middle frame)
            fr = media.read_video(path, n_even=8, max_seconds=30).frames
            im = next((f for f in fr if media.face_landmarks(f) is not None), fr[len(fr) // 2] if fr else None)
        if im is None:
            raise ValueError("이미지/프레임을 읽지 못했습니다.")
        return signals.frequency(im) if panel == "frequency-analysis" else signals.blending(im)
    if panel in ("audio-forensics", "vocoder-id"):
        wave, sr = media.load_audio(path, sr=16000 if panel == "audio-forensics" else 22050)
        if wave is None or len(wave) < sr:
            raise ValueError("1초 이상의 음성을 읽지 못했습니다.")
        out = signals.audio_forensics(wave, sr) if panel == "audio-forensics" else signals.vocoder_traces(wave, sr)
        out["audio_seconds"] = round(len(wave) / sr, 2)
        return out
    vf = media.read_video(path, max_seconds=20, target_fps=10)
    if len(vf.frames) < 5:
        raise ValueError("영상 프레임을 충분히 읽지 못했습니다.")
    track = signals._face_track(vf)
    fn = {"temporal-analysis": signals.temporal, "micro-expression": signals.micro_expression,
          "gaze-analysis": signals.gaze, "head-pose": signals.head_pose}.get(panel)
    if fn is not None:
        out = fn(vf, track=track)
    else:  # lip-forensics
        wave, sr = media.load_audio(path, sr=16000, max_seconds=20)
        out = signals.lip_sync(vf, wave, sr, track=track)
    out["frames_analyzed"] = len(vf.frames)
    out["sample_fps"] = round(vf.fps, 2)
    return out


# ── storage ──────────────────────────────────────────────────────────
_store_lock = threading.Lock()


def _store_path(panel: str) -> Path:
    import os
    from core import paths
    d = Path(os.environ["TRUTHLENS_PANEL_RESULTS_DIR"]) if os.getenv("TRUTHLENS_PANEL_RESULTS_DIR") \
        else paths.logs_dir() / "panel_results"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{panel}.json"


def _load(panel: str) -> List[Dict[str, Any]]:
    p = _store_path(panel)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def _store(panel: str, rec: Dict[str, Any]) -> None:
    with _store_lock:
        rows = _load(panel)
        rows.insert(0, rec)
        p = _store_path(panel)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows[:MAX_STORED], ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)


def _visible(rec: Dict[str, Any], user: Optional[Dict[str, Any]]) -> bool:
    if user is None or user.get("role") == "ADMIN":
        return True
    return rec.get("owner_id") in (None, user.get("id"))


def list_results(panel: str, user: Optional[Dict[str, Any]] = None, limit: int = 50) -> Dict[str, Any]:
    rows = [r for r in _load(panel) if _visible(r, user)][:limit]
    lite = []
    for r in rows:
        x = {k: r.get(k) for k in ("id", "filename", "media_type", "created_at", "score", "verdict", "scores", "probs",
                                   "elapsed_s", "model_card_version")}
        if r.get("components"):
            x["components"] = {k: v.get("p_fake") for k, v in r["components"].items()}
        if r.get("measurements"):
            x["measurements"] = {k: v.get("value") for k, v in r["measurements"].items()}
        lite.append(x)
    st = panel_status(panel)
    return {**st, "status": st["state"], "abstain": st["state"] == "MODEL_NOT_INSTALLED",
            "results": lite, "total": len(lite), "data_source": "panel_analysis"}


def get_result(panel: str, rid: str, user: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    for r in _load(panel):
        if r.get("id") == rid and _visible(r, user):
            return r
    return None


def delete_owner_results(owner_id: str) -> int:
    """Retention hook: drop every stored panel result of a user."""
    n = 0
    with _store_lock:
        for panel in PANELS:
            rows = _load(panel)
            keep = [r for r in rows if r.get("owner_id") != owner_id]
            if len(keep) != len(rows):
                n += len(rows) - len(keep)
                _store_path(panel).write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
    return n


def purge_older_than(days: int) -> int:
    """Retention: drop stored panel results older than `days` (created_at)."""
    import datetime as _dt
    cutoff = _dt.datetime.now().astimezone() - _dt.timedelta(days=days)
    n = 0
    with _store_lock:
        for panel in PANELS:
            rows = _load(panel)
            keep = []
            for r in rows:
                try:
                    ts = _dt.datetime.strptime(r.get("created_at", ""), "%Y-%m-%dT%H:%M:%S%z")
                except ValueError:
                    ts = None
                if ts is not None and ts < cutoff:
                    n += 1
                else:
                    keep.append(r)
            if len(keep) != len(rows):
                _store_path(panel).write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
    return n
