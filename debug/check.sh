#!/usr/bin/env bash
# debug-skills 관문: 1~2분 안에 끝나는 빠른 검사
set -euo pipefail
cd "$(dirname "$0")/.."
cd services/ai-core
../../venv/bin/python -m pytest -q -p no:cacheprovider tests/test_verdict_guardrail_inputs.py
