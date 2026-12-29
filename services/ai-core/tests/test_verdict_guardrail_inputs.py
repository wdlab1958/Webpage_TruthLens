"""Guardrail checks around the verdict node must not fire on healthy runs.

BUG-20261229-verdict-guardrail-noise: every analysis logged "Fusion scores validation failed" and
"Missing required verdict fields: ['explanation']", which hid genuine violations.
"""
import logging

import pytest

from agents import langgraph_orchestrator as orch
from agents.structured_output import DetectionStateValidator

SCORES = {"visual": 0.7, "final": 0.7, "_coverage": 0.8, "_insufficient_evidence": 0.0,
          "_dispersion": 0.1, "_active_modality_count": 2.0}


def test_modality_count_is_not_a_probability():
    assert DetectionStateValidator.validate_fusion_scores(SCORES)
    ok, issues = DetectionStateValidator.validate_state(
        {"media_path": "x.jpg", "media_type": "image", "fusion_scores": SCORES})
    assert ok, issues


@pytest.mark.parametrize("bad", [{"visual": 1.2}, {"final": -0.1}, {"_coverage": 1.5},
                                 {"_active_modality_count": -1}, {"_active_modality_count": 2.5}])
def test_real_violations_are_still_reported(bad):
    assert not DetectionStateValidator.validate_fusion_scores({**SCORES, **bad})


def _violations(monkeypatch, explanation):
    seen = []
    system = orch.get_guardrail_system()
    real = system.validate_verdict_output

    def spy(payload):
        result = real(payload)
        seen.append(list(result.violations))
        return result

    monkeypatch.setattr(system, "validate_verdict_output", spy)
    monkeypatch.setattr(orch, "get_guardrail_system", lambda: system)
    monkeypatch.setattr(orch, "LLAMAINDEX_AVAILABLE", False)
    import asyncio
    import sys
    monkeypatch.setitem(sys.modules, "rag_case_search", None)  # never touch the live case store
    state = {"media_path": "x.jpg", "media_type": "image", "fusion_scores": dict(SCORES),
             "module_results": {}, "debate_result": {}, "explanation": explanation, "audit_log": []}
    result = orch.verdict_node(state)
    if asyncio.iscoroutine(result):
        asyncio.run(result)
    assert seen, "guardrail was not reached"
    return seen[0]


def test_verdict_guardrail_receives_the_xai_explanation(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    assert not any("explanation" in v for v in _violations(monkeypatch, "근거 설명"))


def test_missing_explanation_is_still_a_violation(monkeypatch):
    assert any("explanation" in v for v in _violations(monkeypatch, ""))
