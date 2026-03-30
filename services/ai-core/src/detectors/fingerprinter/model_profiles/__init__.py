"""
Module #39 — 생성 모델 서명 프로파일 DB (§5)

각 생성 모델의 통계적 특성을 프로파일로 사전 수집하여
귀속 분류기의 레퍼런스로 사용한다.
"""

import numpy as np
from typing import Dict


def _make_profile(model_name: str, mu: float, sigma: float,
                  cross_pattern: float, drift_range: tuple) -> Dict:
    return {
        "model_name": model_name,
        "mu": mu,
        "sigma": sigma,
        "cross_pattern_baseline": cross_pattern,
        "drift_range": drift_range,
    }


# 5개 모델 서명 프로파일 (§5 Table 18)
PROFILES = {
    "sora": _make_profile("sora", mu=0.42, sigma=0.18,
                          cross_pattern=0.72, drift_range=(0.15, 0.45)),
    "kling": _make_profile("kling", mu=0.38, sigma=0.22,
                           cross_pattern=0.68, drift_range=(0.10, 0.40)),
    "runway_gen4": _make_profile("runway_gen4", mu=0.35, sigma=0.20,
                                 cross_pattern=0.75, drift_range=(0.10, 0.35)),
    "stable_diffusion_xl": _make_profile("stable_diffusion_xl", mu=0.45, sigma=0.25,
                                         cross_pattern=0.65, drift_range=(0.05, 0.30)),
    "pika": _make_profile("pika", mu=0.40, sigma=0.19,
                          cross_pattern=0.60, drift_range=(0.10, 0.40)),
}


def get_all_profiles() -> Dict[str, Dict]:
    return PROFILES.copy()


def get_profile(model_name: str) -> Dict:
    return PROFILES.get(model_name, {})
