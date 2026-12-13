"""
realtime/frame_model.py — 실시간 프레임 분류 모델 레지스트리 (ONNX)

모델은 `TRUTHLENS_RT_MODEL_DIR`(기본 ./models/realtime) 에 `<id>.onnx` 와 모델 카드 `<id>.json` 쌍으로 둔다.
모델 카드 예:
  {"name": "...", "source": "HF repo / 라이선스", "input_size": 224, "mean": [..], "std": [..],
   "color": "RGB", "crop": "face", "fake_index": 1, "softmax": true,
   "metrics": {"dataset": "...", "auc": 0.0, "eer": 0.0, "measured_at": "...", "report": "path"}}
metrics 가 없으면 정확도는 '미측정'으로 표시한다. 모델이 없으면 점수를 만들지 않는다(None).
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from loguru import logger

MODEL_DIR = Path(os.getenv("TRUTHLENS_RT_MODEL_DIR", "./models/realtime"))
_cache: Dict[str, Any] = {}
_lock = threading.Lock()


def list_models() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = [{
        "id": "none", "name": "프레임 분류 모델 없음 (IAD·챌린지·필터 신호만)", "type": "signals_only",
        "accuracy": None, "metrics_source": "n/a",
        "description": "학습된 프레임 분류 모델을 쓰지 않음 — 딥페이크 점수는 생성하지 않는다."}]
    if MODEL_DIR.exists():
        for f in sorted(MODEL_DIR.glob("*.onnx")):
            card_p = f.with_suffix(".json")
            card = json.loads(card_p.read_text(encoding="utf-8")) if card_p.exists() else {}
            m = card.get("metrics") or {}
            out.append({
                "id": f.stem, "name": card.get("name", f.name), "type": "onnx", "source": card.get("source"),
                "size_mb": round(f.stat().st_size / 1048576, 2),
                "accuracy": m.get("auc"), "eer": m.get("eer"), "dataset": m.get("dataset"),
                "metrics_source": "measured" if m else "unmeasured", "has_card": card_p.exists(),
                "description": card.get("description", ""),
            })
    return out


def _load(model_id: str):
    with _lock:
        if model_id in _cache:
            return _cache[model_id]
        path = MODEL_DIR / f"{model_id}.onnx"
        card_p = path.with_suffix(".json")
        if not path.exists() or not card_p.exists():
            _cache[model_id] = None
            return None
        import onnxruntime as ort
        prov = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
        sess = ort.InferenceSession(str(path), providers=prov)
        card = json.loads(card_p.read_text(encoding="utf-8"))
        _cache[model_id] = (sess, card)
        logger.info(f"realtime frame model loaded: {model_id} ({prov[0]})")
        return _cache[model_id]


def _crop(frame: np.ndarray, landmarks, margin: float = 0.25) -> Optional[np.ndarray]:
    if not landmarks:
        return None
    h, w = frame.shape[:2]
    xs = [p["x"] * w for p in landmarks]
    ys = [p["y"] * h for p in landmarks]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    s = max(x1 - x0, y1 - y0) * (1 + margin)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    a, b = int(max(0, cx - s / 2)), int(max(0, cy - s / 2))
    c, d = int(min(w, cx + s / 2)), int(min(h, cy + s / 2))
    return frame[b:d, a:c] if c - a > 16 and d - b > 16 else None


def score_frame(model_id: str, frame: np.ndarray, landmarks=None) -> Optional[Dict[str, Any]]:
    if not model_id or model_id in ("none", "default"):
        return None
    loaded = _load(model_id)
    if loaded is None:
        return {"model": model_id, "score": None, "status": "model_not_installed"}
    sess, card = loaded
    img = frame
    if card.get("crop", "face") == "face":
        img = _crop(frame, landmarks)
        if img is None:
            return {"model": model_id, "score": None, "status": "no_face"}
    size = int(card.get("input_size", 224))
    x = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA)
    if card.get("color", "RGB") == "RGB":
        x = cv2.cvtColor(x, cv2.COLOR_BGR2RGB)
    x = x.astype(np.float32) / 255.0
    x = (x - np.array(card.get("mean", [0.5] * 3), np.float32)) / np.array(card.get("std", [0.5] * 3), np.float32)
    x = np.transpose(x, (2, 0, 1))[None]
    logits = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
    logits = np.atleast_1d(logits).astype(np.float64)
    if logits.size == 1:
        p = float(1 / (1 + np.exp(-logits[0])))
    else:
        e = np.exp(logits - logits.max())
        p = float((e / e.sum())[int(card.get("fake_index", 1))])
    return {"model": model_id, "score": round(p, 4), "status": "scored",
            "metrics_source": "measured" if card.get("metrics") else "unmeasured"}
