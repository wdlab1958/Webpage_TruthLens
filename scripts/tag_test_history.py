#!/usr/bin/env python3
"""
Phase 0-8: 운영 분석 이력에서 테스트 데이터를 분리·태깅한다.

logs/analysis_history.json 의 각 항목에 is_test=true/false 를 부여한다.
기본 패턴: empty.*, broken.*, evil.*, test_*, *_test.*, dummy*, sample*, 1-픽셀 업로드 등.
--purge 를 주면 is_test 항목을 logs/analysis_history.test.json 으로 옮기고 운영 파일에서 제거한다.

사용:
  venv/bin/python scripts/tag_test_history.py            # 태깅만 (dry-run 아님, 파일 갱신)
  venv/bin/python scripts/tag_test_history.py --dry-run
  venv/bin/python scripts/tag_test_history.py --purge
"""
import argparse
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "logs" / "analysis_history.json"
TEST_OUT = ROOT / "logs" / "analysis_history.test.json"

TEST_PATTERNS = [
    r"^empty\.", r"^broken\.", r"^evil\.", r"^test[_\-.]", r"[_\-]test\.", r"^dummy", r"^sample",
    r"^unit_", r"^proxy_", r"^gw_", r"^integration", r"^pytest", r"^tmp", r"^upload$", r"^analysis$",
]
_RX = [re.compile(p, re.IGNORECASE) for p in TEST_PATTERNS]


def is_test_entry(e: dict) -> bool:
    name = str(e.get("file_name") or "")
    if any(r.search(name) for r in _RX):
        return True
    if e.get("media_type") == "manual":
        return True
    # verdict produced with no evidence and no module scores from a zero-length run
    if (e.get("processing_time_ms", 1) or 0) == 0 and not e.get("modality_scores"):
        return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--purge", action="store_true", help="move is_test entries to analysis_history.test.json")
    args = ap.parse_args()

    if not HISTORY.exists():
        print(f"no history file at {HISTORY}")
        return 0
    data = json.loads(HISTORY.read_text(encoding="utf-8"))
    tagged = 0
    for e in data:
        flag = is_test_entry(e)
        if e.get("is_test") != flag:
            tagged += 1
        e["is_test"] = flag
    n_test = sum(1 for e in data if e["is_test"])
    print(f"entries={len(data)} test_tagged={n_test} changed={tagged}")
    for e in data:
        if e["is_test"]:
            print(f"  [TEST] {e.get('file_name')}  verdict={e.get('verdict')}  {e.get('created_at','')[:19]}")
    if args.dry_run:
        return 0

    backup = HISTORY.with_suffix(f".bak-{datetime.now():%Y%m%d%H%M%S}.json")
    shutil.copy2(HISTORY, backup)
    if args.purge:
        test_entries = [e for e in data if e["is_test"]]
        prod_entries = [e for e in data if not e["is_test"]]
        existing = json.loads(TEST_OUT.read_text(encoding="utf-8")) if TEST_OUT.exists() else []
        TEST_OUT.write_text(json.dumps(existing + test_entries, ensure_ascii=False, indent=1), encoding="utf-8")
        HISTORY.write_text(json.dumps(prod_entries, ensure_ascii=False), encoding="utf-8")
        print(f"purged {len(test_entries)} → {TEST_OUT}; production entries={len(prod_entries)}; backup={backup}")
    else:
        HISTORY.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        print(f"tagged in place; backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
