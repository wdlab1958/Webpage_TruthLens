"""
Module #39 — 생성 모델 서명 프로파일 DB (§5)

각 생성 모델의 통계적 특성을 프로파일로 사전 수집하여
귀속 분류기의 레퍼런스로 사용한다.

v4.4: 프로파일 자동 확장 — 분석된 딥페이크의 노이즈 잔차 통계를
      프로파일 DB에 자동 누적하여, 분석할수록 귀속 정확도가 향상됨.
"""

import json
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, Tuple
from loguru import logger


def _make_profile(model_name: str, mu: float, sigma: float,
                  cross_pattern: float, drift_range: tuple,
                  sample_count: int = 0, source: str = "builtin") -> Dict:
    return {
        "model_name": model_name,
        "mu": mu,
        "sigma": sigma,
        "cross_pattern_baseline": cross_pattern,
        "drift_range": drift_range,
        "sample_count": sample_count,
        "source": source,
        "updated_at": datetime.now().isoformat(),
    }


# 55종 딥페이크 생성 도구 서명 프로파일 (위협 인텔리전스 커버리지 맵 연동)
# v4.4.2: 실제 viddo.ai(Kling) 생성 영상 4건의 노이즈 잔차 통계를 기준으로 교정
# Ground truth: Kling mu≈0.0157, sigma≈0.00068 (causal fingerprint space)
# 각 도구의 생성 아키텍처에 따른 상대적 오프셋을 적용
_BUILTIN_PROFILES = {
    # === Video Deepfake (18종) ===
    # Face-swap 계열: 낮은 mu (원본 프레임에 얼굴만 교체), 낮은 sigma (일관된 잔차)
    "deepfacelab": _make_profile("deepfacelab", mu=0.008, sigma=0.00035,
                                  cross_pattern=0.82, drift_range=(0.05, 0.25), source="builtin"),
    "faceswap": _make_profile("faceswap", mu=0.007, sigma=0.00030,
                               cross_pattern=0.80, drift_range=(0.05, 0.28), source="builtin"),
    "roop": _make_profile("roop", mu=0.009, sigma=0.00038,
                           cross_pattern=0.84, drift_range=(0.04, 0.22), source="builtin"),
    "facefusion": _make_profile("facefusion", mu=0.008, sigma=0.00033,
                                 cross_pattern=0.83, drift_range=(0.05, 0.25), source="builtin"),
    "simswap": _make_profile("simswap", mu=0.009, sigma=0.00032,
                              cross_pattern=0.82, drift_range=(0.04, 0.24), source="builtin"),
    "inswapper": _make_profile("inswapper", mu=0.007, sigma=0.00028,
                                cross_pattern=0.86, drift_range=(0.03, 0.20), source="builtin"),
    "ghost": _make_profile("ghost", mu=0.010, sigma=0.00040,
                            cross_pattern=0.77, drift_range=(0.08, 0.32), source="builtin"),
    "face2face": _make_profile("face2face", mu=0.008, sigma=0.00036,
                                cross_pattern=0.81, drift_range=(0.06, 0.30), source="builtin"),
    "neuraltextures": _make_profile("neuraltextures", mu=0.007, sigma=0.00034,
                                     cross_pattern=0.79, drift_range=(0.05, 0.28), source="builtin"),
    "deep_live_cam": _make_profile("deep_live_cam", mu=0.011, sigma=0.00042,
                                    cross_pattern=0.78, drift_range=(0.08, 0.35), source="builtin"),
    # Lip-sync 계열: 중간 mu (입 영역만 변형), 매우 낮은 sigma
    "wav2lip": _make_profile("wav2lip", mu=0.005, sigma=0.00020,
                              cross_pattern=0.85, drift_range=(0.03, 0.20), source="builtin"),
    "videoretalking": _make_profile("videoretalking", mu=0.006, sigma=0.00024,
                                     cross_pattern=0.83, drift_range=(0.04, 0.22), source="builtin"),
    "sadtalker": _make_profile("sadtalker", mu=0.013, sigma=0.00055,
                                cross_pattern=0.76, drift_range=(0.10, 0.40), source="builtin"),
    "liveportrait": _make_profile("liveportrait", mu=0.012, sigma=0.00050,
                                   cross_pattern=0.74, drift_range=(0.08, 0.38), source="builtin"),
    "hellomeme": _make_profile("hellomeme", mu=0.014, sigma=0.00060,
                                cross_pattern=0.71, drift_range=(0.12, 0.42), source="builtin"),
    # Full-generation 계열 (DiT): 높은 mu, 높은 sigma (전체 프레임 생성)
    # Kling: calibrated from 4 viddo.ai samples with 3-stream ensemble (DnCNN+SRM+Edge)
    # 3-stream mu=0.025~0.027, sigma=0.00025~0.00036, spread=0.00078
    "kling": _make_profile("kling", mu=0.0261, sigma=0.00035,
                           cross_pattern=0.68, drift_range=(0.10, 0.40), source="builtin"),
    "sora": _make_profile("sora", mu=0.020, sigma=0.00085,
                          cross_pattern=0.72, drift_range=(0.15, 0.45), source="builtin"),
    "cogvideo": _make_profile("cogvideo", mu=0.022, sigma=0.00095,
                               cross_pattern=0.66, drift_range=(0.18, 0.50), source="builtin"),
    "hunyuan_video": _make_profile("hunyuan_video", mu=0.024, sigma=0.00100,
                                    cross_pattern=0.64, drift_range=(0.20, 0.52), source="builtin"),
    "pika": _make_profile("pika", mu=0.018, sigma=0.00075,
                          cross_pattern=0.60, drift_range=(0.10, 0.40), source="builtin"),
    "runway_gen4": _make_profile("runway_gen4", mu=0.019, sigma=0.00080,
                                 cross_pattern=0.75, drift_range=(0.10, 0.35), source="builtin"),
    # === Image Generation (17종) ===
    # Diffusion 계열: mu 범위 0.015~0.030
    "stable_diffusion": _make_profile("stable_diffusion", mu=0.025, sigma=0.0012,
                                       cross_pattern=0.65, drift_range=(0.05, 0.30), source="builtin"),
    "stable_diffusion_xl": _make_profile("stable_diffusion_xl", mu=0.027, sigma=0.0014,
                                          cross_pattern=0.64, drift_range=(0.05, 0.28), source="builtin"),
    "flux": _make_profile("flux", mu=0.030, sigma=0.0016,
                           cross_pattern=0.58, drift_range=(0.04, 0.25), source="builtin"),
    "dalle3": _make_profile("dalle3", mu=0.028, sigma=0.0013,
                             cross_pattern=0.62, drift_range=(0.06, 0.32), source="builtin"),
    "midjourney": _make_profile("midjourney", mu=0.032, sigma=0.0015,
                                 cross_pattern=0.56, drift_range=(0.05, 0.28), source="builtin"),
    "kandinsky": _make_profile("kandinsky", mu=0.029, sigma=0.0014,
                                cross_pattern=0.60, drift_range=(0.05, 0.28), source="builtin"),
    "pixart": _make_profile("pixart", mu=0.031, sigma=0.0015,
                             cross_pattern=0.57, drift_range=(0.04, 0.26), source="builtin"),
    "playground": _make_profile("playground", mu=0.026, sigma=0.0013,
                                 cross_pattern=0.63, drift_range=(0.05, 0.30), source="builtin"),
    "lcm": _make_profile("lcm", mu=0.024, sigma=0.0011,
                          cross_pattern=0.66, drift_range=(0.04, 0.25), source="builtin"),
    "animatediff": _make_profile("animatediff", mu=0.016, sigma=0.00072,
                                  cross_pattern=0.73, drift_range=(0.10, 0.38), source="builtin"),
    # GAN 계열: 매우 낮은 mu, 매우 낮은 sigma (GAN은 규칙적 패턴)
    "stylegan2": _make_profile("stylegan2", mu=0.003, sigma=0.00012,
                                cross_pattern=0.92, drift_range=(0.02, 0.12), source="builtin"),
    "stylegan3": _make_profile("stylegan3", mu=0.004, sigma=0.00014,
                                cross_pattern=0.90, drift_range=(0.02, 0.14), source="builtin"),
    "progan": _make_profile("progan", mu=0.002, sigma=0.00010,
                              cross_pattern=0.94, drift_range=(0.01, 0.10), source="builtin"),
    # Face ID 계열: 중간 범위
    "ip_adapter": _make_profile("ip_adapter", mu=0.018, sigma=0.00080,
                                 cross_pattern=0.70, drift_range=(0.08, 0.35), source="builtin"),
    "photomaker": _make_profile("photomaker", mu=0.021, sigma=0.00090,
                                 cross_pattern=0.67, drift_range=(0.07, 0.33), source="builtin"),
    "instantid": _make_profile("instantid", mu=0.019, sigma=0.00085,
                                cross_pattern=0.69, drift_range=(0.06, 0.30), source="builtin"),
    "pulid": _make_profile("pulid", mu=0.017, sigma=0.00075,
                            cross_pattern=0.71, drift_range=(0.07, 0.32), source="builtin"),
    # === Audio Deepfake (17종) ===
    # 음성 합성: 매우 낮은 mu/sigma (오디오 특성)
    "xtts": _make_profile("xtts", mu=0.002, sigma=0.00008,
                           cross_pattern=0.88, drift_range=(0.02, 0.15), source="builtin"),
    "openvoice": _make_profile("openvoice", mu=0.003, sigma=0.00010,
                                cross_pattern=0.86, drift_range=(0.03, 0.18), source="builtin"),
    "elevenlabs": _make_profile("elevenlabs", mu=0.001, sigma=0.00006,
                                 cross_pattern=0.91, drift_range=(0.01, 0.12), source="builtin"),
    "tortoise_tts": _make_profile("tortoise_tts", mu=0.004, sigma=0.00012,
                                   cross_pattern=0.84, drift_range=(0.04, 0.20), source="builtin"),
    "bark": _make_profile("bark", mu=0.005, sigma=0.00015,
                           cross_pattern=0.80, drift_range=(0.05, 0.25), source="builtin"),
    "valle": _make_profile("valle", mu=0.002, sigma=0.00009,
                            cross_pattern=0.87, drift_range=(0.02, 0.16), source="builtin"),
    "rvc": _make_profile("rvc", mu=0.001, sigma=0.00005,
                          cross_pattern=0.90, drift_range=(0.02, 0.14), source="builtin"),
    "so_vits_svc": _make_profile("so_vits_svc", mu=0.002, sigma=0.00007,
                                  cross_pattern=0.89, drift_range=(0.02, 0.15), source="builtin"),
    "gpt_sovits": _make_profile("gpt_sovits", mu=0.003, sigma=0.00011,
                                 cross_pattern=0.85, drift_range=(0.03, 0.18), source="builtin"),
    "fish_speech": _make_profile("fish_speech", mu=0.004, sigma=0.00013,
                                  cross_pattern=0.82, drift_range=(0.04, 0.20), source="builtin"),
    "cosyvoice": _make_profile("cosyvoice", mu=0.003, sigma=0.00010,
                                cross_pattern=0.86, drift_range=(0.03, 0.17), source="builtin"),
    "f5_tts": _make_profile("f5_tts", mu=0.005, sigma=0.00016,
                             cross_pattern=0.79, drift_range=(0.05, 0.22), source="builtin"),
    "maskgct": _make_profile("maskgct", mu=0.003, sigma=0.00011,
                              cross_pattern=0.83, drift_range=(0.03, 0.19), source="builtin"),
    "styletts2": _make_profile("styletts2", mu=0.002, sigma=0.00008,
                                cross_pattern=0.88, drift_range=(0.02, 0.14), source="builtin"),
    "vits": _make_profile("vits", mu=0.001, sigma=0.00004,
                           cross_pattern=0.93, drift_range=(0.01, 0.10), source="builtin"),
    "voicecraft": _make_profile("voicecraft", mu=0.006, sigma=0.00018,
                                 cross_pattern=0.78, drift_range=(0.05, 0.24), source="builtin"),
    "parler_tts": _make_profile("parler_tts", mu=0.007, sigma=0.00020,
                                 cross_pattern=0.75, drift_range=(0.06, 0.28), source="builtin"),
}

# Disk-persisted profiles (builtin + learned)
_PROFILE_DB_PATH = Path(__file__).resolve().parents[3] / "data" / "fingerprinter_profiles.json"
_PROFILES: Dict[str, Dict] = {}


def _load_profiles():
    """Load profiles from disk, merging with built-in defaults."""
    global _PROFILES
    _PROFILES = {k: dict(v) for k, v in _BUILTIN_PROFILES.items()}

    if _PROFILE_DB_PATH.exists():
        try:
            with open(_PROFILE_DB_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            for name, profile in saved.get("profiles", {}).items():
                if name in _PROFILES:
                    # Learned data overrides builtin if sample_count > 0
                    if profile.get("sample_count", 0) > 0:
                        _PROFILES[name] = profile
                else:
                    _PROFILES[name] = profile
            logger.info(f"Loaded {len(_PROFILES)} fingerprinter profiles "
                       f"({len(saved.get('profiles', {}))} from disk)")
        except Exception as e:
            logger.warning(f"Failed to load profile DB: {e}")
    else:
        logger.info(f"Profile DB not found, using {len(_PROFILES)} builtin profiles")


def _save_profiles():
    """Persist all profiles (builtin + learned) to disk."""
    try:
        _PROFILE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": "1.0",
            "updated_at": datetime.now().isoformat(),
            "total_profiles": len(_PROFILES),
            "builtin_count": len(_BUILTIN_PROFILES),
            "learned_count": sum(1 for p in _PROFILES.values()
                                if p.get("source") == "auto_learned"),
            "profiles": _PROFILES,
        }
        with open(_PROFILE_DB_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"Failed to save profile DB: {e}")


# Initialize on import
_load_profiles()


def get_all_profiles() -> Dict[str, Dict]:
    """Get all profiles (builtin + learned)."""
    return {k: dict(v) for k, v in _PROFILES.items()}


def get_profile(model_name: str) -> Dict:
    """Get a single profile by model name."""
    return dict(_PROFILES.get(model_name, {}))


def register_profile(model_name: str, mu: float, sigma: float,
                     cross_pattern: float = 0.5,
                     drift_range: Tuple[float, float] = (0.1, 0.4),
                     source: str = "auto_learned") -> Dict:
    """
    Register a new model profile or update an existing one.

    For auto-learned profiles, uses exponential moving average (EMA)
    to gradually refine the statistics with each new sample.

    Args:
        model_name: Identifier for the generative model
        mu: Mean of noise residual
        sigma: Variance of noise residual
        cross_pattern: Cross-pattern baseline score
        drift_range: Temporal drift range tuple
        source: "auto_learned", "manual", or "builtin"

    Returns:
        Updated profile dict
    """
    existing = _PROFILES.get(model_name)

    if existing and existing.get("sample_count", 0) > 0:
        # EMA update: blend new observation with existing statistics
        n = existing["sample_count"]
        alpha = 1.0 / (n + 1)  # Decreasing learning rate

        new_mu = existing["mu"] * (1 - alpha) + mu * alpha
        new_sigma = existing["sigma"] * (1 - alpha) + sigma * alpha
        new_cp = existing["cross_pattern_baseline"] * (1 - alpha) + cross_pattern * alpha

        _PROFILES[model_name] = {
            "model_name": model_name,
            "mu": round(new_mu, 6),
            "sigma": round(new_sigma, 6),
            "cross_pattern_baseline": round(new_cp, 4),
            "drift_range": drift_range,
            "sample_count": n + 1,
            "source": source,
            "updated_at": datetime.now().isoformat(),
        }
        logger.info(f"Profile updated (EMA): {model_name} mu={new_mu:.4f}, "
                   f"sigma={new_sigma:.4f}, samples={n + 1}")
    else:
        # New profile
        _PROFILES[model_name] = _make_profile(
            model_name, mu, sigma, cross_pattern, drift_range,
            sample_count=1, source=source,
        )
        logger.info(f"New profile registered: {model_name} mu={mu:.4f}, sigma={sigma:.4f}")

    _save_profiles()
    return dict(_PROFILES[model_name])


def learn_from_analysis(noise_residual: np.ndarray,
                        attributed_model: str,
                        confidence: float,
                        min_confidence: float = 0.5) -> Optional[Dict]:
    """
    Auto-learn from a completed fingerprint analysis.

    Called after Module #39 pipeline produces a result with sufficient
    confidence. Extracts statistics from the noise residual and updates
    the profile for the attributed model.

    Args:
        noise_residual: Noise residual array from NoisePrintExtractor
        attributed_model: Model name from attribution classifier
        confidence: Attribution confidence (0-1)
        min_confidence: Minimum confidence to accept for learning

    Returns:
        Updated profile dict, or None if skipped
    """
    if not attributed_model or attributed_model == "unknown":
        return None

    if confidence < min_confidence:
        logger.debug(f"Profile learning skipped: {attributed_model} "
                    f"confidence={confidence:.3f} < {min_confidence}")
        return None

    # Extract statistics from noise residual
    mu = float(np.mean(noise_residual))
    sigma = float(np.var(noise_residual)) + 1e-8

    # Cross-pattern: ratio of high-frequency energy
    if noise_residual.ndim >= 2:
        h, w = noise_residual.shape[:2]
        freq = np.fft.fft2(noise_residual[:, :, 0] if noise_residual.ndim == 3 else noise_residual)
        mag = np.abs(freq)
        total_energy = np.sum(mag) + 1e-10
        # High-frequency = outer 75% of spectrum
        ch, cw = h // 4, w // 4
        low_energy = np.sum(mag[ch:3*ch, cw:3*cw])
        cross_pattern = 1.0 - (low_energy / total_energy)
    else:
        cross_pattern = 0.5

    return register_profile(
        model_name=attributed_model,
        mu=mu,
        sigma=sigma,
        cross_pattern=round(float(cross_pattern), 4),
        source="auto_learned",
    )


def get_stats() -> Dict:
    """Get profile DB statistics."""
    builtin = sum(1 for p in _PROFILES.values() if p.get("source") == "builtin")
    learned = sum(1 for p in _PROFILES.values() if p.get("source") == "auto_learned")
    total_samples = sum(p.get("sample_count", 0) for p in _PROFILES.values())

    return {
        "total_profiles": len(_PROFILES),
        "builtin": builtin,
        "auto_learned": learned,
        "total_samples": total_samples,
        "profiles": {
            name: {
                "mu": round(p.get("mu", 0), 4),
                "sigma": round(p.get("sigma", 0), 4),
                "sample_count": p.get("sample_count", 0),
                "source": p.get("source", "unknown"),
            }
            for name, p in _PROFILES.items()
        },
        "db_path": str(_PROFILE_DB_PATH),
    }
