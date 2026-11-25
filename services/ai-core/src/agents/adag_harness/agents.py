"""
ADAG Agent Harness — 4 Module Agent Wrappers

보고서 §3.2–3.5: 기존 ADAG 모듈을 BaseADAGAgent 인터페이스로 래핑하여
Harness Runner가 동일한 프로토콜로 제어할 수 있도록 한다.

FIX-02 (2026-10-29, ADR-006/032):
  * 래퍼가 하위 모듈의 실제 반환 타입을 그대로 사용한다.
      TextHumanizer.humanize(text) -> str
      TemporalConsistencyManipulator.manipulate(frames) -> List[np.ndarray]
      GANFingerprintDisruptor.disrupt(image) -> np.ndarray
      BiologicalSignalInjector.inject_all_signals(frames: np.ndarray) -> np.ndarray
    (이전 코드는 모두 dict 를 가정하고 .get 을 호출해 AttributeError 가 났다.)
  * 프레임은 호출 전에 np.asarray 로 변환하고 dtype/shape 을 검증한다.
  * 품질 지표(SSIM/PSNR)는 하드코딩 상수 대신 실제 산출값을 쓴다 (ADR-021).
  * 예외는 클래스명 + 메시지를 결과에 남기고 traceback 은 Loguru 로그에만 남긴다.
"""

import os
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from loguru import logger

from .base_agent import AttackPayload, AgentResult, BaseADAGAgent, detect_media_type_from_path

# 공격 산출물 저장 디렉토리
_OUTPUT_DIR = (Path(os.environ["TRUTHLENS_ADAG_DATA_DIR"]) / "adag_output" if os.environ.get("TRUTHLENS_ADAG_DATA_DIR")
               else Path(__file__).resolve().parents[4] / "uploads" / "adag_output")
_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _detect_media_type(path: str) -> str:  # 하위 호환 별칭
    return detect_media_type_from_path(path)


def _error_text(e: BaseException) -> str:
    """API 응답용: 예외 클래스명 + 메시지 (traceback 은 로그에만)."""
    return f"{type(e).__name__}: {e}"


def _log_agent_failure(agent_name: str, e: BaseException) -> None:
    tb = "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=6))
    logger.error(f"ADAG {agent_name} attack failed — {_error_text(e)}\n{tb}")


# ── Frame helpers ───────────────────────────────────────────

def _read_video_frames(path: str, max_frames: int) -> Tuple[List[np.ndarray], float]:
    cap = cv2.VideoCapture(path)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    frames: List[np.ndarray] = []
    while len(frames) < max_frames:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
    cap.release()
    return frames, fps


def _frames_to_array(frames: List[np.ndarray]) -> np.ndarray:
    """List[HxWx3] → (N,H,W,3) uint8. 프레임 크기가 다르면 첫 프레임 크기로 리사이즈."""
    if not frames:
        raise ValueError("No frames loaded")
    h, w = frames[0].shape[:2]
    norm = []
    for f in frames:
        if f.ndim == 2:
            f = cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)
        if f.shape[:2] != (h, w):
            f = cv2.resize(f, (w, h))
        norm.append(f)
    arr = np.asarray(norm)
    if arr.ndim != 4 or arr.shape[-1] != 3:
        raise ValueError(f"frames must be (N,H,W,3), got {arr.shape}")
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    return arr


def _save_frames_as_video(frames, output_path: str, fps: float = 30.0) -> None:
    frames = list(frames)
    if not frames:
        raise ValueError("no frames to write")
    h, w = frames[0].shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(output_path, fourcc, fps, (w, h))
    for frame in frames:
        f = np.clip(np.asarray(frame), 0, 255).astype(np.uint8)
        if f.shape[:2] != (h, w):
            f = cv2.resize(f, (w, h))
        writer.write(f)
    writer.release()


def _ssim_gray(a: np.ndarray, b: np.ndarray) -> float:
    """단일 프레임 SSIM (gaussian window 11, σ=1.5)."""
    g1 = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(np.float64) if a.ndim == 3 else a.astype(np.float64)
    g2 = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float64) if b.ndim == 3 else b.astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu1 = cv2.GaussianBlur(g1, (11, 11), 1.5)
    mu2 = cv2.GaussianBlur(g2, (11, 11), 1.5)
    s1 = cv2.GaussianBlur(g1 * g1, (11, 11), 1.5) - mu1 ** 2
    s2 = cv2.GaussianBlur(g2 * g2, (11, 11), 1.5) - mu2 ** 2
    s12 = cv2.GaussianBlur(g1 * g2, (11, 11), 1.5) - mu1 * mu2
    ssim_map = ((2 * mu1 * mu2 + c1) * (2 * s12 + c2)) / ((mu1 ** 2 + mu2 ** 2 + c1) * (s1 + s2 + c2))
    return float(np.clip(ssim_map.mean(), -1.0, 1.0))


def _psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    if mse <= 1e-12:
        return 99.0
    return float(10 * np.log10(255.0 ** 2 / mse))


def frame_quality(orig, adv, sample: int = 10) -> Dict[str, float]:
    """원본/공격 프레임(또는 단일 이미지) 쌍의 SSIM·PSNR 평균. 실측값만 반환한다 (ADR-021)."""
    o = np.asarray(orig)
    a = np.asarray(adv)
    if o.ndim == 3:
        o, a = o[None], a[None]
    n = min(len(o), len(a))
    if n == 0:
        return {}
    idx = np.linspace(0, n - 1, num=min(sample, n), dtype=int)
    ssim_vals = [_ssim_gray(o[i], a[i]) for i in idx]
    psnr_vals = [_psnr(o[i], a[i]) for i in idx]
    ssim_m = float(np.mean(ssim_vals))
    psnr_m = float(np.mean(psnr_vals))
    return {"ssim": round(ssim_m, 4) if np.isfinite(ssim_m) else None,
            "psnr": round(min(psnr_m, 99.0), 2) if np.isfinite(psnr_m) else None,
            "frames_compared": int(len(idx))}


# ═══════════════════════════════════════════════════════════
# BSI Agent — BiologicalSignalInjector (보고서 §3.2)
# ═══════════════════════════════════════════════════════════

class BSIAgent(BaseADAGAgent):
    """rPPG 스푸핑 + 안구 깜빡임 주입 에이전트."""

    name = "BiologicalSignalInjector"
    module_id = "BSI"
    media_types = ["video"]
    target_agent = "rPPG Agent"

    def __init__(self):
        self._injector = None

    def _get_injector(self):
        if self._injector is None:
            from agents.adag_biological_signal_injector import BiologicalSignalInjector
            self._injector = BiologicalSignalInjector()
        return self._injector

    def attack(self, payload: AttackPayload) -> AgentResult:
        t0 = time.time()
        try:
            injector = self._get_injector()
            frames, fps = _read_video_frames(payload.media_path, payload.max_frames)
            if not frames:
                return AgentResult(agent_name=self.name, run_id=payload.run_id,
                                   success=False, original_path=payload.media_path,
                                   attack_duration_sec=time.time() - t0,
                                   error="ValueError: No frames loaded")
            frames_arr = _frames_to_array(frames)            # (N,H,W,3) uint8 — 모듈이 ndarray 를 요구

            params = payload.params or {}
            if "heart_rate_bpm" in params:
                injector.config.heart_rate_bpm = int(params["heart_rate_bpm"])
            elif "target_heart_rate_min" in params or "target_heart_rate_max" in params:
                lo = float(params.get("target_heart_rate_min", 60))
                hi = float(params.get("target_heart_rate_max", 80))
                injector.config.heart_rate_bpm = int((lo + hi) / 2)
            if "blink_frequency" in params:
                injector.config.blink_frequency = float(params["blink_frequency"])
            if "rppg_noise_sigma" in params or "blend_alpha" in params:
                injector.config.skin_tone_amplitude = float(
                    params.get("blend_alpha", params.get("rppg_noise_sigma", 0.3)))

            attacked = np.asarray(injector.inject_all_signals(frames_arr))

            output_path = str(_OUTPUT_DIR / f"{payload.run_id}_bsi.mp4")
            _save_frames_as_video(attacked, output_path, fps=fps)

            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=True,
                original_path=payload.media_path, adversarial_path=output_path,
                attack_duration_sec=time.time() - t0,
                quality_metrics=frame_quality(frames_arr, attacked),
                metadata={"frames": int(len(frames_arr)), "fps": round(fps, 2),
                          "face_mesh": injector.face_mesh is not None},
            )
        except Exception as e:
            _log_agent_failure(self.name, e)
            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=False,
                original_path=payload.media_path,
                attack_duration_sec=time.time() - t0, error=_error_text(e),
            )

    def get_config(self) -> Dict[str, Any]:
        inj = self._get_injector()
        return {"heart_rate_bpm": inj.config.heart_rate_bpm,
                "blink_frequency": inj.config.blink_frequency,
                "skin_tone_amplitude": inj.config.skin_tone_amplitude}


# ═══════════════════════════════════════════════════════════
# GFD Agent — GANFingerprintDisruptor (보고서 §3.3)
# ═══════════════════════════════════════════════════════════

class GFDAgent(BaseADAGAgent):
    """FFT 주파수 교란 기반 GAN 핑거프린트 은폐 에이전트."""

    name = "GANFingerprintDisruptor"
    module_id = "GFD"
    media_types = ["image", "video"]
    target_agent = "Visual Forensics Agent"

    def __init__(self):
        self._disruptor = None

    def _get_disruptor(self):
        if self._disruptor is None:
            from agents.adag_gan_fingerprint_disruptor import GANFingerprintDisruptor
            self._disruptor = GANFingerprintDisruptor()
        return self._disruptor

    def attack(self, payload: AttackPayload) -> AgentResult:
        t0 = time.time()
        try:
            disruptor = self._get_disruptor()
            media_type = payload.media_type if payload.media_type != "auto" else _detect_media_type(payload.media_path)
            params = payload.params or {}
            eps = params.get("perturbation_epsilon", params.get("disruption_strength"))
            if eps is not None:
                disruptor.config.perturbation_epsilon = float(eps)

            if media_type == "image":
                image = cv2.imread(payload.media_path)
                if image is None:
                    raise ValueError(f"cv2.imread returned None for {payload.media_path}")
                result = np.asarray(disruptor.disrupt(image))          # ndarray, dict 아님
                output_path = str(_OUTPUT_DIR / f"{payload.run_id}_gfd.png")
                if not cv2.imwrite(output_path, result):
                    raise IOError(f"failed to write {output_path}")
                quality = frame_quality(image, result)
                meta = {"media_type": "image"}
            else:
                frames, fps = _read_video_frames(payload.media_path, payload.max_frames)
                if not frames:
                    raise ValueError("No frames loaded")
                attacked = [np.asarray(disruptor.disrupt(f)) for f in frames]
                output_path = str(_OUTPUT_DIR / f"{payload.run_id}_gfd.mp4")
                _save_frames_as_video(attacked, output_path, fps=fps)
                quality = frame_quality(_frames_to_array(frames), _frames_to_array(attacked))
                meta = {"media_type": "video", "frames": len(frames), "fps": round(fps, 2)}

            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=True,
                original_path=payload.media_path, adversarial_path=output_path,
                attack_duration_sec=time.time() - t0,
                quality_metrics=quality, metadata=meta,
            )
        except Exception as e:
            _log_agent_failure(self.name, e)
            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=False,
                original_path=payload.media_path,
                attack_duration_sec=time.time() - t0, error=_error_text(e),
            )

    def get_config(self) -> Dict[str, Any]:
        d = self._get_disruptor()
        return {"method": str(d.config.method), "epsilon": d.config.perturbation_epsilon}


# ═══════════════════════════════════════════════════════════
# TM Agent — TemporalManipulator (보고서 §3.4)
# ═══════════════════════════════════════════════════════════

class TMAgent(BaseADAGAgent):
    """시간축 프레임 조작 에이전트."""

    name = "TemporalManipulator"
    module_id = "TM"
    media_types = ["video"]
    target_agent = "Temporal Agent"

    def __init__(self):
        self._manipulator = None

    def _get_manipulator(self):
        if self._manipulator is None:
            from agents.adag_temporal_manipulator import TemporalConsistencyManipulator
            self._manipulator = TemporalConsistencyManipulator()
        return self._manipulator

    def attack(self, payload: AttackPayload) -> AgentResult:
        t0 = time.time()
        try:
            manipulator = self._get_manipulator()
            frames, fps = _read_video_frames(payload.media_path, payload.max_frames)
            if not frames:
                return AgentResult(agent_name=self.name, run_id=payload.run_id,
                                   success=False, original_path=payload.media_path,
                                   attack_duration_sec=time.time() - t0,
                                   error="ValueError: No frames loaded")

            attacked = manipulator.manipulate(frames)                # List[np.ndarray], dict 아님
            attacked = [np.asarray(f) for f in attacked]
            if not attacked:
                raise ValueError("manipulator returned no frames")

            output_path = str(_OUTPUT_DIR / f"{payload.run_id}_tm.mp4")
            _save_frames_as_video(attacked, output_path, fps=fps)

            n = min(len(frames), len(attacked))
            quality = frame_quality(_frames_to_array(frames[:n]), _frames_to_array(attacked[:n]))
            quality["frame_count_delta"] = int(len(attacked) - len(frames))
            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=True,
                original_path=payload.media_path, adversarial_path=output_path,
                attack_duration_sec=time.time() - t0,
                quality_metrics=quality,
                metadata={"frames_in": len(frames), "frames_out": len(attacked), "fps": round(fps, 2)},
            )
        except Exception as e:
            _log_agent_failure(self.name, e)
            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=False,
                original_path=payload.media_path,
                attack_duration_sec=time.time() - t0, error=_error_text(e),
            )

    def get_config(self) -> Dict[str, Any]:
        m = self._get_manipulator()
        return {"strategy": str(m.config.strategy)}


# ═══════════════════════════════════════════════════════════
# TH Agent — TextHumanizer (보고서 §3.5)
# ═══════════════════════════════════════════════════════════

class THAgent(BaseADAGAgent):
    """AI 텍스트 자연어 변환 에이전트 (후처리 레이어)."""

    name = "TextHumanizer"
    module_id = "TH"
    media_types = ["text"]
    target_agent = "Document Agent"

    def __init__(self):
        self._humanizer = None

    def _get_humanizer(self):
        if self._humanizer is None:
            from agents.adag_text_humanizer import TextHumanizer
            self._humanizer = TextHumanizer()
        return self._humanizer

    def attack(self, payload: AttackPayload) -> AgentResult:
        t0 = time.time()
        try:
            humanizer = self._get_humanizer()

            text = payload.text_content
            if not text and payload.media_path:
                text = Path(payload.media_path).read_text(encoding="utf-8", errors="replace")
            if not text or not text.strip():
                return AgentResult(agent_name=self.name, run_id=payload.run_id,
                                   success=False, original_path=payload.media_path or "",
                                   attack_duration_sec=time.time() - t0,
                                   error="ValueError: No text content provided")

            humanized_text = humanizer.humanize(text)                 # str, dict 아님
            if not isinstance(humanized_text, str):
                raise TypeError(f"humanize() returned {type(humanized_text).__name__}, expected str")

            output_path = str(_OUTPUT_DIR / f"{payload.run_id}_th.txt")
            Path(output_path).write_text(humanized_text, encoding="utf-8")

            quality: Dict[str, float] = {}
            try:
                from agents.adag_text_humanizer import TextHumanizerEvaluator
                metrics = TextHumanizerEvaluator.evaluate(text, humanized_text)
                quality = {k: round(float(v), 4) for k, v in metrics.items()
                           if isinstance(v, (int, float))}
            except Exception as me:  # 품질 평가 실패는 공격 실패가 아님
                logger.warning(f"TextHumanizer metrics unavailable: {_error_text(me)}")

            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=True,
                original_path=payload.media_path or "",
                adversarial_path=output_path,
                attack_duration_sec=time.time() - t0,
                quality_metrics=quality,
                metadata={"original_length": len(text),
                          "humanized_length": len(humanized_text)},
            )
        except Exception as e:
            _log_agent_failure(self.name, e)
            return AgentResult(
                agent_name=self.name, run_id=payload.run_id, success=False,
                original_path=payload.media_path or "",
                attack_duration_sec=time.time() - t0, error=_error_text(e),
            )

    def get_config(self) -> Dict[str, Any]:
        h = self._get_humanizer()
        return {"strategy": str(h.config.strategy)}
