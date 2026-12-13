"""
realtime/prepare_eval_sources.py — 평가 원천 영상에서 '얼굴이 연속으로 보이는' 구간을 잘라 segments/ 에 저장

  PYTHONPATH=src python -m realtime.prepare_eval_sources data/eval/realtime_src [--min-run 8] [--per-video 4]

원천 영상과 라이선스는 data/eval/realtime_src/SOURCES.json 에 기록(저장소 미포함, .gitignore).
"""
from __future__ import annotations

import argparse
import glob
import os

import cv2


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--min-run", type=int, default=8, help="얼굴 연속 구간 최소 길이(초) = 세그먼트 길이")
    ap.add_argument("--per-video", type=int, default=4)
    a = ap.parse_args(argv)
    from core.mediapipe_compat import create_face_mesh
    mesh = create_face_mesh(static_image_mode=True, max_num_faces=1)
    out = os.path.join(a.src, "segments")
    os.makedirs(out, exist_ok=True)
    for v in sorted(glob.glob(os.path.join(a.src, "*.mp4"))):
        cap = cv2.VideoCapture(v)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        dur = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps)
        has = []
        for t in range(dur):
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, f = cap.read()
            if not ok:
                break
            has.append(bool(mesh.process(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)).multi_face_landmarks))
        starts, s = [], None
        for i, h in enumerate(has + [False]):
            if h and s is None:
                s = i
            if not h and s is not None:
                # 긴 구간은 여러 세그먼트로 분할
                for k in range(s, i - a.min_run + 1, a.min_run + 1):
                    starts.append(k)
                s = None
        base = os.path.splitext(os.path.basename(v))[0][:32]
        n = 0
        for k, st in enumerate(starts[: a.per_video]):
            cap.set(cv2.CAP_PROP_POS_MSEC, (st + 0.3) * 1000)
            ok, f = cap.read()
            if not ok:
                continue
            h, w = f.shape[:2]
            wr = cv2.VideoWriter(os.path.join(out, f"{base}_{k}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
            wr.write(f)
            for _ in range(int(fps * a.min_run) - 1):
                ok, f = cap.read()
                if not ok:
                    break
                wr.write(f)
            wr.release()
            n += 1
        cap.release()
        print(f"{base}: fps={fps:.2f} dur={dur}s face_sec={sum(has)} segments={n}")


if __name__ == "__main__":
    main()
