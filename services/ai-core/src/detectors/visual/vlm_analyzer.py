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

    def _encode_frame(self, frame: np.ndarray, quality: int = 85) -> str:
        """
        Encode frame to base64 for VLM input

        Args:
            frame: Image frame in numpy array (BGR)
            quality: JPEG compression quality (0-100)

        Returns:
            Base64 encoded image string
        """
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

            # Create prompt for deepfake detection
            prompt = """Analyze this image for deepfake/AI-generated signs. Respond with JSON ONLY.

Check each category carefully. Score EACH one independently based on what you observe:
- face_anomalies: unnatural skin, asymmetry, blending edges, warping
- lighting_inconsistencies: mismatched shadows, uneven illumination, reflection errors
- texture_artifacts: blurring, smoothing, repetitive patterns, GAN fingerprints
- anatomical_issues: wrong proportions, extra/missing fingers, teeth, ear shape
- compression_artifacts: blockiness, ringing, inconsistent JPEG quality regions

Format:
{"face_anomalies":{"score":N,"description":"what you see"},"lighting_inconsistencies":{"score":N,"description":"what you see"},"texture_artifacts":{"score":N,"description":"what you see"},"anatomical_issues":{"score":N,"description":"what you see"},"compression_artifacts":{"score":N,"description":"what you see"},"overall_suspicion":N,"summary":"brief conclusion"}

Scores: integer 0-10, where 0=completely normal, 5=uncertain, 10=clearly fake.
Be specific in descriptions. Do NOT output anything after the closing }."""

            # Call VLM with timeout (120s per frame)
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
                    timeout=120
                )
            except asyncio.TimeoutError:
                logger.warning(f"VLM analysis timed out for frame {frame_idx} (120s)")
                return self._get_fallback_result(frame_idx, error="VLM timeout (120s)")

            # Parse JSON response
            response_text = response.content.strip()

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

            # Compute fake_probability from category scores (model often returns 0.0)
            cat_keys = ['face_anomalies', 'lighting_inconsistencies', 'texture_artifacts',
                        'anatomical_issues', 'compression_artifacts']
            scores = [result.get(k, {}).get('score', 0) for k in cat_keys if k in result]

            # Text-based score correction: VLMs often give low numeric scores
            # while describing clear anomalies in the description text.
            # Detect this contradiction and correct the scores upward.
            for cat_key in cat_keys:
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
                result['fake_probability'] = float(np.clip((0.6 * max_s + 0.4 * avg_s) / 10.0, 0.0, 1.0))

            logger.debug(f"Frame {frame_idx} VLM analysis: suspicion={result.get('overall_suspicion')}, "
                        f"fake_prob={result.get('fake_probability', 'N/A')}")
            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse VLM response as JSON: {e}")
            logger.debug(f"Raw response: {response_text[:500]}")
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
            'error': error
        }

    async def analyze_frame_sequence(
        self,
        frames: List[np.ndarray],
        num_samples: int = 5,
        sample_strategy: str = "uniform"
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

        # Sample frames
        sampled_indices = self._sample_frames(len(frames), num_samples, sample_strategy)
        sampled_frames = [(frames[idx], idx) for idx in sampled_indices]

        logger.info(f"Analyzing {len(sampled_frames)} frames with VLM (strategy: {sample_strategy})")

        # Parallel analysis
        tasks = [
            self.analyze_frame(frame, idx)
            for frame, idx in sampled_frames
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out exceptions
        valid_results = [
            r for r in results
            if isinstance(r, dict) and 'error' not in r
        ]

        if not valid_results:
            logger.error("All VLM analyses failed")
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

        # Calculate averages for each category
        categories = [
            'face_anomalies',
            'lighting_inconsistencies',
            'texture_artifacts',
            'anatomical_issues',
            'compression_artifacts'
        ]

        aggregated = {}
        for category in categories:
            scores = [r.get(category, {}).get('score', 5) for r in results]
            avg_score = np.mean(scores)

            # Collect unique descriptions
            descriptions = [
                r.get(category, {}).get('description', '')
                for r in results
                if r.get(category, {}).get('description')
            ]
            unique_descriptions = list(set(descriptions))[:3]  # Top 3 unique

            aggregated[category] = {
                'score': float(avg_score),
                'description': '; '.join(unique_descriptions) if unique_descriptions else 'No anomalies detected',
                'min_score': float(np.min(scores)),
                'max_score': float(np.max(scores))
            }

        # Overall metrics - compute fake_probability from category scores
        # (VLM models often return 0.0 for fake_probability by copying the template)
        overall_suspicions = [r.get('overall_suspicion', 5) for r in results]
        aggregated['overall_suspicion'] = float(np.mean(overall_suspicions))

        # Derive fake_probability from category scores (more reliable than model's self-report)
        category_scores = [aggregated[cat]['score'] for cat in categories]
        max_cat_score = max(category_scores) if category_scores else 0
        avg_cat_score = float(np.mean(category_scores)) if category_scores else 0

        # Weighted: 60% max score (catch single strong anomaly) + 40% average
        computed_fake_prob = (0.6 * max_cat_score + 0.4 * avg_cat_score) / 10.0
        aggregated['fake_probability'] = float(np.clip(computed_fake_prob, 0.0, 1.0))

        # Confidence from score consistency
        score_std = float(np.std(category_scores)) if len(category_scores) > 1 else 0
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
        """Get empty result for sequence analysis"""
        return {
            'face_anomalies': {'score': 5, 'description': 'No analysis performed'},
            'lighting_inconsistencies': {'score': 5, 'description': 'No analysis performed'},
            'texture_artifacts': {'score': 5, 'description': 'No analysis performed'},
            'anatomical_issues': {'score': 5, 'description': 'No analysis performed'},
            'compression_artifacts': {'score': 5, 'description': 'No analysis performed'},
            'overall_suspicion': 5,
            'fake_probability': 0.5,
            'confidence': 0.0,
            'summary': 'No frames analyzed',
            'num_frames_analyzed': 0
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
