# BUG-20261229-verdict-guardrail-noise
- 상태: 수정 완료
- 트랙: Standard
- commit / 환경: 969cede, Python 3.12
- 기대 / 실제: 정상 분석에서는 가드레일 경고가 없다 / 매 분석마다 경고 2종이 남아 진짜 위반이 묻힌다
- 재현 명령: `cd services/ai-core && ../../venv/bin/python -m pytest tests/test_verdict_guardrail_inputs.py` (항상 재현)
- 근본 원인 (파일:줄):
  1. `src/agents/structured_output.py` `_validate_fusion_scores_impl`: `_active_modality_count`(개수)를 [0,1] 로 검사
  2. `src/agents/langgraph_orchestrator.py` `verdict_node`: 앞 단계 xai_node 가 만든 `explanation` 을 가드레일에 넘기지 않음
- 유출 코드: E3 / 놓친 이유: 검사 함수와 실제 상태 형식을 함께 시험하지 않았다
- 수정 시도: 1) 개수는 0 이상의 정수인지 검사, explanation 이 있을 때만 전달(없으면 계속 위반)
- 검증: 수정 전 2 failed, 수정 후 8 passed, 되돌리면 2 failed. tests 전체 907 passed, 1 skipped
- 관련 없는 기존 문제: `tests/test_adag_harness.py::test_gfd_image_contract` 는 간헐 실패한다. `ssim != 0.95` 를 단언하는데 무작위 SSIM 이 0.94~0.96 에 분포해 60회 중 1회 정확히 0.95 가 나왔다. 기대값 변경은 승인이 필요해 고치지 않았다
- 다음 행동: 실행 중인 ai-core 를 재시작해야 적용된다
