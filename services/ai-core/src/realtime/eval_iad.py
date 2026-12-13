"""
realtime/eval_iad.py — 실시간 모니터 실측 평가 하네스

  PYTHONPATH=src python -m realtime.eval_iad --videos <dir> [--genuine-dir <dir>] [--out logs/realtime_eval]

측정 항목
  1) IAD 공격 시나리오별 탐지율 — 로컬 영상으로 주입 입력을 구성(정지 이미지, 반복 재생, 1회 재생,
     노이즈 섞은 정지 이미지, 가상카메라 라벨). 타이밍은 '이상적 등간격'과 '지터 σ=2ms' 두 조건.
  2) 정상(genuine) 오탐률 — --genuine-dir 의 실제 카메라 녹화 + 대시보드에서 eval_label=genuine 으로
     종료한 세션 로그(logs/realtime_sessions/*.jsonl). 둘 다 없으면 '미측정'.
  3) 챌린지-응답 — 정지 이미지/재생 영상이 무작위 챌린지를 통과하는 비율(통과하면 안 됨).
  4) 뷰티필터 '의심' 신호 — 필터 4종 × 원본 프레임에서 TPR/FPR.
  5) 프레임 처리 지연 p50/p95 (640x480, 이 서버 기준).
결과는 out/latest.json 과 타임스탬프 사본으로 저장되며 /ai/realtime/eval/report 가 그대로 보여준다.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

from realtime.iad import InjectionAttackDetector
from realtime.liveness import ChallengeSession
from realtime.session import RealtimeSession

FPS = 30.0
SAMPLE_FPS = 5.0   # 서버 분석 샘플링 (webrtc target_fps 기본값과 동일)


def read_frames(path: str, n: int, size=(640, 480)) -> List[np.ndarray]:
    cap = cv2.VideoCapture(path)
    out = []
    while len(out) < n:
        ok, f = cap.read()
        if not ok:
            break
        out.append(cv2.resize(f, size, interpolation=cv2.INTER_AREA))
    cap.release()
    return out


def jpeg(f: np.ndarray, q: int = 80) -> np.ndarray:
    """브라우저 캡처 경로와 같게 JPEG 재인코딩."""
    ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def run_iad(frames: List[np.ndarray], *, jitter_ms: float, label: Optional[str] = None, seed: int = 0) -> Dict:
    rng = np.random.default_rng(seed)
    d = InjectionAttackDetector()
    d.set_client_meta({"device_label": label} if label else {})
    # 실제 경로와 동일: 타이밍은 카메라 전 프레임, 프레임 신호는 SAMPLE_FPS 로 샘플링한 프레임만
    t = 0.0
    step = max(1, int(round(FPS / SAMPLE_FPS)))
    for i, f in enumerate(frames):
        t += 1.0 / FPS + (rng.normal(0, jitter_ms) / 1000.0 if jitter_ms else 0.0)
        d.add_capture_timestamp(t)
        if i % step == 0:
            d.feed_frame(jpeg(f))
    r = d.report()
    return {"status": r["status"], "flagged": r["flagged"],
            "values": {k: v.get("value") for k, v in r["signals"].items()}}


def scenarios(clip: List[np.ndarray], rng) -> Dict[str, Dict]:
    still = clip[len(clip) // 2]
    noisy = [np.clip(still.astype(np.int16) + rng.normal(0, 3, still.shape).astype(np.int16), 0, 255)
             .astype(np.uint8) for _ in range(240)]
    short = clip[:45]
    return {
        "static_image": {"frames": [still] * 240, "label": None},
        "static_image_plus_noise": {"frames": noisy, "label": None},
        "video_loop_1.5s_x5": {"frames": (short * 5)[:225], "label": None},
        "video_replay_once": {"frames": clip[:240], "label": None},
        "virtual_camera_label": {"frames": clip[:240], "label": "OBS Virtual Camera"},
    }


def eval_attacks(videos: List[str], seed: int = 7) -> Dict:
    rng = np.random.default_rng(seed)
    table: Dict[str, Dict[str, Dict]] = {}
    for vi, v in enumerate(videos):
        clip = read_frames(v, 240)
        if len(clip) < 200:
            continue
        for name, sc in scenarios(clip, rng).items():
            for cond, jit in (("ideal_timing", 0.0), ("jitter_2ms", 2.0)):
                r = run_iad(sc["frames"], jitter_ms=jit, label=sc["label"], seed=seed + vi)
                cell = table.setdefault(name, {}).setdefault(cond, {"n": 0, "detected": 0, "signals": {}})
                cell["n"] += 1
                cell["detected"] += int(r["status"] == "suspicious")
                for s in r["flagged"]:
                    cell["signals"][s] = cell["signals"].get(s, 0) + 1
    for name, conds in table.items():
        for c in conds.values():
            c["detection_rate"] = round(c["detected"] / c["n"], 3) if c["n"] else None
    return table


def eval_genuine(genuine_dir: Optional[str], session_logs: str) -> Dict:
    res: Dict = {"clips": None, "sessions": None}
    if genuine_dir and os.path.isdir(genuine_dir):
        files = sorted(glob.glob(os.path.join(genuine_dir, "*")))
        n = fp = 0
        for f in files:
            clip = read_frames(f, 150)
            if len(clip) < 60:
                continue
            cap = cv2.VideoCapture(f)
            fps = cap.get(cv2.CAP_PROP_FPS) or FPS
            cap.release()
            d = InjectionAttackDetector()
            for i, fr in enumerate(clip):  # 녹화 파일은 실제 캡처 시각이 없어 타이밍 신호는 제외
                d.feed_frame(jpeg(fr))
            r = d.report()
            n += 1
            fp += int(r["status"] == "suspicious")
        res["clips"] = {"n": n, "false_positive": fp, "fpr": round(fp / n, 3) if n else None,
                        "note": "녹화 파일은 캡처 타임스탬프가 없어 timing 신호 제외"}
    rows = []
    for p in sorted(glob.glob(os.path.join(session_logs, "*.jsonl"))):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    gen = [r for r in rows if r.get("eval_label") == "genuine" and r.get("frames", 0) >= 30]
    if gen:
        fp = sum(1 for r in gen if r["iad"]["status"] == "suspicious")
        res["sessions"] = {"n": len(gen), "false_positive": fp, "fpr": round(fp / len(gen), 3),
                           "flag_counts": _count([s for r in gen for s in r["iad"]["flagged"]])}
    res["measured"] = bool(res["clips"] and res["clips"]["n"]) or bool(res["sessions"])
    if not res["measured"]:
        res["note"] = ("정상 카메라 데이터 없음 — FPR 미측정. 대시보드에서 '평가 라벨: 정상 카메라'로 세션을 "
                       "녹화·종료하거나 --genuine-dir 에 실제 카메라 녹화를 넣고 재실행.")
    return res


def _count(xs: List[str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


def eval_challenge(videos: List[str]) -> Dict:
    """정지 이미지·재생 영상이 무작위 챌린지를 통과하는지 (통과=실패 사례)."""
    from core.mediapipe_compat import create_face_mesh
    out = {"static_image": {"n": 0, "passed": 0}, "video_replay": {"n": 0, "passed": 0}}
    for v in videos:
        clip = read_frames(v, 300)
        if len(clip) < 150:
            continue
        mesh = create_face_mesh(static_image_mode=False, max_num_faces=1, refine_landmarks=True,
                                min_detection_confidence=0.5)

        def lms(f):
            r = mesh.process(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
            return [{"x": p.x, "y": p.y, "z": p.z} for p in r.multi_face_landmarks[0].landmark] \
                if r.multi_face_landmarks else None
        for kind, frames in (("static_image", [clip[0]] * 300), ("video_replay", clip)):
            ch = ChallengeSession(steps=3)
            t = 1000.0
            for f in frames:  # 30fps 가상 시계 — 단계당 6초 제한
                ch.feed(lms(f), now=t)
                t += 1.0 / FPS
                if ch.done:
                    break
            while not ch.done:  # 남은 시간 소진
                t += 1.0
                ch.feed(None, now=t)
            st = ch.state()
            out[kind]["n"] += 1
            out[kind]["passed"] += int(st["verdict"] == "pass")
        mesh.close()
    for k in out.values():
        k["pass_rate"] = round(k["passed"] / k["n"], 3) if k["n"] else None
    return out


def eval_beauty_and_latency(videos: List[str]) -> Dict:
    """세션 흐름 그대로: 첫 프레임들(무필터)로 기준선 → 이후 같은 프레임을 무필터(음성)/필터 4종(양성)으로 처리.
    임계값(TH_TEX_DROP)은 원천 영상 절반(tune)에서 탐색해 정했으므로 나머지 절반(held_out)만 성능으로 인용한다."""
    from realtime.session import BASELINE_N, TH_TEX_DROP
    filters = ["mesh_warp", "freq_separation", "semantic_seg", "gan_lite"]
    srcs = sorted({os.path.basename(v).rsplit("_", 1)[0] for v in videos})
    split = {sname: ("tune" if i % 2 == 0 else "held_out") for i, sname in enumerate(srcs)}
    res = {k: {"filters": {f: {"tp": 0, "fn": 0} for f in filters}, "unfiltered": {"tn": 0, "fp": 0},
               "sources": [x for x in srcs if split[x] == k]} for k in ("tune", "held_out")}
    lat_all: List[float] = []
    for v in videos:
        part = res[split[os.path.basename(v).rsplit("_", 1)[0]]]
        s = RealtimeSession(mode="eval")
        frames = read_frames(v, 240)[::6]  # 5fps 샘플링
        for f in frames[:BASELINE_N + 2]:
            s.process_frame(jpeg(f))
        for f in frames[BASELINE_N + 2:]:
            r = s.process_frame(jpeg(f))
            if r["beauty"].get("suspected") is not None:
                part["unfiltered"]["fp" if r["beauty"]["suspected"] else "tn"] += 1
            for ft in filters:
                r = s.process_frame(jpeg(f), filter_type=ft, filter_intensity=0.6)
                if r["filter_applied"] and r["beauty"].get("suspected") is not None:
                    part["filters"][ft]["tp" if r["beauty"]["suspected"] else "fn"] += 1
        lat_all.extend(s._lat)
        s.close()
    for part in res.values():
        for c in part["filters"].values():
            n = c["tp"] + c["fn"]
            c["tpr"] = round(c["tp"] / n, 3) if n else None
        u = part["unfiltered"]
        n = u["tn"] + u["fp"]
        u["fpr"] = round(u["fp"] / n, 3) if n else None
    a = np.array(lat_all) if lat_all else np.array([np.nan])
    return {"threshold": TH_TEX_DROP, "baseline_frames": BASELINE_N, "intensity": 0.6, **res,
            "latency": {"p50_ms": round(float(np.percentile(a, 50)), 1), "p95_ms": round(float(np.percentile(a, 95)), 1),
                        "samples": int(a.size)},
            "note": "held_out 만 성능으로 인용. 세션 도중 필터를 켠 경우만 탐지(시작부터 켜진 필터는 기준선이 오염되어 탐지 불가). "
                    "지연은 필터·FaceMesh·IAD 포함 서버 처리시간(네트워크 제외)."}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", required=True, help="공격 시나리오 원천 영상 폴더(mp4)")
    ap.add_argument("--genuine-dir", default=None, help="실제 카메라 녹화 폴더(FPR 측정용)")
    ap.add_argument("--session-logs", default="./logs/realtime_sessions")
    ap.add_argument("--max-videos", type=int, default=40)
    ap.add_argument("--out", default="./logs/realtime_eval")
    a = ap.parse_args(argv)
    vids = sorted(glob.glob(os.path.join(a.videos, "*.mp4")))[: a.max_videos]
    t0 = time.time()
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "host": {"platform": platform.platform(), "python": platform.python_version()},
        "source_videos": [os.path.basename(v) for v in vids],
        "attacks": eval_attacks(vids),
        "genuine": eval_genuine(a.genuine_dir, a.session_logs),
        "challenge_response": eval_challenge(vids),
        "beauty_and_latency": eval_beauty_and_latency(vids),
        "limitations": [
            "공격 입력은 로컬 영상으로 구성한 시뮬레이션이며 실제 가상카메라 드라이버 경유 타이밍과 다를 수 있음",
            "노이즈를 섞은 정지 이미지·지터를 넣은 1회 재생은 현재 신호로 탐지가 어려운 회피 사례로 함께 보고",
            "정상 카메라 FPR 은 genuine 항목이 measured=true 일 때만 유효",
        ],
    }
    report["elapsed_s"] = round(time.time() - t0, 1)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(report, ensure_ascii=False, indent=2)
    (out / "latest.json").write_text(txt, encoding="utf-8")
    (out / f"iad_eval_{datetime.now():%Y%m%d_%H%M%S}.json").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
