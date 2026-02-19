"""
streaming_detector.py - Real-time Streaming Detection

Real-time streaming detection using LangGraph streaming for live video/webcam feeds.
Processes video streams in chunks with overlapping windows for continuous analysis.
"""

import asyncio
import cv2
import numpy as np
from typing import Dict, Any, Optional, AsyncGenerator, List
from pathlib import Path
from loguru import logger


class StreamingDetector:
    """Real-time streaming detection using LangGraph streaming."""

    def __init__(self, buffer_size: int = 30, overlap_ratio: float = 0.5):
        """
        Initialize streaming detector.

        Args:
            buffer_size: Number of frames per analysis chunk
            overlap_ratio: Overlap ratio between consecutive chunks (0.0-1.0)
        """
        from main import TruthLensDeepfakeDetector
        self.detector = TruthLensDeepfakeDetector()
        self.buffer_size = buffer_size
        self.overlap_ratio = overlap_ratio
        self.frame_buffer: List[np.ndarray] = []
        self._running = False
        self._chunk_count = 0
        logger.info(f"StreamingDetector initialized (buffer={buffer_size}, overlap={overlap_ratio})")

    async def process_stream(self, video_source) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Process video stream in real-time chunks.

        Args:
            video_source: Video source (file path, URL, or camera index)

        Yields:
            Detection results for each processed chunk
        """
        cap = cv2.VideoCapture(video_source)
        if not cap.isOpened():
            logger.error(f"Failed to open video source: {video_source}")
            return

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._running = True
        self._chunk_count = 0

        logger.info(f"Starting stream processing: source={video_source}, fps={fps}")

        try:
            while cap.isOpened() and self._running:
                ret, frame = cap.read()
                if not ret:
                    break

                self.frame_buffer.append(frame)

                if len(self.frame_buffer) >= self.buffer_size:
                    chunk_result = await self._analyze_chunk(
                        list(self.frame_buffer), fps
                    )
                    self._chunk_count += 1
                    chunk_result["chunk_id"] = self._chunk_count
                    chunk_result["timestamp"] = self._chunk_count * self.buffer_size / fps

                    yield chunk_result

                    # Overlap: keep tail of buffer for next chunk
                    overlap_frames = int(self.buffer_size * self.overlap_ratio)
                    self.frame_buffer = self.frame_buffer[self.buffer_size - overlap_frames:]

            # Process remaining frames in buffer
            if self.frame_buffer and self._running:
                chunk_result = await self._analyze_chunk(
                    list(self.frame_buffer), fps
                )
                self._chunk_count += 1
                chunk_result["chunk_id"] = self._chunk_count
                yield chunk_result

        finally:
            cap.release()
            self._running = False
            logger.info(f"Stream processing complete: {self._chunk_count} chunks processed")

    async def _analyze_chunk(self, frames: List[np.ndarray], fps: float) -> Dict[str, Any]:
        """
        Analyze a chunk of frames using the detection pipeline.

        Args:
            frames: List of video frames
            fps: Frames per second

        Returns:
            Detection result for this chunk
        """
        try:
            # Build lightweight state for chunk analysis
            # We run a simplified pipeline for streaming (skip heavy operations)
            from biological_signal_detector import BiologicalSignalDetector
            from vlm_analyzer import OpenCVFallbackAnalyzer

            # Visual analysis (fast mode)
            sample_indices = np.linspace(0, len(frames) - 1, min(3, len(frames)), dtype=int)
            sample_frames = [frames[i] for i in sample_indices]

            fallback_analyzer = OpenCVFallbackAnalyzer()
            opencv_results = [fallback_analyzer.analyze_frame(f) for f in sample_frames]
            avg_fake_prob = float(np.mean([r["fake_probability"] for r in opencv_results]))

            # Biological analysis (quick)
            bio_result = {"skipped": True}
            try:
                detector = BiologicalSignalDetector()
                blink_result = detector.analyze_eye_blinks(frames, fps)
                bio_fake_prob = 1.0 - blink_result.get("confidence", 0.5)
                bio_result = {"fake_probability": bio_fake_prob, "eye_blink": blink_result}
            except Exception:
                pass

            # Simple fusion
            visual_weight = 0.4
            bio_weight = 0.6
            if bio_result.get("skipped"):
                final_prob = avg_fake_prob
            else:
                final_prob = (avg_fake_prob * visual_weight +
                              bio_result["fake_probability"] * bio_weight)

            # Quick verdict
            if final_prob >= 0.65:
                verdict = "FAKE"
            elif final_prob <= 0.35:
                verdict = "REAL"
            else:
                verdict = "UNCERTAIN"

            return {
                "verdict": verdict,
                "confidence": abs(final_prob - 0.5) * 2,
                "fake_probability": final_prob,
                "frame_count": len(frames),
                "visual_fake_prob": avg_fake_prob,
                "bio_result": bio_result,
                "mode": "streaming",
            }

        except Exception as e:
            logger.error(f"Chunk analysis failed: {e}")
            return {
                "verdict": "UNCERTAIN",
                "confidence": 0.0,
                "fake_probability": 0.5,
                "frame_count": len(frames),
                "error": str(e),
                "mode": "streaming",
            }

    def stop(self):
        """Stop the streaming detection."""
        self._running = False
        logger.info("Streaming detector stopped")

    @property
    def is_running(self) -> bool:
        """Check if the streaming detector is currently running."""
        return self._running


async def stream_detection_demo(video_source=0):
    """Demo function for streaming detection."""
    detector = StreamingDetector(buffer_size=30)

    async for result in detector.process_stream(video_source):
        print(f"Chunk {result['chunk_id']}: "
              f"{result['verdict']} (conf: {result['confidence']:.2f}, "
              f"fake_prob: {result['fake_probability']:.3f})")


if __name__ == "__main__":
    asyncio.run(stream_detection_demo())
