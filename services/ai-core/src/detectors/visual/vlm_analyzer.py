"""
vlm_analyzer.py - Vision-Language Model Based Visual Analysis

Uses VLM (llava-next) to detect deepfake artifacts with advanced visual understanding.
"""

import base64
import json
import asyncio
from io import BytesIO
from typing import List, Dict, Any, Optional
import numpy as np
import cv2
from PIL import Image
from loguru import logger
from langchain_core.messages import HumanMessage

from core.ollama_client import get_ollama_manager
from detectors.visual.vlm_schema import validate_frame_result as _validate_frame_result
import os as _os
# Phase 1-5 (H-02): strict mode = JSON-schema output only; prose heuristics are disabled.
STRICT_STRUCTURED_OUTPUT = _os.getenv('TRUTHLENS_STRICT_STRUCTURED_OUTPUT', '1') not in ('0', 'false', 'False')


class VLMAnalyzer:
    """VLM 기반 딥페이크 시각적 분석기"""

    def __init__(self, model_type: str = "primary"):
        """
        Initialize VLM Analyzer with graceful fallback.

        If VLM/Ollama is not available (no GPU, service down),
        falls back to OpenCVFallbackAnalyzer automatically.

        Args:
            model_type: Type of VLM to use ('primary', 'high_precision', 'fast')
        """
        self.model_type = model_type
        self.vlm = None
        self._fallback_mode = False

        try:
            self.ollama_manager = get_ollama_manager()
            self.vlm = self.ollama_manager.get_vlm(model_type)
            logger.info(f"VLM Analyzer initialized with model type: {model_type}")
        except Exception as e:
            logger.warning(f"VLM initialization failed ({e}), using OpenCV fallback")
            self._fallback_mode = True
            self._fallback_analyzer = OpenCVFallbackAnalyzer()

    def _encode_frame(self, frame: np.ndarray, quality: int = 70,
                      max_dim: int = 512) -> str:
        """
        Encode frame to base64 for VLM input.
        Resizes large frames to max_dim to reduce VLM inference time.

        Args:
            frame: Image frame in numpy array (BGR)
            quality: JPEG compression quality (0-100)
            max_dim: Maximum dimension (width or height) for resize

        Returns:
            Base64 encoded image string
        """
        h, w = frame.shape[:2]

        # Resize if larger than max_dim to speed up VLM inference
        if max(h, w) > max_dim:
            scale = max_dim / max(h, w)
            new_w, new_h = int(w * scale), int(h * scale)
            frame = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)

        # Convert BGR to RGB
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Convert to PIL Image
        pil_image = Image.fromarray(frame_rgb)

        # Compress to JPEG in memory
        buffer = BytesIO()
        pil_image.save(buffer, format='JPEG', quality=quality)
        img_bytes = buffer.getvalue()

        # Base64 encode
        img_base64 = base64.b64encode(img_bytes).decode('utf-8')
        return img_base64

    async def analyze_frame(self, frame: np.ndarray, frame_idx: int) -> Dict[str, Any]:
        """
        Analyze single frame for deepfake artifacts using VLM

        Falls back to OpenCV-based analysis if VLM is not available.

        Args:
            frame: Image frame in numpy array (BGR)
            frame_idx: Frame index for tracking

        Returns:
            Dictionary containing analysis results
        """
        if self._fallback_mode:
            result = self._fallback_analyzer.analyze_frame(frame)
            result['frame_idx'] = frame_idx
            return result

        try:
            # Encode frame
            img_base64 = self._encode_frame(frame)

            # Create prompt for deepfake/AI-generated detection
            prompt = """You are a forensic image analyst. Determine if this image is REAL or AI-GENERATED (by Stable Diffusion, Midjourney, DALL-E, Sora, Runway, etc.) or a DEEPFAKE.

Look for these AI-generation artifacts:
- Unnatural skin smoothness, plastic-like texture, or overly perfect complexion
- Inconsistent or physically impossible lighting/shadows
- Distorted hands, fingers, teeth, ears, or jewelry
- Too-perfect symmetry or uncanny valley appearance
- Background inconsistencies, warped objects, or floating elements

Rate each from 0 (natural) to 10 (clearly AI-generated):
- face_anomalies: score and description
- lighting_inconsistencies: score and description
- texture_artifacts: score and description
- anatomical_issues: score and description
- compression_artifacts: score and description
- overall_suspicion: 0-10

IMPORTANT: Respond ONLY with JSON, no other text:
{"face_anomalies":{"score":N,"description":"..."},"lighting_inconsistencies":{"score":N,"description":"..."},"texture_artifacts":{"score":N,"description":"..."},"anatomical_issues":{"score":N,"description":"..."},"compression_artifacts":{"score":N,"description":"..."},"overall_suspicion":N,"summary":"..."}"""

            # Call VLM with timeout — v4.4.1: reduced from 180s to 90s per frame
            # Shorter timeout prevents one slow frame from blocking the entire sequence.
            # Combined with parallel execution, total wall-time drops from 540s to ~120s.
            try:
                response = await asyncio.wait_for(
                    self.vlm.ainvoke([
                        HumanMessage(content=[
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": f"data:image/jpeg;base64,{img_base64}"
                            }
                        ])
                    ]),
                    timeout=90
                )
            except asyncio.TimeoutError:
                logger.warning(f"VLM analysis timed out for frame {frame_idx} (90s)")
                return self._get_fallback_result(frame_idx, error="VLM timeout (90s)")

            # Parse JSON response
            response_text = response.content.strip() if response.content else ""
            logger.info(f"Frame {frame_idx} VLM raw response ({len(response_text)} chars): "
                       f"{response_text[:300]}")

            # Extract JSON from markdown code blocks if present
            if "```json" in response_text:
                json_start = response_text.find("```json") + 7
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()
            elif "```" in response_text:
                json_start = response_text.find("```") + 3
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()

            # Handle "Extra data" - parse only the first JSON object
            try:
                result = json.loads(response_text)
            except json.JSONDecodeError:
                # Find the end of the first complete JSON object by brace matching
                depth = 0
                end_pos = 0
                for i, ch in enumerate(response_text):
                    if ch == '{':
                        depth += 1
                    elif ch == '}':
                        depth -= 1
                        if depth == 0:
                            end_pos = i + 1
                            break
                if end_pos > 0:
                    result = json.loads(response_text[:end_pos])
                else:
                    raise
            result['frame_idx'] = frame_idx

            # Phase 1-5: schema validation — malformed structure is a FAILED frame, never "estimated"
            if STRICT_STRUCTURED_OUTPUT and not _validate_frame_result(result):
                logger.warning(f"Frame {frame_idx}: VLM JSON does not satisfy schema → FAILED (strict mode)")
                return self._get_fallback_result(frame_idx, error="schema_validation_failed")

            # Compute fake_probability from category scores (model often returns 0.0)
            cat_keys = ['face_anomalies', 'lighting_inconsistencies', 'texture_artifacts',
                        'anatomical_issues', 'compression_artifacts']
            scores = [result.get(k, {}).get('score', 0) for k in cat_keys if k in result]

            # Text-based score correction: VLMs often give low numeric scores
            # while describing clear anomalies in the description text.
            # Detect this contradiction and correct the scores upward.
            # (disabled in strict mode — H-02: numeric scores must come from the model, not prose regex)
            for cat_key in ([] if STRICT_STRUCTURED_OUTPUT else cat_keys):
                cat = result.get(cat_key, {})
                if not isinstance(cat, dict):
                    continue
                raw_score = cat.get('score', 0)
                desc = str(cat.get('description', '')).lower()
                text_boost = self._estimate_suspicion_from_text(desc)
                if text_boost > raw_score:
                    corrected = round((raw_score + text_boost) / 2, 1)
                    logger.debug(f"Score correction {cat_key}: {raw_score} -> {corrected} "
                                f"(text_boost={text_boost})")
                    cat['score'] = corrected
                    cat['score_corrected'] = True

            # Recompute scores after correction
            scores = [result.get(k, {}).get('score', 0) for k in cat_keys if k in result]
            if scores:
                max_s = max(scores)
                avg_s = float(np.mean(scores))
                # Also factor in overall_suspicion if VLM provided it
                overall_s = result.get('overall_suspicion', 0)
                if overall_s and overall_s > max_s:
                    max_s = (max_s + overall_s) / 2
                result['fake_probability'] = float(np.clip((0.7 * max_s + 0.3 * avg_s) / 10.0, 0.0, 1.0))

            logger.debug(f"Frame {frame_idx} VLM analysis: suspicion={result.get('overall_suspicion')}, "
                        f"fake_prob={result.get('fake_probability', 'N/A')}")
            return result

        except json.JSONDecodeError as e:
            if STRICT_STRUCTURED_OUTPUT:
                # Phase 1-5 (H-02): parse failure == FAILED. No regex score extraction from prose.
                logger.warning(f"VLM response is not valid JSON → frame {frame_idx} FAILED (strict mode): {e}")
                return self._get_fallback_result(frame_idx, error=f"json_parse_failed: {e}")
            logger.warning(f"VLM response is not JSON, attempting text extraction: {e}")
            logger.debug(f"Raw response: {response_text[:500]}")
            # Fallback: parse scores from free-text response (e.g., markdown)
            result = self._parse_text_response(response_text, frame_idx)
            if result:
                return result
            return self._get_fallback_result(frame_idx, error=str(e))

        except Exception as e:
            logger.error(f"VLM analysis failed for frame {frame_idx}: {e}")
            return self._get_fallback_result(frame_idx, error=str(e))

    @staticmethod
    def _estimate_suspicion_from_text(description: str) -> float:
        """
        Estimate suspicion score from VLM description text.

        VLMs (especially llama3.2-vision) frequently assign low numeric scores
        while describing clear anomalies in text. This method detects suspicion
        keywords in the description and returns a corrected score (0-10).

        Args:
            description: VLM category description text (lowercase)

        Returns:
            Estimated score 0-10 based on text content
        """
        if not description:
            return 0.0

        # High-suspicion keywords (score 7-9)
        high_keywords = [
            'distorted', 'unnatural', 'fake', 'manipulated', 'synthetic',
            'generated', 'deepfake', 'irregular shape', 'misplaced',
            'clearly artificial', 'obvious artifact', 'significant anomal',
            'heavily modified', 'warped', 'morphed',
        ]
        # Medium-suspicion keywords (score 5-7)
        medium_keywords = [
            'blurry', 'pixelated', 'artifact', 'inconsisten', 'uneven',
            'harsh shadow', 'unnatural glow', 'smoothing', 'lack of detail',
            'visible texture', 'mismatch', 'irregularit', 'suspicious',
            'anomal', 'unusual', 'imperfect', 'not natural',
        ]
        # Low-suspicion keywords (score 3-5)
        low_keywords = [
            'slight', 'minor', 'subtle', 'small', 'faint',
            'barely noticeable', 'minimal',
        ]
        # Negation: reduce score when preceded by "no" patterns
        negation_patterns = [
            'no face anomal', 'no lighting inconsisten', 'no texture artifact',
            'no anatomical issue', 'no compression artifact', 'no wrong',
            'no blurring', 'no smoothing', 'no mismatched', 'no warping',
            'completely normal', 'no issues', 'natural appearance',
        ]

        # Check negations first
        negation_count = sum(1 for p in negation_patterns if p in description)

        # Count suspicion hits
        high_hits = sum(1 for k in high_keywords if k in description)
        medium_hits = sum(1 for k in medium_keywords if k in description)
        low_hits = sum(1 for k in low_keywords if k in description)

        # VLM often outputs contradictory text like:
        # "No anomalies; The face appears distorted and unnatural"
        # In this case both negation and high keywords fire.
        # The positive evidence should dominate because it's more specific.

        if high_hits > 0:
            base = 7.0 + min(high_hits - 1, 2)  # 7-9
        elif medium_hits > 0:
            base = 5.0 + min(medium_hits - 1, 2)  # 5-7
        elif low_hits > 0:
            base = 3.0 + min(low_hits - 1, 2)  # 3-5
        else:
            base = 0.0

        # Reduce for negations, but don't fully cancel positive evidence
        if negation_count > 0 and base > 0:
            base = max(base - negation_count * 1.5, base * 0.5)

        return min(base, 10.0)

    def _parse_text_response(self, text: str, frame_idx: int) -> Optional[Dict[str, Any]]:
        """
        Parse VLM free-text/markdown response into structured scores.
        Called when JSON parsing fails (common with llama3.2-vision).

        Looks for patterns like:
          **Face Anomalies:** 7 or face_anomalies: 3 or Score: 8
        """
        import re
        categories = {
            'face_anomalies': ['face.anomal', 'face_anomal'],
            'lighting_inconsistencies': ['light', 'illuminat', 'shadow'],
            'texture_artifacts': ['texture', 'artifact', 'smooth'],
            'anatomical_issues': ['anatom', 'proportion', 'symmetr'],
            'compression_artifacts': ['compress', 'quality', 'jpeg', 'block'],
        }

        result = {'frame_idx': frame_idx}
        text_lower = text.lower()
        found_any = False

        for cat_key, keywords in categories.items():
            score = 5  # default uncertain
            desc = ""
            for kw in keywords:
                # Find "keyword... N" or "keyword: N" pattern
                pattern = rf'{kw}[^0-9]*?(\d+(?:\.\d+)?)'
                match = re.search(pattern, text_lower)
                if match:
                    val = float(match.group(1))
                    if 0 <= val <= 10:
                        score = int(val)
                        # Extract surrounding text as description
                        start = max(0, match.start() - 10)
                        end = min(len(text), match.end() + 50)
                        desc = text[start:end].strip()
                        found_any = True
                        break
            result[cat_key] = {'score': score, 'description': desc or 'Parsed from text'}

        if not found_any:
            # No numeric scores found; use text-based suspicion estimation
            text_suspicion = self._estimate_suspicion_from_text(text_lower)
            if text_suspicion > 0:
                for cat_key in categories:
                    result[cat_key] = {'score': int(text_suspicion), 'description': 'Estimated from text'}
                found_any = True
                logger.info(f"Frame {frame_idx}: estimated suspicion from text: {text_suspicion:.1f}")
            else:
                logger.warning(f"Frame {frame_idx}: could not extract any scores from text response")
                return None

        # Text-based score correction: VLM frequently gives low numeric scores
        # (e.g., "Face Anomalies: 2") while describing clear anomalies in text
        # (e.g., "distorted skin, unnatural texture"). Correct upward.
        for cat_key, keywords in categories.items():
            cat = result.get(cat_key, {})
            raw_score = cat.get('score', 0)
            # Find description text near this category
            cat_desc = cat.get('description', '')
            # Also search the full text around category keywords
            for kw in keywords:
                kw_idx = text_lower.find(kw)
                if kw_idx >= 0:
                    window = text_lower[kw_idx:min(len(text_lower), kw_idx + 200)]
                    cat_desc = cat_desc + ' ' + window
                    break
            text_boost = self._estimate_suspicion_from_text(cat_desc.lower())
            if text_boost > raw_score:
                corrected = round((raw_score + text_boost) / 2, 1)
                logger.debug(f"Text correction {cat_key}: {raw_score} -> {corrected} "
                            f"(text_boost={text_boost:.1f})")
                result[cat_key] = {'score': corrected,
                                   'description': cat.get('description', ''),
                                   'score_corrected': True}

        # overall_suspicion from text
        overall_match = re.search(r'overall[^0-9]*?(\d+(?:\.\d+)?)', text_lower)
        result['overall_suspicion'] = int(float(overall_match.group(1))) if overall_match else 5

        # Also boost overall_suspicion from text evidence
        overall_text_boost = self._estimate_suspicion_from_text(text_lower)
        if overall_text_boost > result['overall_suspicion']:
            result['overall_suspicion'] = int((result['overall_suspicion'] + overall_text_boost) / 2)

        result['summary'] = text[:200]

        # Compute fake_probability
        scores = [result[k]['score'] for k in categories]
        max_s = max(scores)
        avg_s = float(np.mean(scores))
        overall_s = result.get('overall_suspicion', 0)
        if overall_s > max_s:
            max_s = (max_s + overall_s) / 2
        result['fake_probability'] = float(np.clip((0.7 * max_s + 0.3 * avg_s) / 10.0, 0.0, 1.0))
        result['_parsed_from_text'] = True

        logger.info(f"Frame {frame_idx} parsed from text: scores={scores}, "
                   f"fake_prob={result['fake_probability']:.3f}")
        return result

    def _get_fallback_result(self, frame_idx: int, error: str = "") -> Dict[str, Any]:
        """
        Get fallback result when VLM analysis fails

        Args:
            frame_idx: Frame index
            error: Error message

        Returns:
            Default analysis result
        """
        return {
            'frame_idx': frame_idx,
            'face_anomalies': {'score': 5, 'description': 'VLM analysis unavailable'},
            'lighting_inconsistencies': {'score': 5, 'description': 'VLM analysis unavailable'},
            'texture_artifacts': {'score': 5, 'description': 'VLM analysis unavailable'},
            'anatomical_issues': {'score': 5, 'description': 'VLM analysis unavailable'},
            'compression_artifacts': {'score': 5, 'description': 'VLM analysis unavailable'},
            'overall_suspicion': 5,
            'fake_probability': 0.5,
            'summary': f'VLM analysis failed: {error}',
            'error': error,
            '_fallback': True,  # Marker: this is NOT a real analysis result
        }

    async def analyze_frame_sequence(
        self,
        frames: List[np.ndarray],
        num_samples: int = 5,
        sample_strategy: str = "uniform",
        frame_indices: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """
        Analyze a sequence of frames using parallel VLM inference

        Args:
            frames: List of image frames
            num_samples: Number of frames to sample and analyze
            sample_strategy: Sampling strategy ('uniform', 'random', 'adaptive')

        Returns:
            Aggregated analysis results
        """
        if not frames:
            logger.warning("No frames provided for VLM analysis")
            return self._get_empty_sequence_result()

        # Sample frames (explicit deterministic indices take precedence — Phase 1-8)
        if frame_indices:
            sampled_indices = sorted({int(i) for i in frame_indices if 0 <= int(i) < len(frames)})
        else:
            sampled_indices = self._sample_frames(len(frames), num_samples, sample_strategy)
        sampled_frames = [(frames[idx], idx) for idx in sampled_indices]

        logger.info(f"Analyzing {len(sampled_frames)} frames with VLM (strategy: {sample_strategy})")

        # v4.4.1: Parallel frame analysis with 120s total wall-time cap
        # Individual frame timeout is 90s (set in analyze_frame).
        # asyncio.gather runs all frames concurrently; gather + wait_for
        # caps total wall-time so one slow model doesn't block everything.
        async def _safe_analyze(frame, idx):
            try:
                return await self.analyze_frame(frame, idx)
            except Exception as e:
                logger.error(f"Frame {idx} analysis exception: {e}")
                return self._get_fallback_result(idx, error=str(e))

        tasks = [_safe_analyze(frame, idx) for frame, idx in sampled_frames]
        try:
            results = list(await asyncio.wait_for(
                asyncio.gather(*tasks),
                timeout=120  # total wall-time cap
            ))
        except asyncio.TimeoutError:
            logger.warning("VLM batch analysis timed out (120s total)")
            results = [self._get_fallback_result(idx, error="batch timeout (120s)")
                       for _, idx in sampled_frames]

        for r in results:
            if isinstance(r, dict) and not r.get('_fallback') and not r.get('error'):
                logger.info(f"Frame {r.get('frame_idx','?')} analyzed: "
                           f"fake_prob={r.get('fake_probability', '?')}")

        # Filter out fallback results — only keep real analyses
        valid_results = [
            r for r in results
            if isinstance(r, dict) and 'error' not in r and not r.get('_fallback')
        ]
        failed_count = len(results) - len(valid_results)
        if failed_count > 0:
            logger.warning(f"VLM frame analysis: {len(valid_results)} succeeded, "
                          f"{failed_count} failed (excluded from aggregation)")

        if not valid_results:
            logger.error("All VLM analyses failed — returning unanalyzed marker")
            return self._get_empty_sequence_result()

        # Aggregate results
        aggregated = self._aggregate_results(valid_results)
        aggregated['num_frames_analyzed'] = len(valid_results)
        aggregated['total_frames'] = len(frames)
        aggregated['sample_indices'] = sampled_indices

        logger.info(f"VLM sequence analysis complete: fake_probability={aggregated['fake_probability']:.3f}")
        return aggregated

    def _sample_frames(
        self,
        total_frames: int,
        num_samples: int,
        strategy: str
    ) -> List[int]:
        """
        Sample frame indices based on strategy

        Args:
            total_frames: Total number of frames available
            num_samples: Number of frames to sample
            strategy: Sampling strategy

        Returns:
            List of frame indices to analyze
        """
        num_samples = min(num_samples, total_frames)

        if strategy == "uniform":
            # Evenly spaced samples
            step = max(1, total_frames // num_samples)
            indices = list(range(0, total_frames, step))[:num_samples]

        elif strategy == "random":
            # Random sampling
            indices = np.random.choice(total_frames, num_samples, replace=False).tolist()

        elif strategy == "adaptive":
            # First, middle, last, and some random
            indices = [0, total_frames // 2, total_frames - 1]
            remaining = num_samples - 3
            if remaining > 0:
                random_indices = np.random.choice(
                    [i for i in range(total_frames) if i not in indices],
                    min(remaining, total_frames - 3),
                    replace=False
                )
                indices.extend(random_indices.tolist())

        else:
            # Default to uniform
            step = max(1, total_frames // num_samples)
            indices = list(range(0, total_frames, step))[:num_samples]

        return sorted(indices)

    def _aggregate_results(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Aggregate multiple frame analysis results

        Args:
            results: List of individual frame analysis results

        Returns:
            Aggregated analysis result
        """
        if not results:
            return self._get_empty_sequence_result()

        categories = [
            'face_anomalies',
            'lighting_inconsistencies',
            'texture_artifacts',
            'anatomical_issues',
            'compression_artifacts'
        ]

        # ── v4.4.1: Exclude fallback/timeout frames from aggregation ──
        # Fallback frames (score=5, fake_prob=0.5) dilute successful analysis.
        # Use only successfully analyzed frames; fall back to all only if none succeeded.
        valid_results = [r for r in results if not r.get('_fallback')]
        fallback_count = len(results) - len(valid_results)
        if not valid_results:
            valid_results = results  # all failed — use fallback as last resort
        if fallback_count > 0:
            logger.info(f"Aggregation: using {len(valid_results)} valid frames "
                        f"(excluded {fallback_count} fallback frames)")

        aggregated = {}
        for category in categories:
            scores = [r.get(category, {}).get('score', 5) for r in valid_results]
            avg_score = np.mean(scores)

            descriptions = [
                r.get(category, {}).get('description', '')
                for r in valid_results
                if r.get(category, {}).get('description')
            ]
            unique_descriptions = list(set(descriptions))[:3]

            aggregated[category] = {
                'score': float(avg_score),
                'description': '; '.join(unique_descriptions) if unique_descriptions else 'No anomalies detected',
                'min_score': float(np.min(scores)),
                'max_score': float(np.max(scores))
            }

        overall_suspicions = [r.get('overall_suspicion', 5) for r in valid_results]
        aggregated['overall_suspicion'] = float(np.mean(overall_suspicions))

        category_scores = [aggregated[cat]['score'] for cat in categories]
        max_cat_score = max(category_scores) if category_scores else 0
        avg_cat_score = float(np.mean(category_scores)) if category_scores else 0

        # ── v4.4.1: Uniform score detection — log warning but preserve raw values ──
        # Sigmoid dampening removed: uniform extreme scores from VLM are a confidence
        # signal (model is certain), not noise to be suppressed.
        score_std = float(np.std(category_scores)) if len(category_scores) > 1 else 0
        is_uniform = score_std < 0.5
        if is_uniform and category_scores:
            logger.warning(f"Uniform VLM scores (std={score_std:.2f}, avg={avg_cat_score:.1f}) "
                          f"— preserving raw values")

        effective_max = max_cat_score
        effective_avg = avg_cat_score

        # ── v4.4.1: 80/20 weighting — preserve strong FAKE signals ──
        # Changed from 60/40 to 80/20: a single high-scoring category (e.g. face_anomalies=8)
        # should dominate the probability rather than being averaged down.
        computed_fake_prob = (0.7 * effective_max + 0.3 * effective_avg) / 10.0
        aggregated['fake_probability'] = float(np.clip(computed_fake_prob, 0.0, 1.0))
        aggregated['_score_uniformity'] = float(score_std)
        aggregated['_fallback_excluded'] = fallback_count

        # Confidence: penalize when scores are uniform (VLM not discriminating)
        if is_uniform:
            aggregated['confidence'] = float(np.clip(0.3 - score_std, 0.1, 0.3))
            logger.info(f"Low confidence due to uniform scores: {aggregated['confidence']:.2f}")
        else:
            aggregated['confidence'] = float(np.clip(1.0 - score_std / 5.0, 0.0, 1.0))

        # Generate summary
        high_risk_categories = [
            cat for cat in categories
            if aggregated[cat]['score'] > 7
        ]

        if high_risk_categories:
            aggregated['summary'] = f"High suspicion detected in: {', '.join(high_risk_categories)}"
        elif aggregated['overall_suspicion'] > 5:
            aggregated['summary'] = "Moderate suspicion of manipulation detected"
        else:
            aggregated['summary'] = "No significant manipulation detected"

        return aggregated

    def _get_empty_sequence_result(self) -> Dict[str, Any]:
        """Get empty result when all frame analyses fail.

        Returns a result marked as 'unanalyzed' with fake_probability=0.5
        and confidence=0.0 so the fusion layer knows this modality produced
        no usable signal and can handle it accordingly (e.g., skip or lower weight).
        """
        return {
            'status': 'FAILED',
            'face_anomalies': {'score': 5, 'description': 'No analysis performed'},
            'lighting_inconsistencies': {'score': 5, 'description': 'No analysis performed'},
            'texture_artifacts': {'score': 5, 'description': 'No analysis performed'},
            'anatomical_issues': {'score': 5, 'description': 'No analysis performed'},
            'compression_artifacts': {'score': 5, 'description': 'No analysis performed'},
            'overall_suspicion': 5,
            'fake_probability': 0.5,
            'confidence': 0.0,
            'summary': 'No frames analyzed — all VLM analyses failed or timed out',
            'num_frames_analyzed': 0,
            '_unanalyzed': True,  # Marker: fusion should treat this as skipped
        }


# OpenCV-based fallback analyzer (when VLM is not available)
class OpenCVFallbackAnalyzer:
    """OpenCV 기반 폴백 분석기 (VLM 실패 시 사용)"""

    def __init__(self):
        """Initialize OpenCV fallback analyzer with face detector"""
        # Haar Cascade 얼굴 검출기 초기화
        try:
            cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            self.face_cascade = cv2.CascadeClassifier(cascade_path)
            if self.face_cascade.empty():
                logger.warning("Haar Cascade face detector failed to load")
                self.face_cascade = None
        except Exception as e:
            logger.warning(f"Failed to initialize face detector: {e}")
            self.face_cascade = None

    def analyze_frame(self, frame: np.ndarray) -> Dict[str, Any]:
        """Basic OpenCV-based analysis with face detection"""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Blur detection (Laplacian variance)
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        laplacian_var = laplacian.var()

        # Face detection
        has_face = False
        num_faces = 0
        if self.face_cascade is not None:
            try:
                faces = self.face_cascade.detectMultiScale(
                    gray,
                    scaleFactor=1.1,
                    minNeighbors=5,
                    minSize=(30, 30)
                )
                num_faces = len(faces)
                has_face = num_faces > 0
            except Exception as e:
                logger.debug(f"Face detection failed: {e}")

        # Edge density
        edges = cv2.Canny(gray, 100, 200)
        edge_density = np.sum(edges > 0) / edges.size

        # Color distribution
        color_std = np.std(frame, axis=(0, 1)).mean()

        # Heuristic fake probability (개선된 로직)
        # 정상 영상의 특징: 높은 선명도, 적절한 엣지 밀도, 자연스러운 색상 분포
        fake_prob = 0.5  # 기본값 (불확실)
        
        # 선명도 기반 (낮을수록 의심)
        if laplacian_var < 30:
            fake_prob += 0.25  # 매우 흐림
        elif laplacian_var < 50:
            fake_prob += 0.15  # 흐림
        elif laplacian_var > 100:
            fake_prob -= 0.15  # 매우 선명 (진짜일 가능성)
        
        # 엣지 밀도 기반
        if edge_density < 0.05:
            fake_prob += 0.15  # 엣지가 너무 적음
        elif edge_density < 0.1:
            fake_prob += 0.08
        elif edge_density > 0.2:
            fake_prob -= 0.1  # 엣지가 많음 (진짜일 가능성)
        
        # 색상 분포 기반
        if color_std < 15:
            fake_prob += 0.1  # 색상이 너무 균일
        elif color_std > 40:
            fake_prob -= 0.08  # 자연스러운 색상 분포
        
        # 얼굴 검출 기반
        if not has_face:
            fake_prob += 0.1  # 얼굴이 없으면 의심
        elif num_faces > 1:
            fake_prob += 0.05  # 여러 얼굴도 의심
        
        # 범위 제한
        fake_prob = max(0.0, min(1.0, fake_prob))

        return {
            'face_anomalies': {'score': 5, 'description': 'OpenCV fallback'},
            'lighting_inconsistencies': {'score': 5, 'description': 'OpenCV fallback'},
            'texture_artifacts': {'score': 5, 'description': 'OpenCV fallback'},
            'anatomical_issues': {'score': 5, 'description': 'OpenCV fallback'},
            'compression_artifacts': {'score': 5, 'description': 'OpenCV fallback'},
            'overall_suspicion': 5,
            'fake_probability': float(fake_prob),
            'summary': 'OpenCV fallback analysis (VLM not available)',
            'laplacian_variance': float(laplacian_var),  # UI에 필요
            'has_face': bool(has_face),                   # UI에 필요
            'num_faces': int(num_faces),
            'opencv_metrics': {
                'blur_score': float(laplacian_var),
                'laplacian_variance': float(laplacian_var),
                'edge_density': float(edge_density),
                'color_std': float(color_std),
                'has_face': bool(has_face),
                'num_faces': int(num_faces)
            }
        }
