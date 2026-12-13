"""
detectors/panels/evaluate.py — 탐지 패널 실측 평가 → 모델 카드 생성 (2026-12-13)

  PYTHONPATH=src python -m detectors.panels.evaluate data/eval/panels [--panels dm,vit-analysis,...]

절차 (패널마다)
  1. 공개 평가 데이터(prepare_eval_data 로 준비)에서 각 구성 모델의 p_fake 를 계산한다 (캐시: <data>/scores/*.json).
  2. 파일 이름 해시로 나눈 tune / heldout 분할 중 **tune** 에서만
       - 앙상블 구성(같은 방향으로 작동하는 모델: tune AUC ≥ 0.6)과
       - 임계값(FAKE: tune 정밀도 ≥ 0.90 인 가장 낮은 값, REAL: tune NPV ≥ 0.90 인 가장 높은 값)을 정한다.
  3. **heldout** 에서 AUC·EER·임계값 적용 결과(판정 비율, 판정한 건의 정확도, 실제→FAKE 오탐률)를 잰다.
  4. 판정 허용 기준 (모두 충족 시 verdict_enabled=true):
       heldout AUC ≥ 0.85, FAKE 판정 정밀도 ≥ 0.85, 실제 영상의 FAKE 오탐률 ≤ 0.10, 판정 비율 ≥ 0.30
     미달이면 점수만 보여주고 판정은 끈다(사유 기록).
  5. 결과를 model_cards/detection/<panel>.json 과 docs/eval/detection_panels_<날짜>.md 에 쓴다.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from detectors.panels import media, models, runner, signals

BAR = {"auc": 0.85, "fake_precision": 0.85, "real_fpr": 0.10, "coverage": 0.30}
TARGET_PREC = 0.90


def split_of(path: str) -> str:
    name = os.path.basename(path)
    return "tune" if int(hashlib.sha1(name.encode()).hexdigest(), 16) % 2 == 0 else "heldout"


# ── datasets per panel: list of (path, label, subset) ─────────────────
def _imgs(root: str, sub: str) -> List[str]:
    return sorted(glob.glob(os.path.join(root, sub, "*.jpg")))


def dataset(panel: str, root: str) -> List[Tuple[str, int, str]]:
    rows: List[Tuple[str, int, str]] = []
    if panel in ("dm", "foundation-models", "frequency-analysis"):
        rows += [(p, 0, "commons_photo") for p in _imgs(root, "commons")]
        rows += [(p, 0, "dff_wiki_real") for p in _imgs(root, "dff/wiki")]
        rows += [(p, 1, "diffusiondb_sd1") for p in _imgs(root, "ddb")]
        rows += [(p, 1, "dff_text2img") for p in _imgs(root, "dff/text2img")]
    elif panel in ("vit-analysis", "blending-analysis"):
        rows += [(p, 0, "dff_wiki_real") for p in _imgs(root, "dff/wiki")]
        rows += [(p, 1, "dff_insight_swap") for p in _imgs(root, "dff/insight")]
        rows += [(p, 1, "dff_inpainting") for p in _imgs(root, "dff/inpainting")]
    elif panel == "three-class":   # label: 0 real, 1 manipulated, 2 synthetic
        rows += [(p, 0, "dff_wiki_real") for p in _imgs(root, "dff/wiki")]
        rows += [(p, 1, "dff_insight_swap") for p in _imgs(root, "dff/insight")]
        rows += [(p, 1, "dff_inpainting") for p in _imgs(root, "dff/inpainting")]
        rows += [(p, 2, "dff_text2img") for p in _imgs(root, "dff/text2img")]
    elif panel in ("audio-ssl", "audio-forensics", "vocoder-id"):
        rows += [(p, 0, "real_speech") for p in sorted(glob.glob(os.path.join(root, "audio/real/*.flac")))]
        rows += [(p, 1, "tts_" + os.path.basename(p).split("_")[0]) for p in sorted(glob.glob(os.path.join(root, "audio/fake/*.flac")))]
    return rows


# ── scoring with cache ────────────────────────────────────────────────
def component_scores(cid: str, paths: List[str], cache_dir: str) -> Dict[str, Optional[float]]:
    os.makedirs(cache_dir, exist_ok=True)
    cp = os.path.join(cache_dir, f"{cid}.json")
    cache: Dict[str, Optional[float]] = json.load(open(cp)) if os.path.exists(cp) else {}
    todo = [p for p in paths if os.path.basename(p) not in cache]
    if todo:
        spec = models.SPECS[cid]
        m = models.get(cid)
        t0 = time.time()
        if spec["kind"] == "audio_cls":
            for p in todo:
                w, sr = media.load_audio(p)
                ps = m.predict_audio(w, sr)["p_fake"] if w is not None else []
                cache[os.path.basename(p)] = float(np.mean(ps)) if ps else None
        else:
            batch: List[Tuple[str, np.ndarray]] = []

            def flush():
                if batch:
                    r = m.predict_images([b[1] for b in batch])
                    for (nm, _), pf in zip(batch, r["p_fake"]):
                        cache[nm] = float(pf)
                    batch.clear()
            for p in todo:
                im = media.load_image_rgb(p)
                if im is not None and spec.get("input") == "face":
                    im = media.face_crop(im)
                if im is None:
                    cache[os.path.basename(p)] = None
                    continue
                batch.append((os.path.basename(p), im))
                if len(batch) == 16:
                    flush()
            flush()
        print(f"  {cid}: {len(todo)} items in {time.time() - t0:.1f}s on {m.device}", flush=True)
        json.dump(cache, open(cp, "w"))
    return {os.path.basename(p): cache.get(os.path.basename(p)) for p in paths}


# ── metrics ──────────────────────────────────────────────────────────
def auc(y: np.ndarray, s: np.ndarray) -> Optional[float]:
    from sklearn.metrics import roc_auc_score
    if len(set(y.tolist())) < 2:
        return None
    return float(roc_auc_score(y, s))


def eer(y: np.ndarray, s: np.ndarray) -> Optional[float]:
    from sklearn.metrics import roc_curve
    if len(set(y.tolist())) < 2:
        return None
    fpr, tpr, _ = roc_curve(y, s)
    i = int(np.argmin(np.abs(fpr - (1 - tpr))))
    return float((fpr[i] + 1 - tpr[i]) / 2)


def pick_thresholds(y: np.ndarray, s: np.ndarray) -> Optional[Dict[str, float]]:
    cand = np.unique(np.round(s, 4))
    fake_at = None
    for t in sorted(cand):
        sel = s >= t
        if sel.sum() >= 5 and y[sel].mean() >= TARGET_PREC:
            fake_at = float(t)
            break
    real_at = None
    for t in sorted(cand, reverse=True):
        sel = s <= t
        if sel.sum() >= 5 and (1 - y[sel]).mean() >= TARGET_PREC:
            real_at = float(t)
            break
    if fake_at is None or real_at is None:
        return None
    if real_at >= fake_at:
        mid = (real_at + fake_at) / 2
        real_at, fake_at = mid - 1e-4, mid + 1e-4
    return {"fake_at": round(fake_at, 4), "real_at": round(real_at, 4)}


def apply_thresholds(y: np.ndarray, s: np.ndarray, t: Dict[str, float]) -> Dict[str, float]:
    fake = s >= t["fake_at"]
    real = s <= t["real_at"]
    decided = fake | real
    correct = (fake & (y == 1)) | (real & (y == 0))
    return {
        "coverage": round(float(decided.mean()), 4),
        "decided_accuracy": round(float(correct[decided].mean()), 4) if decided.any() else None,
        "fake_precision": round(float(y[fake].mean()), 4) if fake.any() else None,
        "real_npv": round(float((1 - y[real]).mean()), 4) if real.any() else None,
        "real_fpr": round(float(fake[y == 0].mean()), 4) if (y == 0).any() else None,
        "fake_detect_rate": round(float(fake[y == 1].mean()), 4) if (y == 1).any() else None,
        "fake_missed_as_real": round(float(real[y == 1].mean()), 4) if (y == 1).any() else None,
    }


def binary_report(rows, scores: Dict[str, Dict[str, Optional[float]]], comps: List[str], exclude: List[str] = ()) -> Dict:
    names = [os.path.basename(p) for p, _, _ in rows]
    y_all = np.array([l for _, l, _ in rows])
    subs = np.array([sub for _, _, sub in rows])
    split = np.array([split_of(p) for p, _, _ in rows])
    per = {}
    for c in comps:
        s = np.array([np.nan if scores[c][n] is None else scores[c][n] for n in names])
        ok = np.isfinite(s)
        r = {}
        for sp in ("tune", "heldout"):
            m = ok & (split == sp)
            r[sp] = {"n": int(m.sum()), "auc": _r(auc(y_all[m], s[m])), "eer": _r(eer(y_all[m], s[m])),
                     "acc_at_0.5": _r(float(((s[m] >= 0.5) == (y_all[m] == 1)).mean()) if m.any() else None)}
        r["coverage_input"] = round(float(ok.mean()), 4)
        per[c] = r
    elig = [c for c in comps if c not in exclude]
    ens = [c for c in elig if (per[c]["tune"]["auc"] or 0) >= 0.6] or elig
    S = np.array([[np.nan if scores[c][n] is None else scores[c][n] for c in ens] for n in names])
    s = np.where(np.isfinite(S).any(1), np.nanmean(np.where(np.isfinite(S), S, np.nan), axis=1), np.nan)
    ok = np.isfinite(s)
    tune, held = ok & (split == "tune"), ok & (split == "heldout")
    th = pick_thresholds(y_all[tune], s[tune])
    heldout = {"n": int(held.sum()), "n_real": int((y_all[held] == 0).sum()), "n_fake": int((y_all[held] == 1).sum()),
               "auc": _r(auc(y_all[held], s[held])), "eer": _r(eer(y_all[held], s[held]))}
    if th:
        heldout.update(apply_thresholds(y_all[held], s[held], th))
    by_subset = {}
    for sub in sorted(set(subs.tolist())):
        m = held & (subs == sub)
        lab = int(y_all[m][0]) if m.any() else None
        d = {"n": int(m.sum()), "label": "fake" if lab == 1 else "real", "mean_score": _r(float(s[m].mean()) if m.any() else None)}
        if th and m.any():
            d["flagged_fake"] = round(float((s[m] >= th["fake_at"]).mean()), 4)
            d["called_real"] = round(float((s[m] <= th["real_at"]).mean()), 4)
        by_subset[sub] = d
    return {"per_component": per, "ensemble": ens, "excluded_from_ensemble": list(exclude), "thresholds": th, "heldout": heldout, "heldout_by_subset": by_subset}


def _r(x, d=4):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), d)


def gate(heldout: Dict, th: Optional[Dict]) -> Tuple[bool, Optional[str]]:
    if not th:
        return False, "tune 분할에서 정밀도 0.90 을 만족하는 임계값을 찾지 못함"
    fails = []
    if (heldout.get("auc") or 0) < BAR["auc"]:
        fails.append(f"AUC {heldout.get('auc')} < {BAR['auc']}")
    if (heldout.get("fake_precision") or 0) < BAR["fake_precision"]:
        fails.append(f"FAKE 정밀도 {heldout.get('fake_precision')} < {BAR['fake_precision']}")
    if heldout.get("real_fpr") is None or heldout["real_fpr"] > BAR["real_fpr"]:
        fails.append(f"실제→FAKE 오탐률 {heldout.get('real_fpr')} > {BAR['real_fpr']}")
    if (heldout.get("coverage") or 0) < BAR["coverage"]:
        fails.append(f"판정 비율 {heldout.get('coverage')} < {BAR['coverage']}")
    return (not fails), ("held-out 실측 기준 미달: " + ", ".join(fails)) if fails else None


def three_class_report(rows, scores, cfg) -> Dict:
    names = [os.path.basename(p) for p, _, _ in rows]
    y = np.array([l for _, l, _ in rows])
    split = np.array([split_of(p) for p, _, _ in rows])

    def grp(ids):
        S = np.array([[np.nan if scores[c][n] is None else scores[c][n] for c in ids] for n in names])
        return np.array([np.nanmean(r) if np.isfinite(r).any() else np.nan for r in S])
    ps, pm = grp(cfg["groups"]["synthetic"]), grp(cfg["groups"]["manipulated"])
    pm_f = np.nan_to_num(pm, nan=0.0)
    probs = np.stack([(1 - ps) * (1 - pm_f), (1 - ps) * pm_f, ps], 1)
    pred = probs.argmax(1)
    out = {}
    for sp in ("tune", "heldout"):
        m = split == sp
        cm = np.zeros((3, 3), int)
        for a, b in zip(y[m], pred[m]):
            cm[a, b] += 1
        out[sp] = {"n": int(m.sum()), "argmax_accuracy": _r(float((pred[m] == y[m]).mean())),
                   "confusion_rows_true_cols_pred[real,manipulated,synthetic]": cm.tolist(),
                   "auc_synthetic_vs_rest": _r(auc((y[m] == 2).astype(int), ps[m])),
                   "auc_manipulated_vs_real": _r(auc((y[m & (y != 2)] == 1).astype(int), pm_f[m & (y != 2)]))}
    return out


def signal_separability(panel: str, rows) -> Dict:
    """측정값 하나하나가 실제/가짜를 얼마나 가르는지 (heldout AUC, 0.5 = 무관). 판정에는 쓰지 않는다."""
    vals: Dict[str, List[float]] = {}
    ys, sp = [], []
    for p, l, _ in rows:
        if panel in ("audio-forensics", "vocoder-id"):
            sr0 = 16000 if panel == "audio-forensics" else 22050
            w, sr = media.load_audio(p, sr=sr0)
            if w is None or len(w) < sr:
                continue
            out = signals.audio_forensics(w, sr) if panel == "audio-forensics" else signals.vocoder_traces(w, sr)
        else:
            im = media.load_image_rgb(p)
            if im is None:
                continue
            out = signals.frequency(im) if panel == "frequency-analysis" else signals.blending(im)
        meas = out.get("measurements") or {}
        if not meas:
            continue
        for k, v in meas.items():
            vals.setdefault(k, []).append(np.nan if v["value"] is None else v["value"])
        ys.append(l)
        sp.append(split_of(p))
    y, sp = np.array(ys), np.array(sp)
    res = {}
    for k, v in vals.items():
        v = np.array(v, dtype=float)
        if len(v) != len(y):
            continue
        m = (sp == "heldout") & np.isfinite(v)
        a = auc(y[m], v[m])
        res[k] = {"heldout_auc": _r(a), "direction": None if a is None else ("높을수록 가짜 쪽" if a >= 0.5 else "낮을수록 가짜 쪽"),
                  "separation": _r(abs(a - 0.5) * 2 if a is not None else None),
                  "real_median": _r(float(np.nanmedian(v[m & (y == 0)]))), "fake_median": _r(float(np.nanmedian(v[m & (y == 1)])))}
    return {"n": int(len(y)), "measurements": res}


VIDEO_SIGNAL = {"temporal-analysis": signals.temporal, "micro-expression": signals.micro_expression,
                "gaze-analysis": signals.gaze, "head-pose": signals.head_pose}


def video_baseline(panel: str, seg_dir: str) -> Dict:
    """공개 실제 인물 영상(Commons) 구간에서 측정값 분포(5/50/95 백분위). 가짜 영상 비교가 아니다 — 참고 범위."""
    vals: Dict[str, List[float]] = {}
    files = sorted(glob.glob(os.path.join(seg_dir, "*.mp4")))
    used = 0
    for f in files:
        vf = media.read_video(f, max_seconds=20, target_fps=10)
        if len(vf.frames) < 5:
            continue
        meas = (VIDEO_SIGNAL[panel](vf).get("measurements") or {})
        if len(meas) <= 1:
            continue
        used += 1
        for k, v in meas.items():
            if v["value"] is not None:
                vals.setdefault(k, []).append(v["value"])
    return {"n_clips": used, "source": "Wikimedia Commons 공개 인물 발화 영상 구간 (realtime_src/segments, 실제 영상만)",
            "measurements": {k: {"p5": _r(float(np.percentile(v, 5))), "p50": _r(float(np.percentile(v, 50))),
                                 "p95": _r(float(np.percentile(v, 95))), "n": len(v)} for k, v in vals.items()}}


def write_card(panel: str, body: Dict) -> Path:
    runner.CARD_DIR.mkdir(parents=True, exist_ok=True)
    p = runner.CARD_DIR / f"{panel}.json"
    p.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--panels", default="dm,foundation-models,vit-analysis,three-class,audio-ssl,frequency-analysis,"
                                        "blending-analysis,audio-forensics,vocoder-id,temporal-analysis,micro-expression,"
                                        "gaze-analysis,head-pose")
    a = ap.parse_args(argv)
    sources = json.load(open(os.path.join(a.root, "SOURCES.json")))
    cache = os.path.join(a.root, "scores")
    today = time.strftime("%Y-%m-%d")
    summary = {}
    for panel in a.panels.split(","):
        cfg = runner.PANELS[panel]
        rows = dataset(panel, a.root)
        print(f"[{panel}] {len(rows)} items", flush=True)
        base = {"panel": panel, "title": cfg["title"], "version": f"{today}.1", "evaluated_at": today,
                "split": "sha1(파일 이름) 짝수 = tune(임계값·앙상블 결정), 홀수 = heldout(보고) — heldout 수치만 인용",
                "preprocess": sources.get("preprocess"),
                "dataset": {k: {kk: vv for kk, vv in v.items() if kk != "files"} for k, v in sources.items()
                            if isinstance(v, dict) and k in _sources_for(panel)},
                "components": [models.describe(c) for c in cfg.get("components", [])]}
        if cfg["kind"] == "model":
            sc = {c: component_scores(c, [p for p, _, _ in rows], cache) for c in cfg["components"]}
            rep = binary_report(rows, sc, cfg["components"], cfg.get("eval_exclude", []))
            ok, why = gate(rep["heldout"], rep["thresholds"])
            body = {**base, **rep, "verdict_enabled": ok, "verdict_disabled_reason": why, "acceptance_bar": BAR,
                    "verdict_rule": "앙상블 점수 ≥ fake_at → FAKE, ≤ real_at → REAL, 사이 → UNCERTAIN"}
        elif cfg["kind"] == "composite":
            sc = {c: component_scores(c, [p for p, _, _ in rows], cache) for c in cfg["components"]}
            rep = three_class_report(rows, sc, cfg)
            ho = rep["heldout"]
            ok = False
            why = (f"3-Class 판정 임계값은 아직 정하지 않음 — heldout argmax 정확도 {ho['argmax_accuracy']}, "
                   f"합성 AUC {ho['auc_synthetic_vs_rest']}, 조작 AUC {ho['auc_manipulated_vs_real']}. 확률만 표시.")
            body = {**base, "three_class": rep, "verdict_enabled": ok, "verdict_disabled_reason": why,
                    "heldout": {"argmax_accuracy": ho["argmax_accuracy"], "auc_synthetic_vs_rest": ho["auc_synthetic_vs_rest"],
                                "auc_manipulated_vs_real": ho["auc_manipulated_vs_real"], "n": ho["n"]}}
        elif panel in VIDEO_SIGNAL:
            seg = os.path.join(os.path.dirname(os.path.abspath(a.root)), "realtime_src", "segments")
            body = {**base, "real_baseline": video_baseline(panel, seg), "verdict_enabled": False,
                    "verdict_disabled_reason": "측정 전용 패널 — 확률·판정을 만들지 않음 (공개 가짜 영상 비교 데이터 없음)"}
        else:
            body = {**base, "separability": signal_separability(panel, rows), "verdict_enabled": False,
                    "verdict_disabled_reason": "측정 전용 패널 — 확률·판정을 만들지 않음"}
        body["limitations"] = LIMITATIONS.get(panel, [])
        print(f"  → {write_card(panel, body)}  verdict_enabled={body['verdict_enabled']}", flush=True)
        summary[panel] = body
        models.unload_all()
    out = Path(a.root) / f"eval_summary_{today}.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("summary:", out)


def _sources_for(panel: str) -> List[str]:
    return {"dm": ["commons", "dff", "ddb"], "foundation-models": ["commons", "dff", "ddb"],
            "frequency-analysis": ["commons", "dff", "ddb"], "vit-analysis": ["dff"], "blending-analysis": ["dff"],
            "three-class": ["dff"], "audio-ssl": ["audio"], "audio-forensics": ["audio"], "vocoder-id": ["audio"]}.get(panel, [])


LIMITATIONS = {
    "dm": ["생성 이미지는 Stable Diffusion 1.x 계열(DiffusionDB, DeepFakeFace text2img)만 평가 — SDXL·Flux·Midjourney·GPT 이미지 등은 미평가",
           "모든 이미지를 512 크롭 + JPEG q90 로 맞춘 조건의 수치 — SNS 재압축·리사이즈 조건은 미평가"],
    "foundation-models": ["UnivFD 선형 헤드는 ProGAN 학습 — 확산모델 일반화는 원 논문에서도 제한적", "평가 조건은 dm 패널과 동일"],
    "vit-analysis": ["DeepFakeFace(얼굴 교체·인페인팅, SD 기반) 한 종류의 조작만 평가 — FaceForensics++/Celeb-DF/DFDC 계열 미평가",
                     "얼굴을 찾지 못한 이미지는 점수 없음(커버리지 참조)", "영상은 프레임 8장 평균이며 영상 단위 실측은 아님"],
    "three-class": ["DeepFakeFace 4개 부분만으로 평가", "확률은 두 탐지기 점수를 곱으로 합친 값이며 보정(calibration)된 확률이 아님"],
    "audio-ssl": ["영어 음성만 평가 — 한국어 음성 미평가", "garystafford 모델은 이 평가 데이터로 학습되어 해당 모델 수치는 in-distribution(과대평가)",
                  "TTS 6종(Polly·ElevenLabs·Kokoro·Hume·Luvvoice·Speechify)만 평가 — 음성 변환(VC)·실시간 클로닝 미평가"],
    "frequency-analysis": ["측정 전용 — 분리도는 참고 정보이며 판정 기준이 아님"],
    "blending-analysis": ["측정 전용 — 분리도는 참고 정보이며 판정 기준이 아님"],
    "audio-forensics": ["측정 전용 — 분리도는 참고 정보이며 판정 기준이 아님", "영어 음성·TTS 6종에서만 측정"],
    "vocoder-id": ["측정 전용 — 보코더 종류 귀속은 하지 않음", "영어 음성·TTS 6종에서만 측정"],
    "temporal-analysis": ["측정 전용 — 실제 영상 기준 범위만 제공(가짜 영상 비교 없음)"],
    "micro-expression": ["측정 전용 — 실제 영상 기준 범위만 제공(가짜 영상 비교 없음)"],
    "gaze-analysis": ["측정 전용 — 실제 영상 기준 범위만 제공(가짜 영상 비교 없음)"],
    "head-pose": ["측정 전용 — 실제 영상 기준 범위만 제공(가짜 영상 비교 없음)"],
    "lip-forensics": ["측정 전용 — 실측 평가 없음(공개 음성 포함 비교 영상 미확보)"],
}


if __name__ == "__main__":
    main()
