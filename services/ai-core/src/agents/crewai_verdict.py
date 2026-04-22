"""
crewai_verdict.py - CrewAI Multi-Expert Verdict System

Replaces simple threshold-based verdict with a CrewAI Crew of 4 specialist agents
that deliberate on detection evidence using local LLM models.
Supports hybrid inference: Ollama (dev) ↔ vLLM (production) via INFERENCE_ENGINE env var.
"""
import asyncio
import json
from typing import Dict, Any, Optional
from pathlib import Path
from loguru import logger
import yaml

from core.inference_client import get_inference_provider, get_current_engine

# Graceful import with availability flag
CREWAI_AVAILABLE = False
try:
    from crewai import Agent, Task, Crew, Process, LLM
    CREWAI_AVAILABLE = True
    logger.info("CrewAI loaded successfully")
except ImportError:
    logger.warning("CrewAI not available - will use fallback verdict logic")


def _load_agents_config() -> Dict[str, Any]:
    """Load agent configuration from YAML."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    return {}


class CrewAIVerdictSystem:
    """CrewAI-based multi-expert verdict deliberation system."""

    def __init__(self):
        self.config = _load_agents_config().get("crewai", {})
        self.enabled = self.config.get("enabled", False) and CREWAI_AVAILABLE
        self._llm = None

        if self.enabled:
            try:
                provider = get_inference_provider()
                raw_model_name = self.config.get("model_name", "ollama/llama3.2:3b")
                # Strip engine prefix if present for resolution
                base_name = raw_model_name.split("/", 1)[-1] if "/" in raw_model_name else raw_model_name
                model_string = provider.get_crewai_model_string(base_name)
                self._llm = LLM(
                    model=model_string,
                    base_url=provider.base_url if get_current_engine() == "ollama"
                             else f"{provider.base_url}/v1",
                )
                logger.info(f"CrewAI verdict system initialized: model={model_string}, "
                            f"engine={get_current_engine()}")
            except Exception as e:
                logger.warning(f"CrewAI LLM initialization failed: {e}")
                self.enabled = False
        else:
            logger.info("CrewAI verdict system disabled or unavailable")

    def _build_evidence_summary(self, state: Dict[str, Any]) -> str:
        """Build a text summary of all detection evidence for the agents."""
        parts = []

        fusion_scores = state.get("fusion_scores", {})
        if fusion_scores:
            parts.append("=== Fusion Scores ===")
            for k, v in fusion_scores.items():
                parts.append(f"  {k}: {v:.3f}" if isinstance(v, (int, float)) else f"  {k}: {v}")

        visual = state.get("visual_result", {})
        if visual and not visual.get("skipped"):
            parts.append("\n=== Visual Analysis ===")
            parts.append(f"  Fake probability: {visual.get('fake_probability', 'N/A')}")
            parts.append(f"  Method: {visual.get('method', 'N/A')}")
            parts.append(f"  Suspicious: {visual.get('is_suspicious', 'N/A')}")
            parts.append(f"  Laplacian: {visual.get('average_laplacian', 'N/A')}")
            parts.append(f"  Face detection rate: {visual.get('face_detection_rate', 'N/A')}")

        audio = state.get("audio_result", {})
        if audio and not audio.get("skipped"):
            parts.append("\n=== Audio Analysis ===")
            parts.append(f"  Fake probability: {audio.get('fake_probability', 'N/A')}")
            parts.append(f"  MFCC std: {audio.get('mfcc_std', 'N/A')}")
            parts.append(f"  Suspicious: {audio.get('is_suspicious', 'N/A')}")

        bio = state.get("biological_result", {})
        if bio and not bio.get("skipped"):
            parts.append("\n=== Biological Signal Analysis ===")
            parts.append(f"  Fake probability: {bio.get('fake_probability', 'N/A')}")
            rppg = bio.get("rppg", {})
            if rppg:
                parts.append(f"  Heart rate: {rppg.get('heart_rate', 'N/A')} BPM")
                parts.append(f"  HRV: {rppg.get('hrv', 'N/A')}")
                parts.append(f"  SNR: {rppg.get('snr', 'N/A')} dB")
                parts.append(f"  Valid: {rppg.get('is_valid', 'N/A')}")
            validity = bio.get("physiological_validity", {})
            if validity:
                parts.append(f"  Physiological validity confidence: {validity.get('confidence', 'N/A')}")

        # OCR / Text Forensics results
        ocr = state.get("ocr_result", {})
        if ocr and not ocr.get("skipped"):
            parts.append("\n=== OCR / Text Forensics ===")
            parts.append(f"  Total text regions: {ocr.get('total_regions', 0)}")
            parts.append(f"  OCR fake probability: {ocr.get('fake_probability', 'N/A')}")
            consistency = ocr.get("consistency", {})
            parts.append(f"  Text consistency score: {consistency.get('score', 'N/A')}")
            if consistency.get("anomalies"):
                for a in consistency["anomalies"][:3]:
                    parts.append(f"  Anomaly: {a.get('type', '')}: {a.get('text', '')[:50]}")

        text_forensics = state.get("text_forensics_result", {})
        if text_forensics and not text_forensics.get("skipped"):
            parts.append(f"  Forgery score: {text_forensics.get('forgery_score', 'N/A')}")
            for f in text_forensics.get("findings", [])[:3]:
                parts.append(f"  Finding: [{f.get('severity', '')}] {f.get('description', '')}")

        # A/V Sync results
        av_sync = state.get("av_sync_result", {})
        if av_sync and not av_sync.get("skipped"):
            parts.append("\n=== A/V Synchronization ===")
            parts.append(f"  Fake probability: {av_sync.get('fake_probability', 'N/A')}")
            parts.append(f"  Suspicious: {av_sync.get('is_suspicious', 'N/A')}")
            lip_sync = av_sync.get("lip_sync", {})
            if lip_sync:
                parts.append(f"  Lip sync correlation: {lip_sync.get('correlation', 'N/A')}")
                parts.append(f"  Lip sync delay: {lip_sync.get('delay_ms', 'N/A')}ms")
            speaker = av_sync.get("speaker_consistency", {})
            if speaker:
                parts.append(f"  Speaker consistent: {speaker.get('is_consistent', 'N/A')}")

        # Cross-modal results
        cross_modal = state.get("cross_modal_result", {})
        if cross_modal and not cross_modal.get("skipped"):
            parts.append("\n=== Cross-Modal Verification ===")
            parts.append(f"  Verdict: {cross_modal.get('verdict', 'N/A')}")
            parts.append(f"  Overall score: {cross_modal.get('overall_score', 'N/A')}")
            anomaly_summary = cross_modal.get("anomaly_summary", {})
            if anomaly_summary:
                parts.append(f"  Anomalies: {anomaly_summary.get('total', 0)} "
                            f"(critical={anomaly_summary.get('critical', 0)}, "
                            f"high={anomaly_summary.get('high', 0)})")

        explanation = state.get("explanation", "")
        if explanation:
            parts.append(f"\n=== XAI Explanation ===\n{explanation}")

        return "\n".join(parts) if parts else "No detection evidence available."

    def _fallback_verdict(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Enhanced threshold-based verdict with evidence-weighted adjustment.

        When CrewAI is disabled, this uses individual modality scores and
        VLM text evidence to make a more informed decision than raw thresholds.
        """
        fusion_scores = state.get("fusion_scores", {})
        final_prob = fusion_scores.get("final", 0.5)

        # Collect evidence from all modalities
        evidence = []
        evidence_boost = 0.0  # Additional suspicion from qualitative evidence
        active_modality_count = int(fusion_scores.get("_active_modality_count", 6))

        # Visual evidence: check VLM descriptions for suspicion keywords
        # NOTE: VLM fake_probability is already in the fusion score,
        # so evidence_boost should only add for STRONG qualitative signals
        # to avoid double-counting.
        visual = state.get("visual_result", {})
        if visual and not visual.get("skipped"):
            vis_prob = visual.get("fake_probability", 0.5)
            # Only strong manipulation keywords (not general compression artifacts)
            suspicion_keywords = [
                'distorted', 'unnatural', 'fake', 'manipulated',
                'warped', 'morphed', 'synthetic', 'deepfake', 'face swap',
                'cloned', 'generated',
            ]
            # Exclude generic descriptions that VLM produces for normal video
            exclude_phrases = [
                'unable to analyze', 'image not provided', 'cannot determine',
                'compression artifact', 'encoding artifact', 'video artifact',
                'moderate block', 'slight',
                'common artifact of', 'which is a common', 'could be',
                'no visible', 'no significant', 'appears natural',
            ]
            negation_prefixes = ['no ', 'not ', 'no_', 'without ', 'none ', "doesn't ", "don't ",
                                  "isn't ", "aren't ", "free of ", "absence of ", "lack of ",
                                  "no signs of ", "free from ", "devoid of ", "any "]
            vis_text_hits = 0
            for cat_key in ['face_anomalies', 'lighting_inconsistencies',
                           'texture_artifacts', 'anatomical_issues']:
                desc = str(visual.get(cat_key, {}).get('description', '')).lower()
                # Skip descriptions that indicate analysis was not possible
                if any(excl in desc for excl in exclude_phrases):
                    continue
                cat_hit = False  # Only count max 1 hit per category
                for kw in suspicion_keywords:
                    if cat_hit:
                        break
                    idx = desc.find(kw)
                    if idx < 0:
                        continue
                    prefix_window = desc[max(0, idx - 15):idx]
                    if any(neg in prefix_window for neg in negation_prefixes):
                        continue
                    vis_text_hits += 1
                    cat_hit = True

            # Also check VLM summary text for suspicion keywords
            summary_text = str(visual.get("summary", "")).lower()
            for kw in suspicion_keywords:
                if kw in summary_text:
                    idx = summary_text.find(kw)
                    prefix = summary_text[max(0, idx - 15):idx]
                    if not any(neg in prefix for neg in negation_prefixes):
                        vis_text_hits += 1

            # Boost based on textual evidence
            if vis_text_hits >= 3:
                evidence_boost += 0.15
                evidence.append({"type": "visual", "finding": f"VLM descriptions contain {vis_text_hits} suspicion indicators", "severity": "HIGH"})
            elif vis_text_hits >= 2:
                evidence_boost += 0.10
                evidence.append({"type": "visual", "finding": f"VLM descriptions contain {vis_text_hits} suspicion indicators", "severity": "MEDIUM"})
            elif vis_text_hits >= 1:
                evidence_boost += 0.05
                evidence.append({"type": "visual", "finding": f"VLM descriptions contain {vis_text_hits} suspicion indicator", "severity": "LOW"})

            if visual.get("is_suspicious") and vis_prob >= 0.7:
                evidence_boost += 0.05
                evidence.append({"type": "visual", "finding": "Visual metrics flagged suspicious", "severity": "MEDIUM"})

        # Audio evidence
        audio = state.get("audio_result", {})
        if audio and not audio.get("skipped"):
            audio_prob = audio.get("fake_probability", 0.5)
            if audio_prob > 0.6:
                evidence.append({"type": "audio", "finding": f"Audio anomaly detected (score: {audio_prob:.2f})", "severity": "MEDIUM"})

        # Biological evidence — validity 기반 신뢰도 체크
        if bio := state.get("biological_result"):
            if not bio.get("skipped"):
                bio_prob = bio.get("fake_probability", 0.5)
                bio_validity = bio.get("physiological_validity", {})
                bio_confidence = bio_validity.get("confidence", 0.5) if isinstance(bio_validity, dict) else 0.5
                rppg_info = bio.get("rppg", {})
                rppg_valid = rppg_info.get("is_valid", True) if isinstance(rppg_info, dict) else True

                # v4.4.2: bio_confidence가 낮으면 boost를 억제
                # rPPG 실패(짧은 영상, SNR 낮음)는 "분석 불가"이지 "FAKE 증거"가 아님
                bio_reliable = bio_confidence >= 0.40 and (rppg_valid or bio_confidence >= 0.60)

                if bio_prob >= 0.7 and bio_reliable:
                    evidence_boost += 0.12
                    evidence.append({"type": "biological", "finding": f"Biological signals indicate manipulation (score: {bio_prob:.2f})", "severity": "HIGH"})
                elif bio_prob >= 0.7 and not bio_reliable:
                    # 높은 의심이지만 분석 신뢰도 낮음 → 약한 boost + LOW severity
                    evidence_boost += 0.03
                    evidence.append({"type": "biological", "finding": f"Biological signals suspicious but low reliability (score: {bio_prob:.2f}, validity: {bio_confidence:.0%})", "severity": "LOW"})
                    logger.info(f"Bio evidence dampened: prob={bio_prob:.2f} but validity={bio_confidence:.2f}, rPPG_valid={rppg_valid}")
                elif bio_prob >= 0.5 and bio_reliable:
                    evidence_boost += 0.06
                    evidence.append({"type": "biological", "finding": f"Biological signals moderately suspicious (score: {bio_prob:.2f})", "severity": "MEDIUM"})
                if anomalies := bio.get("eye_blink", {}).get("anomalies"):
                    evidence.extend([
                        {"type": "biological", "finding": a["description"], "severity": a["severity"]}
                        for a in anomalies
                    ])
            else:
                evidence.append({"type": "biological", "finding": bio.get("reason", "Skipped"), "severity": "LOW"})

        # A/V sync evidence - check both overall score AND lip sync details
        av_sync = state.get("av_sync_result", {})
        if av_sync and not av_sync.get("skipped"):
            av_prob = av_sync.get("fake_probability", 0.5)
            lip_sync = av_sync.get("lip_sync", {})
            lip_corr = lip_sync.get("correlation", 1.0)
            lip_delay = abs(lip_sync.get("delay_ms", 0))
            lip_synced = lip_sync.get("is_synced", True)
            lip_status = lip_sync.get("status", "")

            # Only use lip sync evidence if it was actually analyzed (not skipped due to missing MediaPipe)
            lip_reliable = lip_status in ("success",)

            # v4.4.2: A/V sync boost — 다른 모달리티 교차 검증 필수
            # 음성/생체/시각이 REAL(<0.4)이면 lip-sync은 방송 편집에 의한 false positive 가능성 높음
            audio_prob_val = (state.get("audio_result", {}) or {}).get("fake_probability", 0.5)
            bio_prob_val = (state.get("biological_result", {}) or {}).get("fake_probability", 0.5)
            vis_prob_val = vis_prob if vis_prob else 0.5
            other_real_count = sum([audio_prob_val < 0.4, bio_prob_val < 0.4, vis_prob_val < 0.4])
            av_corroboration = sum([audio_prob_val > 0.5, bio_prob_val > 0.5])

            if lip_reliable and not lip_synced and (lip_corr < 0.1 or lip_delay > 1000):
                if av_corroboration >= 1:
                    evidence_boost += 0.12
                    sev = "HIGH"
                elif other_real_count >= 2:
                    # 음성+생체+시각 중 2개 이상이 확실한 REAL → boost 없음 (방송 편집 가능성)
                    sev = "LOW"
                    logger.info(f"A/V sync boost suppressed: {other_real_count} modalities strongly REAL "
                                f"(audio={audio_prob_val:.3f}, bio={bio_prob_val:.3f}, vis={vis_prob_val:.3f})")
                else:
                    evidence_boost += 0.05
                    sev = "MEDIUM"
                evidence.append({"type": "av_sync", "finding": f"Lip-sync failure (corr={lip_corr:.3f}, delay={lip_delay:.0f}ms)", "severity": sev})
            elif lip_reliable and not lip_synced:
                if av_corroboration >= 1:
                    evidence_boost += 0.06
                elif other_real_count < 2:
                    evidence_boost += 0.03
                evidence.append({"type": "av_sync", "finding": f"Lip-sync mismatch (corr={lip_corr:.3f}, delay={lip_delay:.0f}ms)", "severity": "MEDIUM"})
            elif lip_reliable and av_prob > 0.6 and av_corroboration >= 1:
                evidence_boost += 0.03
                evidence.append({"type": "av_sync", "finding": f"A/V sync anomaly (score: {av_prob:.2f})", "severity": "MEDIUM"})
            elif not lip_reliable:
                evidence.append({"type": "av_sync", "finding": f"Lip-sync analysis unavailable ({lip_status})", "severity": "INFO"})

        # Apply evidence-based boost to final_prob
        # v4.4.1: Cap evidence_boost for single-modality — partial credit only.
        # Visual evidence IS the fusion score, so full boost double-counts.
        # Allow up to 0.05 boost (strong qualitative signals only).
        if active_modality_count <= 1 and evidence_boost > 0.05:
            logger.info(f"Single-modality: capping evidence_boost={evidence_boost:.3f} -> 0.05")
            evidence_boost = 0.05
        # v4.4.3: Cap total evidence boost — prevents accumulated MEDIUM evidence
        # from flipping UNCERTAIN fusion to FAKE. Max boost = 0.10.
        max_boost = 0.10
        if evidence_boost > max_boost:
            logger.info(f"Evidence boost capped: {evidence_boost:.3f} -> {max_boost}")
            evidence_boost = max_boost
        adjusted_prob = min(final_prob + evidence_boost, 1.0)

        # Evidence-aware decision boundaries
        # v4.4.3: Calibrated thresholds for smartphone video FP reduction
        # FAKE raised to 0.60, REAL raised to 0.40
        if active_modality_count <= 1:
            fake_threshold = 0.65
            real_threshold = 0.30
        elif active_modality_count <= 2:
            fake_threshold = 0.60
            real_threshold = 0.35
        else:
            fake_threshold = 0.60
            real_threshold = 0.40

        # v4.4.2: Majority-REAL override — 다수 모달리티가 확실히 REAL이면
        # 단일 outlier에 의한 UNCERTAIN을 방지하고 REAL 임계값을 동적 상향
        all_modality_probs = []
        for mk in ["visual_result", "audio_result", "biological_result", "av_sync_result"]:
            mod = state.get(mk, {})
            if mod and not mod.get("skipped") and not mod.get("_unanalyzed"):
                all_modality_probs.append(mod.get("fake_probability", 0.5))

        if len(all_modality_probs) >= 3:
            real_count = sum(1 for p in all_modality_probs if p < 0.40)
            suspicious_count = sum(1 for p in all_modality_probs if p > 0.55)

            if real_count >= 3 and suspicious_count <= 1:
                # 다수(≥3)가 REAL이고 의심은 최대 1개 → REAL 임계값 상향
                real_threshold = 0.45
                logger.info(f"Majority-REAL detected: {real_count}/{len(all_modality_probs)} REAL, "
                            f"{suspicious_count} suspicious → real_threshold raised to {real_threshold}")

            if real_count >= 4 and suspicious_count <= 1 and adjusted_prob < 0.50:
                # 4개 이상 REAL + 의심 1개 이하 + adjusted_prob < 0.50 → REAL로 판정
                real_threshold = adjusted_prob + 0.01  # 확실히 REAL 범위에 포함
                logger.info(f"Strong majority-REAL override: {real_count}/{len(all_modality_probs)} REAL, "
                            f"adjusted_prob={adjusted_prob:.3f} → forcing REAL threshold to {real_threshold:.3f}")

        if adjusted_prob >= fake_threshold:
            verdict = "FAKE"
        elif adjusted_prob <= real_threshold:
            verdict = "REAL"
        else:
            verdict = "UNCERTAIN"

        logger.info(f"Threshold selection: modalities={active_modality_count}, "
                    f"FAKE>={fake_threshold}, REAL<={real_threshold}")

        # Confidence: scaled to adaptive boundaries
        if verdict == "FAKE":
            confidence = min(0.5 + (adjusted_prob - fake_threshold) * 2.2, 1.0)
        elif verdict == "REAL":
            confidence = min(0.5 + (real_threshold - adjusted_prob) * 1.67, 1.0)
        else:
            midpoint = (fake_threshold + real_threshold) / 2
            confidence = max(0.1, 1.0 - abs(adjusted_prob - midpoint) * 3)
        if active_modality_count <= 1:
            max_confidence = 0.60
            if confidence > max_confidence:
                logger.warning(f"Single-modality confidence capped: {confidence:.3f} -> {max_confidence}")
                confidence = max_confidence
        elif active_modality_count <= 2:
            max_confidence = 0.75
            if confidence > max_confidence:
                logger.warning(f"Low-modality confidence capped: {confidence:.3f} -> {max_confidence}")
                confidence = max_confidence

        logger.info(f"Fallback verdict: final_prob={final_prob:.3f} + boost={evidence_boost:.3f} "
                    f"= adjusted={adjusted_prob:.3f} -> {verdict} "
                    f"(confidence={confidence:.3f}, active_modalities={active_modality_count})")

        return {
            "verdict": verdict,
            "confidence": confidence,
            "evidence": evidence,
            "method": "threshold_fallback",
            "reasoning": (f"Evidence-weighted verdict: final_prob={final_prob:.3f}, "
                         f"evidence_boost={evidence_boost:.3f}, adjusted={adjusted_prob:.3f}, "
                         f"active_modalities={active_modality_count}")
        }

    async def deliberate(self, state: Dict[str, Any],
                         rag_context: str = "") -> Dict[str, Any]:
        """
        Run CrewAI multi-expert deliberation on detection results.

        Args:
            state: Current DetectionState dictionary
            rag_context: Optional RAG similar case context

        Returns:
            Dict with verdict, confidence, evidence, and reasoning
        """
        if not self.enabled:
            logger.info("CrewAI disabled, using fallback verdict")
            return self._fallback_verdict(state)

        try:
            evidence_summary = self._build_evidence_summary(state)
            if rag_context:
                evidence_summary += f"\n{rag_context}"

            agents_config = self.config.get("agents", {})
            verbose = self.config.get("verbose", False)
            max_iter = self.config.get("max_iter", 3)
            process_mode = self.config.get("process_mode", "sequential")
            enable_memory = self.config.get("enable_memory", False)

            # Create 6 specialist agents (Phase 1.4 expansion)
            visual_expert = Agent(
                role=agents_config.get("visual_forensics_expert", {}).get("role", "Visual Forensics Expert"),
                goal=agents_config.get("visual_forensics_expert", {}).get("goal", "Analyze visual artifacts"),
                backstory=agents_config.get("visual_forensics_expert", {}).get("backstory", "Senior visual forensics analyst"),
                llm=self._llm, verbose=verbose, allow_delegation=False, max_iter=max_iter,
            )

            audio_expert = Agent(
                role=agents_config.get("audio_forensics_expert", {}).get("role", "Audio Forensics Expert"),
                goal=agents_config.get("audio_forensics_expert", {}).get("goal", "Analyze audio signals"),
                backstory=agents_config.get("audio_forensics_expert", {}).get("backstory", "Audio forensics specialist"),
                llm=self._llm, verbose=verbose, allow_delegation=False, max_iter=max_iter,
            )

            biometric_analyst = Agent(
                role=agents_config.get("biometric_analyst", {}).get("role", "Biometric Analyst"),
                goal=agents_config.get("biometric_analyst", {}).get("goal", "Evaluate biological signals"),
                backstory=agents_config.get("biometric_analyst", {}).get("backstory", "Biometric signal analyst"),
                llm=self._llm, verbose=verbose, allow_delegation=False, max_iter=max_iter,
            )

            # NEW: OCR/Document Expert (Phase 1.4)
            ocr_expert = Agent(
                role=agents_config.get("ocr_document_expert", {}).get("role", "OCR/Document Forensics Expert"),
                goal=agents_config.get("ocr_document_expert", {}).get("goal",
                    "Analyze text overlays, subtitles, document authenticity, and font consistency"),
                backstory=agents_config.get("ocr_document_expert", {}).get("backstory",
                    "You specialize in document forensics and text analysis. You examine OCR-extracted text "
                    "for manipulation signs, font inconsistencies, and subtitle tampering."),
                llm=self._llm, verbose=verbose, allow_delegation=False, max_iter=max_iter,
            )

            # NEW: A/V Sync Expert (Phase 1.4)
            av_sync_expert = Agent(
                role=agents_config.get("av_sync_expert", {}).get("role", "Audio-Visual Synchronization Expert"),
                goal=agents_config.get("av_sync_expert", {}).get("goal",
                    "Analyze lip-sync accuracy, speaker consistency, and cross-modal coherence"),
                backstory=agents_config.get("av_sync_expert", {}).get("backstory",
                    "You are an expert in audio-visual synchronization analysis. You detect mismatches "
                    "between lip movements and speech, speaker voice consistency, and cross-modal anomalies."),
                llm=self._llm, verbose=verbose, allow_delegation=False, max_iter=max_iter,
            )

            chief_analyst = Agent(
                role=agents_config.get("chief_analyst", {}).get("role", "Chief Analyst"),
                goal=agents_config.get("chief_analyst", {}).get("goal", "Synthesize final verdict"),
                backstory=agents_config.get("chief_analyst", {}).get("backstory", "Lead analyst"),
                llm=self._llm, verbose=verbose,
                allow_delegation=(process_mode == "hierarchical"),
                max_iter=max_iter,
            )

            # Create tasks for each specialist
            visual_task = Task(
                description=f"Analyze the following detection evidence from a visual forensics perspective. "
                            f"Focus on visual artifacts, face manipulation traces, and image quality anomalies.\n\n"
                            f"Evidence:\n{evidence_summary}\n\n"
                            f"Provide your assessment: is this media REAL or FAKE? Include confidence level.",
                expected_output="Visual forensics assessment with verdict (REAL/FAKE/UNCERTAIN) and reasoning",
                agent=visual_expert,
            )

            audio_task = Task(
                description=f"Analyze the following detection evidence from an audio forensics perspective. "
                            f"Focus on voice cloning indicators, TTS artifacts, and A/V sync.\n\n"
                            f"Evidence:\n{evidence_summary}\n\n"
                            f"Provide your assessment: is this media REAL or FAKE? Include confidence level.",
                expected_output="Audio forensics assessment with verdict (REAL/FAKE/UNCERTAIN) and reasoning",
                agent=audio_expert,
            )

            biometric_task = Task(
                description=f"Analyze the following detection evidence from a biometric perspective. "
                            f"Focus on rPPG heart rate validity, eye blink patterns, and physiological consistency.\n\n"
                            f"Evidence:\n{evidence_summary}\n\n"
                            f"Provide your assessment: is this media REAL or FAKE? Include confidence level.",
                expected_output="Biometric assessment with verdict (REAL/FAKE/UNCERTAIN) and reasoning",
                agent=biometric_analyst,
            )

            ocr_task = Task(
                description=f"Analyze the following detection evidence from an OCR/document forensics perspective. "
                            f"Focus on text overlay manipulation, font inconsistencies, subtitle tampering, and "
                            f"cross-modal text anomalies.\n\n"
                            f"Evidence:\n{evidence_summary}\n\n"
                            f"Provide your assessment: is this media REAL or FAKE? Include confidence level.",
                expected_output="OCR/Document forensics assessment with verdict (REAL/FAKE/UNCERTAIN) and reasoning",
                agent=ocr_expert,
            )

            av_sync_task = Task(
                description=f"Analyze the following detection evidence from an A/V synchronization perspective. "
                            f"Focus on lip-sync accuracy, speaker voice consistency, and cross-modal coherence.\n\n"
                            f"Evidence:\n{evidence_summary}\n\n"
                            f"Provide your assessment: is this media REAL or FAKE? Include confidence level.",
                expected_output="A/V sync assessment with verdict (REAL/FAKE/UNCERTAIN) and reasoning",
                agent=av_sync_expert,
            )

            chief_task = Task(
                description=f"You have received assessments from five forensic specialists analyzing the same media. "
                            f"Synthesize their findings into a final verdict.\n\n"
                            f"Original evidence:\n{evidence_summary}\n\n"
                            f"Provide your FINAL VERDICT in this exact format:\n"
                            f"VERDICT: [REAL/FAKE/UNCERTAIN]\n"
                            f"CONFIDENCE: [0.0-1.0]\n"
                            f"REASONING: [your explanation]",
                expected_output="Final verdict with VERDICT, CONFIDENCE, and REASONING fields",
                agent=chief_analyst,
            )

            # Phase 2.3: Support hierarchical process mode
            all_specialists = [visual_expert, audio_expert, biometric_analyst,
                               ocr_expert, av_sync_expert]
            all_tasks = [visual_task, audio_task, biometric_task,
                         ocr_task, av_sync_task, chief_task]

            if process_mode == "hierarchical":
                crew = Crew(
                    agents=all_specialists,
                    tasks=[chief_task],  # Chief delegates to specialists
                    process=Process.hierarchical,
                    manager_agent=chief_analyst,
                    memory=enable_memory,
                    verbose=verbose,
                )
            else:
                crew = Crew(
                    agents=all_specialists + [chief_analyst],
                    tasks=all_tasks,
                    process=Process.sequential,
                    memory=enable_memory,
                    verbose=verbose,
                )

            # crew.kickoff() is sync, wrap in executor with 180s timeout
            loop = asyncio.get_event_loop()
            try:
                result = await asyncio.wait_for(
                    loop.run_in_executor(None, crew.kickoff),
                    timeout=180
                )
            except asyncio.TimeoutError:
                logger.warning("CrewAI deliberation timed out (180s), using fallback")
                return self._fallback_verdict(state)

            # Parse the chief analyst's output
            result_text = str(result)
            parsed = self._parse_verdict_output(result_text, state)

            logger.info(f"CrewAI verdict: {parsed['verdict']} (confidence: {parsed['confidence']:.2f})")
            return parsed

        except Exception as e:
            logger.error(f"CrewAI deliberation failed: {e}, falling back to threshold")
            return self._fallback_verdict(state)

    def _parse_verdict_output(self, text: str, state: Dict[str, Any]) -> Dict[str, Any]:
        """Parse the chief analyst's output into structured result."""
        text_upper = text.upper()

        # Extract verdict
        verdict = "UNCERTAIN"
        if "VERDICT:" in text_upper:
            after_verdict = text_upper.split("VERDICT:")[1].strip()
            if after_verdict.startswith("FAKE"):
                verdict = "FAKE"
            elif after_verdict.startswith("REAL"):
                verdict = "REAL"
            elif after_verdict.startswith("UNCERTAIN"):
                verdict = "UNCERTAIN"
        elif "FAKE" in text_upper and "REAL" not in text_upper:
            verdict = "FAKE"
        elif "REAL" in text_upper and "FAKE" not in text_upper:
            verdict = "REAL"

        # Extract confidence
        confidence = 0.5
        if "CONFIDENCE:" in text_upper:
            try:
                conf_str = text_upper.split("CONFIDENCE:")[1].strip().split()[0]
                conf_val = float(conf_str.strip("[]"))
                if 0.0 <= conf_val <= 1.0:
                    confidence = conf_val
            except (ValueError, IndexError):
                pass

        # If no explicit confidence, derive from fusion scores
        if confidence == 0.5:
            fusion_scores = state.get("fusion_scores", {})
            final_prob = fusion_scores.get("final", 0.5)
            confidence = abs(final_prob - 0.5) * 2

        # Build evidence from state
        evidence = []
        if bio := state.get("biological_result"):
            if not bio.get("skipped"):
                if anomalies := bio.get("eye_blink", {}).get("anomalies"):
                    evidence.extend([
                        {"type": "biological", "finding": a["description"], "severity": a["severity"]}
                        for a in anomalies
                    ])

        return {
            "verdict": verdict,
            "confidence": confidence,
            "evidence": evidence,
            "method": "crewai_deliberation",
            "reasoning": text[:500],
        }


# Module-level singleton
_crewai_verdict_system: Optional[CrewAIVerdictSystem] = None


def get_crewai_verdict_system() -> CrewAIVerdictSystem:
    """Get or create the CrewAI verdict system singleton."""
    global _crewai_verdict_system
    if _crewai_verdict_system is None:
        _crewai_verdict_system = CrewAIVerdictSystem()
    return _crewai_verdict_system
