"""
detectors/panels/models.py — 공개 사전학습 탐지 모델 래퍼 (2026-12-13)

원칙
  * 모델은 저장소에 넣지 않는다. HF 캐시에 **고정 리비전**으로 받아 두고 local_files_only 로만 연다
    (요청 처리 중 네트워크 다운로드 없음). 설치는 `python -m detectors.panels.models --download`.
  * 각 모델은 출처·라이선스·리비전·'가짜' 라벨 이름을 선언한다. 출력은 p_fake (해당 라벨의 softmax/sigmoid) 하나다.
  * 상용 사용이 막힌 라이선스(NC 등)는 넣지 않는다.
  * 점수의 의미(정확도)는 모델 카드(model_cards/detection/*.json)의 실측값으로만 말한다. 여기서는 숫자만 만든다.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from loguru import logger

SRC_ROOT = Path(__file__).resolve().parents[2]
UNIVFD_FC = SRC_ROOT / "models" / "weights" / "univfd_fc_weights.pth"
UNIVFD_FC_SHA256 = "477100745713bcc957beb2b40859536859b6483fd6301b3b9293151b194c7847"
UNIVFD_FC_URL = "https://github.com/WisconsinAIVision/UniversalFakeDetect/raw/main/pretrained_weights/fc_weights.pth"

# id → spec. kind: image_cls (face crop or full image), audio_cls, univfd
SPECS: Dict[str, Dict[str, Any]] = {
    "deepfake_vit_v2": {
        "repo": "prithivMLmods/Deep-Fake-Detector-v2-Model", "revision": "3a99ae26f52c7ac7c3a53103b6cf3a8b617f7093",
        "license": "Apache-2.0", "kind": "image_cls", "input": "face", "fake_label": "Deepfake",
        "arch": "ViT-B/16 (google/vit-base-patch16-224-in21k 미세조정)", "files": ["config.json", "model.safetensors", "preprocessor_config.json"]},
    "deepfake_vit_dima": {
        "repo": "dima806/deepfake_vs_real_image_detection", "revision": "29e4cf9efc543845610045f6ba7e88e5cf9d9301",
        "license": "Apache-2.0", "kind": "image_cls", "input": "face", "fake_label": "Fake",
        "arch": "ViT-B/16", "files": ["config.json", "model.safetensors", "pytorch_model.bin", "preprocessor_config.json"]},
    "aigen_swin_umm": {
        "repo": "umm-maybe/AI-image-detector", "revision": "c7e223baf11bc40528af364ba7bdea030ef42f9e",
        "license": "CC-BY-4.0", "kind": "image_cls", "input": "full", "fake_label": "artificial",
        "arch": "Swin-B", "files": ["config.json", "pytorch_model.bin", "preprocessor_config.json"]},
    "aigen_swinv2_hs": {
        "repo": "haywoodsloan/ai-image-detector-deploy", "revision": "4ae1822603cb1ec980c217cfde1ef1b8e0477a16",
        "license": "Apache-2.0", "kind": "image_cls", "input": "full", "fake_label": "artificial",
        "arch": "SwinV2", "files": ["config.json", "model.safetensors", "preprocessor_config.json"]},
    "univfd_clip_l14": {
        "repo": "openai/clip-vit-large-patch14", "revision": "32bd64288804d66eefd0ccbe215aa642df71cc41",
        "license": "MIT (CLIP) + MIT (UnivFD 선형 헤드, Ojha et al. CVPR 2023)", "kind": "univfd", "input": "full",
        "fake_label": "fake", "arch": "CLIP ViT-L/14 고정 특징 + 선형 분류기",
        "files": ["config.json", "model.safetensors", "preprocessor_config.json"]},
    "audio_w2v2_melody": {
        "repo": "MelodyMachine/Deepfake-audio-detection-V2", "revision": "de3cde5a29c449bb5268814e421b46bf6ebdcd72",
        "license": "Apache-2.0", "kind": "audio_cls", "fake_label": "fake", "arch": "wav2vec2-base",
        "files": ["config.json", "model.safetensors", "preprocessor_config.json"]},
    "audio_w2v2_mo": {
        "repo": "mo-thecreator/Deepfake-audio-detection", "revision": "e4d9874b493362149cec96ced85f00b00b1a04c0",
        "license": "Apache-2.0", "kind": "audio_cls", "fake_label": "fake", "arch": "wav2vec2-base",
        "files": ["config.json", "model.safetensors", "preprocessor_config.json"]},
    "audio_xlsr_gustking": {
        "repo": "Gustking/wav2vec2-large-xlsr-deepfake-audio-classification", "revision": "f7050b586236dc910d1157f430def2d0647b02b4",
        "license": "Apache-2.0", "kind": "audio_cls", "fake_label": "fake", "arch": "wav2vec2-large-xlsr-53",
        "files": ["config.json", "model.safetensors", "preprocessor_config.json"]},
    "audio_w2v2_gary": {
        "repo": "garystafford/wav2vec2-deepfake-voice-detector", "revision": "c66306024a7ede0be291e9c4558b37634782dc4e",
        "license": "Apache-2.0", "kind": "audio_cls", "fake_label": "fake", "arch": "wav2vec2-base",
        "files": ["config.json", "model.safetensors", "preprocessor_config.json"]},
}


def _snapshot_dir(spec: Dict[str, Any]) -> Optional[Path]:
    from core.model_inventory import _hf_cache_dirs
    name = "models--" + spec["repo"].replace("/", "--")
    for d in _hf_cache_dirs():
        p = d / name / "snapshots" / spec["revision"]
        if (p / "config.json").exists():
            return p
    return None


def installed(model_id: str) -> bool:
    spec = SPECS[model_id]
    if _snapshot_dir(spec) is None:
        return False
    return UNIVFD_FC.exists() if spec["kind"] == "univfd" else True


def describe(model_id: str) -> Dict[str, Any]:
    s = SPECS[model_id]
    return {"id": model_id, "repo": s["repo"], "revision": s["revision"][:12], "license": s["license"],
            "arch": s["arch"], "input": s.get("input", "audio"), "installed": installed(model_id)}


def device() -> str:
    try:
        import torch
        if os.getenv("TRUTHLENS_PANEL_DEVICE", "auto") != "cpu" and torch.cuda.is_available():
            free, _ = torch.cuda.mem_get_info()
            if free > 1.5 * 2**30:
                return "cuda"
    except Exception:
        pass
    return "cpu"


class _Loaded:
    def __init__(self, model_id: str):
        import torch
        self.id = model_id
        self.spec = SPECS[model_id]
        snap = _snapshot_dir(self.spec)
        if snap is None:
            raise FileNotFoundError(f"model {self.spec['repo']}@{self.spec['revision'][:12]} not installed")
        self.device = device()
        self.dtype = torch.float16 if self.device == "cuda" else torch.float32
        kind = self.spec["kind"]
        if kind == "image_cls":
            from transformers import AutoImageProcessor, AutoModelForImageClassification
            self.proc = AutoImageProcessor.from_pretrained(snap, local_files_only=True)
            kw = {"attn_implementation": "eager"} if "vit" in self.id else {}
            self.model = AutoModelForImageClassification.from_pretrained(snap, local_files_only=True, **kw)
            self.fake_idx = self._label_index(self.model.config.id2label)
        elif kind == "audio_cls":
            from transformers import AutoFeatureExtractor, AutoModelForAudioClassification
            self.proc = AutoFeatureExtractor.from_pretrained(snap, local_files_only=True)
            self.model = AutoModelForAudioClassification.from_pretrained(snap, local_files_only=True)
            self.fake_idx = self._label_index(self.model.config.id2label)
        elif kind == "univfd":
            from transformers import CLIPImageProcessor, CLIPVisionModelWithProjection
            self.proc = CLIPImageProcessor.from_pretrained(snap, local_files_only=True)
            self.model = CLIPVisionModelWithProjection.from_pretrained(snap, local_files_only=True)
            fc = torch.load(UNIVFD_FC, map_location="cpu")
            self.fc_w, self.fc_b = fc["weight"].float(), fc["bias"].float()
        self.model.to(self.device, dtype=self.dtype).eval()

    def _label_index(self, id2label: Dict[Any, str]) -> int:
        want = self.spec["fake_label"].lower()
        for k, v in id2label.items():
            if str(v).lower() == want:
                return int(k)
        raise ValueError(f"{self.id}: fake label '{want}' not in {id2label}")

    def predict_images(self, images: List[np.ndarray], attention: bool = False) -> Dict[str, Any]:
        import torch
        out: Dict[str, Any] = {}
        with torch.inference_mode():
            if self.spec["kind"] == "univfd":
                px = self.proc(images=images, return_tensors="pt")["pixel_values"].to(self.device, self.dtype)
                emb = self.model(pixel_values=px).image_embeds.float().cpu()
                logit = emb @ self.fc_w.T + self.fc_b
                out["p_fake"] = torch.sigmoid(logit).squeeze(-1).tolist()
                return out
            px = self.proc(images=images, return_tensors="pt")["pixel_values"].to(self.device, self.dtype)
            res = self.model(pixel_values=px, output_attentions=attention and "vit" in self.id)
            prob = torch.softmax(res.logits.float(), dim=-1).cpu()
            out["p_fake"] = prob[:, self.fake_idx].tolist()
            if attention and getattr(res, "attentions", None):
                out["attention"] = [attention_rollout([a[i:i + 1].float().cpu() for a in res.attentions])
                                    for i in range(len(images))]
        return out

    def predict_audio(self, wave: np.ndarray, sr: int, window_s: float = 4.0, max_windows: int = 15) -> Dict[str, Any]:
        """Non-overlapping windows; returns per-window p_fake (the panel aggregates)."""
        import torch
        n = int(window_s * sr)
        chunks = [wave[i:i + n] for i in range(0, max(len(wave) - n // 2, 1), n)][:max_windows]
        chunks = [c for c in chunks if len(c) >= sr]  # ≥1 s
        if not chunks:
            return {"p_fake": []}
        ps = []
        with torch.inference_mode():
            for c in chunks:
                feats = self.proc(c, sampling_rate=sr, return_tensors="pt")
                iv = feats["input_values"].to(self.device, self.dtype)
                logits = self.model(input_values=iv).logits.float()
                ps.append(float(torch.softmax(logits, -1)[0, self.fake_idx]))
        return {"p_fake": ps, "window_s": window_s}


def attention_rollout(attentions, discard_ratio: float = 0.0) -> List[List[float]]:
    """Abnar & Zuidema (2020) attention rollout → CLS-to-patch relevance on the patch grid, normalized 0..1."""
    import torch
    result = None
    for a in attentions:                       # (1, heads, T, T)
        a = a.mean(dim=1)[0]                   # (T, T)
        a = a + torch.eye(a.shape[-1])
        a = a / a.sum(dim=-1, keepdim=True)
        result = a if result is None else a @ result
    cls = result[0, 1:]
    g = int(round(cls.numel() ** 0.5))
    m = cls[: g * g].reshape(g, g)
    m = (m - m.min()) / (m.max() - m.min() + 1e-8)
    return [[round(float(v), 3) for v in row] for row in m]


_cache: Dict[str, _Loaded] = {}
_lock = threading.Lock()
_MAX_LOADED = int(os.getenv("TRUTHLENS_PANEL_MAX_MODELS", "4"))


def get(model_id: str) -> _Loaded:
    with _lock:
        if model_id in _cache:
            m = _cache.pop(model_id)
            _cache[model_id] = m          # LRU order
            return m
        while len(_cache) >= _MAX_LOADED:
            old = next(iter(_cache))
            del _cache[old]
            _free_gpu()
        logger.info(f"panel model load: {model_id}")
        m = _Loaded(model_id)
        _cache[model_id] = m
        return m


def unload_all() -> None:
    with _lock:
        _cache.clear()
        _free_gpu()


def _free_gpu() -> None:
    try:
        import gc
        import torch
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def download_all() -> None:
    """Admin/install step (network). Never called while serving requests."""
    import hashlib
    import urllib.request
    from huggingface_hub import snapshot_download
    for mid, s in SPECS.items():
        p = snapshot_download(s["repo"], revision=s["revision"], allow_patterns=s["files"])
        print("OK", mid, p)
    if not UNIVFD_FC.exists():
        UNIVFD_FC.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(UNIVFD_FC_URL, UNIVFD_FC)
    h = hashlib.sha256(UNIVFD_FC.read_bytes()).hexdigest()
    if h != UNIVFD_FC_SHA256:
        UNIVFD_FC.unlink()
        raise SystemExit(f"UnivFD fc weights checksum mismatch: {h}")
    print("OK univfd fc", UNIVFD_FC)


if __name__ == "__main__":
    import sys
    if "--download" in sys.argv:
        download_all()
    else:
        for k in SPECS:
            print(describe(k))
