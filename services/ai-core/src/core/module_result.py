"""
core/module_result.py — Phase 1-1 ModuleResult 표준 스키마, 1-2 동적 재정규화, 1-6 판정 의미 재정의

ModuleResult:
  {module, version, status: OK|INSUFFICIENT|FAILED|SKIPPED|NOT_IMPLEMENTED,
   p_fake, uncertainty, evidence[], latency_ms, input_hash, reason}

규칙:
  * status != OK 인 모듈은 융합·근거 생성에서 제외된다 (센티넬 값이 증거로 둔갑하는 것을 차단, H-04).
  * p_fake 는 항상 [0.01, 0.99] 로 클리핑된다 (1.0 금지, H-03).
  * 가용 가중치 합이 min_coverage(0.40) 미만이면 INSUFFICIENT_EVIDENCE → INCONCLUSIVE.

VerdictV2 (docs/VERDICT_SEMANTICS.md):
  AUTHENTIC(p<=0.15) · LIKELY_AUTHENTIC(p<=0.38) · INCONCLUSIVE · LIKELY_MANIPULATED(p>=0.62) · MANIPULATED(p>=0.85)
  legacy: AUTHENTIC/LIKELY_AUTHENTIC→REAL, LIKELY_MANIPULATED/MANIPULATED→FAKE, INCONCLUSIVE→UNCERTAIN
  confidence = 1 − uncertainty  (uncertainty = 0.6·(1−coverage) + 0.4·min(1, 2·std(p_i)))
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

from core.versioning import FUSION_BASE_WEIGHTS, VERDICT_THRESHOLDS, PROB_CLIP, PIPELINE_VERSION

STATUS_OK = "OK"
STATUS_INSUFFICIENT = "INSUFFICIENT"
STATUS_FAILED = "FAILED"
STATUS_SKIPPED = "SKIPPED"
STATUS_NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
ALL_STATUSES = (STATUS_OK, STATUS_INSUFFICIENT, STATUS_FAILED, STATUS_SKIPPED, STATUS_NOT_IMPLEMENTED)

VERDICTS_V2 = ("AUTHENTIC", "LIKELY_AUTHENTIC", "INCONCLUSIVE", "LIKELY_MANIPULATED", "MANIPULATED")
V2_TO_LEGACY = {
    "AUTHENTIC": "REAL", "LIKELY_AUTHENTIC": "REAL",
    "INCONCLUSIVE": "UNCERTAIN",
    "LIKELY_MANIPULATED": "FAKE", "MANIPULATED": "FAKE",
}


def clip_prob(p: Any, lo: float = PROB_CLIP[0], hi: float = PROB_CLIP[1]) -> float:
    try:
        v = float(p)
    except Exception:
        return 0.5
    if math.isnan(v) or math.isinf(v):
        return 0.5
    return max(lo, min(hi, v))


@dataclass
class ModuleResult:
    module: str
    status: str = STATUS_SKIPPED
    p_fake: Optional[float] = None
    uncertainty: Optional[float] = None
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    latency_ms: Optional[float] = None
    input_hash: str = ""
    version: str = PIPELINE_VERSION
    reason: str = ""

    @property
    def is_ok(self) -> bool:
        return self.status == STATUS_OK and self.p_fake is not None

    def as_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d


# ─────────────────────────────────────────────────────────────────────
# Normalization of legacy raw node outputs → ModuleResult
# ─────────────────────────────────────────────────────────────────────
_SENTINEL_SNR = -50.0


def normalize_module_result(module: str, raw: Any, input_hash: str = "",
                            latency_ms: Optional[float] = None) -> ModuleResult:
    """Map a legacy node result dict onto the ModuleResult schema.

    Legacy conventions handled:
      * {} / None                       → SKIPPED
      * {"skipped": True, "reason": r}  → SKIPPED  (reason "No frames"/"Audio-only" etc.)
      * {"_unanalyzed": True}           → FAILED
      * {"error": ...}                  → FAILED
      * {"status": "INSUFFICIENT"}      → INSUFFICIENT  (new nodes set this explicitly)
      * biological rPPG SNR <= -50 dB   → INSUFFICIENT (sentinel, H-04)
      * {"fake_probability": p}         → OK with p clipped
    """
    mr = ModuleResult(module=module, input_hash=input_hash, latency_ms=latency_ms)
    if not raw or not isinstance(raw, dict):
        mr.status, mr.reason = STATUS_SKIPPED, "missing"
        return mr

    explicit = str(raw.get("status", "")).upper()
    if explicit in ALL_STATUSES and explicit != STATUS_OK:
        mr.status = explicit
        mr.reason = str(raw.get("reason", explicit.lower()))
        return mr

    if raw.get("skipped"):
        mr.status, mr.reason = STATUS_SKIPPED, str(raw.get("reason", "skipped"))
        return mr
    if raw.get("_unanalyzed"):
        mr.status, mr.reason = STATUS_FAILED, "all frames failed/timed out"
        return mr
    if raw.get("error") and raw.get("fake_probability") is None:
        mr.status, mr.reason = STATUS_FAILED, str(raw.get("error"))
        return mr

    p = raw.get("fake_probability", raw.get("p_fake"))
    if p is None:
        mr.status, mr.reason = STATUS_FAILED, "no probability produced"
        return mr

    # Sentinel guard: biological module with unusable rPPG + insufficient blink sample
    if module == "biological":
        rppg = raw.get("rppg") or {}
        try:
            snr = float(rppg.get("snr", 0.0))
        except Exception:
            snr = 0.0
        blink = raw.get("eye_blink") or {}
        blink_insufficient = bool(blink.get("insufficient", False))
        if snr <= _SENTINEL_SNR and (blink_insufficient or not blink):
            mr.status = STATUS_INSUFFICIENT
            mr.reason = f"rPPG sentinel SNR={snr:.0f}dB and blink sample insufficient"
            return mr

    mr.status = STATUS_OK
    mr.p_fake = clip_prob(p)
    u = raw.get("uncertainty")
    if u is None and raw.get("confidence") is not None:
        try:
            u = 1.0 - float(raw["confidence"])
        except Exception:
            u = None
    mr.uncertainty = clip_prob(u, 0.0, 1.0) if u is not None else None
    ev = raw.get("evidence") or raw.get("findings") or []
    if isinstance(ev, list):
        mr.evidence = [e for e in ev if isinstance(e, dict)][:20]
    return mr


# ─────────────────────────────────────────────────────────────────────
# Dynamic weight renormalization (Phase 1-2)
# ─────────────────────────────────────────────────────────────────────
def renormalize_weights(results: Dict[str, ModuleResult],
                        base: Optional[Dict[str, float]] = None) -> Tuple[Dict[str, float], float]:
    """Return (weights over OK modules summing to 1, coverage).

    coverage = sum(base weights of OK modules) / sum(all base weights)
    """
    base = base or FUSION_BASE_WEIGHTS
    total_base = sum(base.values()) or 1.0
    ok = {k: base[k] for k, r in results.items() if k in base and r.is_ok}
    avail = sum(ok.values())
    coverage = avail / total_base
    if avail <= 0:
        return {}, 0.0
    return {k: v / avail for k, v in ok.items()}, coverage


def fuse(results: Dict[str, ModuleResult], base: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """Deterministic weighted fusion over OK modules only."""
    weights, coverage = renormalize_weights(results, base)
    if not weights:
        return {"p_fake": 0.5, "coverage": 0.0, "weights": {}, "dispersion": 0.0,
                "insufficient_evidence": True, "n_ok": 0}
    p = sum(results[k].p_fake * w for k, w in weights.items())
    ps = [results[k].p_fake for k in weights]
    mean = sum(ps) / len(ps)
    std = math.sqrt(sum((x - mean) ** 2 for x in ps) / len(ps)) if len(ps) > 1 else 0.0
    return {
        "p_fake": clip_prob(p),
        "coverage": round(coverage, 4),
        "weights": {k: round(w, 4) for k, w in weights.items()},
        "dispersion": round(std, 4),
        "insufficient_evidence": coverage < VERDICT_THRESHOLDS["min_coverage"],
        "n_ok": len(ps),
    }


# ─────────────────────────────────────────────────────────────────────
# Verdict semantics (Phase 1-6)
# ─────────────────────────────────────────────────────────────────────
def compute_uncertainty(coverage: float, dispersion: float) -> float:
    u = 0.6 * (1.0 - max(0.0, min(1.0, coverage))) + 0.4 * min(1.0, 2.0 * max(0.0, dispersion))
    return clip_prob(u, 0.01, 0.99)


def verdict_v2_from_p(p_fake: float, insufficient: bool = False) -> str:
    t = VERDICT_THRESHOLDS
    if insufficient:
        return "INCONCLUSIVE"
    if p_fake >= t["manipulated"]:
        return "MANIPULATED"
    if p_fake >= t["likely_manipulated"]:
        return "LIKELY_MANIPULATED"
    if p_fake <= t["authentic"]:
        return "AUTHENTIC"
    if p_fake <= t["likely_authentic"]:
        return "LIKELY_AUTHENTIC"
    return "INCONCLUSIVE"


def decide(p_fake: float, coverage: float, dispersion: float,
           insufficient: bool = False) -> Dict[str, Any]:
    p = clip_prob(p_fake)
    u = compute_uncertainty(coverage, dispersion)
    v2 = verdict_v2_from_p(p, insufficient)
    return {
        "p_fake": p,
        "uncertainty": u,
        "confidence": clip_prob(1.0 - u),
        "verdict_v2": v2,
        "verdict": V2_TO_LEGACY[v2],
        "insufficient_evidence": bool(insufficient),
        "thresholds": dict(VERDICT_THRESHOLDS),
    }


def evidence_from_ok_modules(results: Dict[str, ModuleResult]) -> List[Dict[str, Any]]:
    """Evidence items may only originate from status=OK modules (Exit Gate 1)."""
    out: List[Dict[str, Any]] = []
    for name, r in results.items():
        if not r.is_ok:
            continue
        for i, e in enumerate(r.evidence):
            item = dict(e)
            item.setdefault("type", name)
            item["evidence_id"] = f"{name}:{i}"
            item["module_status"] = r.status
            out.append(item)
    return out
