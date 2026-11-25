#!/usr/bin/env python3
"""
scripts/run_eval.py — 재현 가능한 정확도 평가 (TruthLens 평가 하네스 래퍼)

라벨이 있는 매니페스트(path,label,modality)를 받아 **실제 파이프라인**을 실행하고
JSON + Markdown 리포트(혼동행렬, 정확도, precision/recall/F1, AUROC, 판정 보류율, 모달리티별 분해,
모델 버전, 데이터셋 해시)를 쓴다. 수치를 만들어 내지 않는다 — 계산할 수 없는 지표는 null 이다.

  venv/bin/python scripts/run_eval.py --manifest eval/my_set.csv --out eval/results/my_set.json
  venv/bin/python scripts/run_eval.py --manifest eval/my_set.csv --out r.json --api http://127.0.0.1:8002 --token <JWT>

매니페스트 (CSV, 헤더 필수 — JSONL 도 가능):
  path,label,modality
  media/clip001.mp4,fake,video
  media/photo17.jpg,real,image
  media/voice03.wav,1,audio          # label: 1/fake/manipulated 또는 0/real/authentic

벤치마크 데이터셋(FF++, Celeb-DF, ASVspoof 등)은 라이선스상 저장소에 포함되지 않는다. docs/ACCURACY_STATUS.md 참조.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "services", "ai-core", "src"))

from evalharness.__main__ import main  # noqa: E402

if __name__ == "__main__":
    argv = sys.argv[1:]
    if not argv or argv[0].startswith("-"):
        argv = ["run"] + argv
    sys.exit(main(argv))
