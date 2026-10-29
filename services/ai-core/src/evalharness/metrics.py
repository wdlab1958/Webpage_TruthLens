"""
eval/metrics.py — Phase 2-3 지표

AUC, EER, TPR@FPR=1%/0.1%, ECE(보정 오차), 커버리지, p95 지연. numpy 만 사용 (sklearn 선택).
labels: 1 = fake/manipulated, 0 = real/authentic. scores: p_fake.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np


def _roc(labels: np.ndarray, scores: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (fpr, tpr, thresholds) sorted by decreasing threshold."""
    order = np.argsort(-scores, kind="mergesort")
    s, y = scores[order], labels[order]
    P = max(int(y.sum()), 0)
    N = max(int(len(y) - P), 0)
    tps = np.cumsum(y)
    fps = np.cumsum(1 - y)
    # keep last index of each distinct score
    distinct = np.where(np.diff(s))[0]
    idx = np.r_[distinct, len(s) - 1]
    tpr = tps[idx] / P if P else np.zeros(len(idx))
    fpr = fps[idx] / N if N else np.zeros(len(idx))
    tpr = np.r_[0.0, tpr]
    fpr = np.r_[0.0, fpr]
    thr = np.r_[np.inf, s[idx]]
    return fpr, tpr, thr


def auc(labels: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    y = np.asarray(labels, dtype=int)
    s = np.asarray(scores, dtype=float)
    if len(y) == 0 or y.min() == y.max():
        return None
    fpr, tpr, _ = _roc(y, s)
    return float((np.trapezoid if hasattr(np, "trapezoid") else np.trapz)(tpr, fpr))


def eer(labels: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    y = np.asarray(labels, dtype=int)
    s = np.asarray(scores, dtype=float)
    if len(y) == 0 or y.min() == y.max():
        return None
    fpr, tpr, _ = _roc(y, s)
    fnr = 1 - tpr
    i = int(np.argmin(np.abs(fnr - fpr)))
    return float((fpr[i] + fnr[i]) / 2)


def tpr_at_fpr(labels: Sequence[int], scores: Sequence[float], target_fpr: float) -> Optional[float]:
    y = np.asarray(labels, dtype=int)
    s = np.asarray(scores, dtype=float)
    if len(y) == 0 or y.min() == y.max():
        return None
    fpr, tpr, _ = _roc(y, s)
    ok = np.where(fpr <= target_fpr)[0]
    if len(ok) == 0:
        return 0.0
    return float(tpr[ok].max())


def ece(labels: Sequence[int], scores: Sequence[float], n_bins: int = 10) -> Optional[float]:
    """Expected Calibration Error for p_fake vs. observed fake rate."""
    y = np.asarray(labels, dtype=float)
    s = np.asarray(scores, dtype=float)
    if len(y) == 0:
        return None
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    total = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (s > lo) & (s <= hi) if lo > 0 else (s >= lo) & (s <= hi)
        if not m.any():
            continue
        total += (m.sum() / len(s)) * abs(y[m].mean() - s[m].mean())
    return float(total)


def accuracy_at(labels: Sequence[int], scores: Sequence[float], thr: float = 0.5) -> Optional[float]:
    y = np.asarray(labels, dtype=int)
    s = np.asarray(scores, dtype=float)
    if len(y) == 0:
        return None
    return float(((s >= thr).astype(int) == y).mean())


def p95(values: Sequence[float]) -> Optional[float]:
    v = [float(x) for x in values if x is not None and not math.isnan(float(x))]
    if not v:
        return None
    return float(np.percentile(v, 95))


def summarize(labels: Sequence[int], scores: Sequence[float], latencies_ms: Sequence[float] = (),
              inconclusive: Sequence[bool] = (), coverage: Sequence[float] = ()) -> Dict[str, Optional[float]]:
    out = {
        "n": int(len(labels)),
        "n_fake": int(sum(1 for l in labels if int(l) == 1)),
        "n_real": int(sum(1 for l in labels if int(l) == 0)),
        "auc": auc(labels, scores),
        "eer": eer(labels, scores),
        "tpr_at_fpr_1pct": tpr_at_fpr(labels, scores, 0.01),
        "tpr_at_fpr_0_1pct": tpr_at_fpr(labels, scores, 0.001),
        "ece": ece(labels, scores),
        "accuracy_at_0_5": accuracy_at(labels, scores, 0.5),
        "p95_latency_ms": p95(latencies_ms),
        "inconclusive_rate": (float(np.mean([bool(x) for x in inconclusive])) if len(inconclusive) else None),
        "mean_coverage": (float(np.mean([float(x) for x in coverage])) if len(coverage) else None),
    }
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out.items()}
