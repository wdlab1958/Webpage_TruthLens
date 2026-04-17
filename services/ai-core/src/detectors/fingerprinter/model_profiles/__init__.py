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


# 5개 기본 모델 서명 프로파일 (§5 Table 18)
_BUILTIN_PROFILES = {
    "sora": _make_profile("sora", mu=0.42, sigma=0.18,
                          cross_pattern=0.72, drift_range=(0.15, 0.45), source="builtin"),
    "kling": _make_profile("kling", mu=0.38, sigma=0.22,
                           cross_pattern=0.68, drift_range=(0.10, 0.40), source="builtin"),
    "runway_gen4": _make_profile("runway_gen4", mu=0.35, sigma=0.20,
                                 cross_pattern=0.75, drift_range=(0.10, 0.35), source="builtin"),
    "stable_diffusion_xl": _make_profile("stable_diffusion_xl", mu=0.45, sigma=0.25,
                                         cross_pattern=0.65, drift_range=(0.05, 0.30), source="builtin"),
    "pika": _make_profile("pika", mu=0.40, sigma=0.19,
                          cross_pattern=0.60, drift_range=(0.10, 0.40), source="builtin"),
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
