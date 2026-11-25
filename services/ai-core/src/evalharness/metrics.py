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


# ──────────────────────────────────────────────────────────────────────
# Verdict-level metrics with abstention (2026-11-26)
# ──────────────────────────────────────────────────────────────────────
FAKE, REAL, ABSTAIN, ERROR = "FAKE", "REAL", "ABSTAIN", "ERROR"


def normalize_verdict(verdict: str, abstained: bool = False, error: bool = False) -> str:
    """Map a pipeline verdict onto FAKE / REAL / ABSTAIN / ERROR.

    ABSTAIN ("판정 보류") = UNCERTAIN / INCONCLUSIVE / insufficient evidence / explicit abstention /
    anything that is not a clear FAKE or REAL."""
    if error:
        return ERROR
    v = str(verdict or "").strip().upper()
    if abstained:
        return ABSTAIN
    if v in ("FAKE", "MANIPULATED", "LIKELY_MANIPULATED"):
        return FAKE
    if v in ("REAL", "AUTHENTIC", "LIKELY_AUTHENTIC"):
        return REAL
    return ABSTAIN


def _div(a: float, b: float) -> Optional[float]:
    return round(a / b, 4) if b else None


def confusion(labels: Sequence[int], predictions: Sequence[str]) -> Dict[str, object]:
    """Confusion matrix + accuracy / precision / recall / F1 (positive class = FAKE).

    Two accuracies are reported on purpose:
      * accuracy_overall  = correct / all samples   (abstentions and errors count as NOT correct)
      * accuracy_decided  = correct / decided       (only samples with a FAKE/REAL verdict)
    recall uses ALL fake samples in the denominator (an abstained fake is a miss);
    recall_decided uses only decided fakes."""
    m = {"fake": {FAKE: 0, REAL: 0, ABSTAIN: 0, ERROR: 0}, "real": {FAKE: 0, REAL: 0, ABSTAIN: 0, ERROR: 0}}
    for y, p in zip(labels, predictions):
        m["fake" if int(y) == 1 else "real"][p if p in (FAKE, REAL, ABSTAIN, ERROR) else ABSTAIN] += 1
    tp, fn = m["fake"][FAKE], m["fake"][REAL]
    fp, tn = m["real"][FAKE], m["real"][REAL]
    n = sum(sum(r.values()) for r in m.values())
    n_fake, n_real = sum(m["fake"].values()), sum(m["real"].values())
    abstain = m["fake"][ABSTAIN] + m["real"][ABSTAIN]
    errors = m["fake"][ERROR] + m["real"][ERROR]
    decided = tp + fn + fp + tn
    precision = _div(tp, tp + fp)
    recall = _div(tp, n_fake)
    recall_decided = _div(tp, tp + fn)
    f1 = (round(2 * precision * recall / (precision + recall), 4)
          if precision is not None and recall is not None and (precision + recall) > 0 else
          (0.0 if precision is not None and recall is not None else None))
    return {
        "matrix": m,   # rows = true label, columns = predicted
        "n": n, "n_fake": n_fake, "n_real": n_real,
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "n_decided": decided, "n_abstained": abstain, "n_errors": errors,
        "accuracy_overall": _div(tp + tn, n),
        "accuracy_decided": _div(tp + tn, decided),
        "precision": precision,
        "recall": recall,
        "recall_decided": recall_decided,
        "specificity": _div(tn, n_real),
        "f1": f1,
        "abstention_rate": _div(abstain, n),
        "error_rate": _div(errors, n),
    }
