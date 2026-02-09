"""
stream_detector.py - Real-time Streaming Detection

Detects deepfakes in real-time video streams (webcam, RTSP, etc.)
using sliding window approach.
"""

import asyncio
import subprocess
import threading
from collections import deque
from typing import List, Dict, Any, Optional, AsyncIterator
import numpy as np
import cv2
from loguru import logger

try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except ImportError:
    SOUNDDEVICE_AVAILABLE = False
    logger.warning("sounddevice not available - microphone audio capture disabled")


class StreamDetector:
    """실시간 스트림 탐지기"""

    def __init__(
        self,
        detector,
        window_size_frames: int = 90,
        slide_step_frames: int = 30,
        target_fps: int = 30
    ):
        """
        Initialize Stream Detector

        Args:
            detector: Base detector instance (TruthLensDeepfakeDetector)
            window_size_frames: Analysis window size (e.g., 90 frames = 3 seconds @ 30fps)
            slide_step_frames: Step size for sliding window (e.g., 30 frames = 1 second)
            target_fps: Target frame rate for processing
        """
        self.detector = detector
        self.window_size_frames = window_size_frames
        self.slide_step_frames = slide_step_frames
        self.target_fps = target_fps

        # Frame buffer (sliding window)
        self.frame_buffer = deque(maxlen=window_size_frames)

        # Audio buffer for real-time audio capture
        self.audio_sample_rate = 16000
        self.audio_buffer = deque(maxlen=self.audio_sample_rate * 5)  # 5 seconds buffer
        self.audio_capture_thread = None
        self.audio_capture_running = False

        # Statistics
        self.total_windows_analyzed = 0
        self.total_frames_processed = 0

        logger.info(
            f"Stream Detector initialized: window={window_size_frames} frames, "
            f"slide={slide_step_frames} frames"
        )

    async def process_stream(
        self,
        stream_source: str,
        max_duration: Optional[float] = None,
        enable_vlm: bool = False,  # Disabled by default for real-time performance
        enable_av_sync: bool = True
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Process video stream with sliding window detection

        Args:
            stream_source: Stream source (webcam index, RTSP URL, file path)
            max_duration: Maximum duration in seconds (None = unlimited)
            enable_vlm: Enable VLM analysis (slower but more accurate)
            enable_av_sync: Enable A/V sync analysis

        Yields:
            Detection results for each window
        """
        # Open video stream
        if stream_source.lower() == "webcam":
            stream_source = 0  # Default webcam

        cap = cv2.VideoCapture(stream_source)

        if not cap.isOpened():
            logger.error(f"Failed to open stream: {stream_source}")
            raise RuntimeError(f"Cannot open stream: {stream_source}")

        # Get stream properties
        fps = cap.get(cv2.CAP_PROP_FPS) or self.target_fps
        logger.info(f"Stream opened: {stream_source} @ {fps} FPS")

        frame_count = 0
        start_time = asyncio.get_event_loop().time()

        try:
            while True:
                # Check duration limit
                if max_duration:
                    elapsed = asyncio.get_event_loop().time() - start_time
                    if elapsed >= max_duration:
                        logger.info(f"Reached max duration: {max_duration}s")
                        break

                # Read frame
                ret, frame = cap.read()

                if not ret:
                    logger.info("End of stream reached")
                    break

                # Add to buffer
                self.frame_buffer.append(frame)
                frame_count += 1
                self.total_frames_processed += 1

                # Process window when buffer is full and it's time to slide
                if (len(self.frame_buffer) == self.window_size_frames and
                    frame_count % self.slide_step_frames == 0):

                    # Analyze current window
                    result = await self._analyze_window(
                        list(self.frame_buffer),
                        fps,
                        enable_vlm=enable_vlm,
                        enable_av_sync=enable_av_sync
                    )

                    # Add metadata
                    result['window_id'] = self.total_windows_analyzed
                    result['frame_range'] = (
                        frame_count - self.window_size_frames,
                        frame_count
                    )
                    result['timestamp'] = asyncio.get_event_loop().time() - start_time

                    self.total_windows_analyzed += 1

                    yield result

                # Allow other tasks to run
                await asyncio.sleep(0)

        finally:
            cap.release()
            logger.info(
                f"Stream processing complete: {self.total_frames_processed} frames, "
                f"{self.total_windows_analyzed} windows analyzed"
            )

    async def _analyze_window(
        self,
        frames: List[np.ndarray],
        fps: float,
        enable_vlm: bool = False,
        enable_av_sync: bool = True
    ) -> Dict[str, Any]:
        """
        Analyze a single window of frames

        Args:
            frames: List of frames in window
            fps: Frame rate
            enable_vlm: Enable VLM analysis
            enable_av_sync: Enable A/V sync analysis

        Returns:
            Detection result for the window
        """
        try:
            # For streaming, we don't have separate audio file
            # So we disable audio-based analysis for now
            # TODO: Implement real-time audio extraction

            # Run lightweight detection (no full audio analysis)
            result = await self.detector.detect_frames_only(
                frames=frames,
                fps=fps,
                enable_vlm=enable_vlm,
                enable_av_sync=False  # No audio in frame-only mode
            )

            return result

        except Exception as e:
            logger.error(f"Window analysis failed: {e}")
            return {
                'verdict': 'UNCERTAIN',
                'confidence': 0.0,
                'error': str(e)
            }

    def get_statistics(self) -> Dict[str, Any]:
        """Get streaming statistics"""
        return {
            'total_frames_processed': self.total_frames_processed,
            'total_windows_analyzed': self.total_windows_analyzed,
            'buffer_size': len(self.frame_buffer),
            'audio_buffer_size': len(self.audio_buffer),
            'window_size': self.window_size_frames,
            'slide_step': self.slide_step_frames
        }

    def start_microphone_capture(self, device_index: Optional[int] = None):
        """
        Start capturing audio from microphone (for webcam use)

        Args:
            device_index: Audio device index (None = default)
        """
        if not SOUNDDEVICE_AVAILABLE:
            logger.warning("sounddevice not available - cannot capture microphone audio")
            return

        if self.audio_capture_running:
            logger.warning("Audio capture already running")
            return

        def audio_callback(indata, frames, time, status):
            if status:
                logger.warning(f"Audio capture status: {status}")
            # Add samples to buffer (mono, flatten if stereo)
            samples = indata[:, 0] if len(indata.shape) > 1 else indata
            for sample in samples:
                self.audio_buffer.append(sample)

        try:
            self.audio_capture_running = True
            self.audio_stream = sd.InputStream(
                samplerate=self.audio_sample_rate,
                channels=1,
                dtype='float32',
                device=device_index,
                callback=audio_callback
            )
            self.audio_stream.start()
            logger.info(f"Microphone audio capture started (sample rate: {self.audio_sample_rate}Hz)")
        except Exception as e:
            logger.error(f"Failed to start microphone capture: {e}")
            self.audio_capture_running = False

    def stop_microphone_capture(self):
        """Stop microphone audio capture"""
        if hasattr(self, 'audio_stream') and self.audio_stream:
            try:
                self.audio_stream.stop()
                self.audio_stream.close()
                logger.info("Microphone audio capture stopped")
            except Exception as e:
                logger.error(f"Error stopping microphone capture: {e}")
        self.audio_capture_running = False

    def extract_stream_audio(
        self,
        stream_source: str,
        duration_seconds: float = 5.0
    ) -> Optional[np.ndarray]:
        """
        Extract audio from RTSP/file stream using ffmpeg

        Args:
            stream_source: Stream URL or file path
            duration_seconds: Duration of audio to extract

        Returns:
            Audio samples as numpy array, or None if failed
        """
        try:
            cmd = [
                'ffmpeg',
                '-i', str(stream_source),
                '-t', str(duration_seconds),
                '-vn',  # No video
                '-acodec', 'pcm_s16le',
                '-ar', str(self.audio_sample_rate),
                '-ac', '1',  # Mono
                '-f', 's16le',
                '-loglevel', 'error',
                '-'  # Output to stdout
            ]

            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )

            audio_data, stderr = process.communicate(timeout=duration_seconds + 5)

            if process.returncode != 0:
                logger.warning(f"ffmpeg audio extraction failed: {stderr.decode()}")
                return None

            # Convert bytes to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32)
            audio_array /= 32768.0  # Normalize to [-1, 1]

            logger.debug(f"Extracted {len(audio_array)} audio samples from stream")
            return audio_array

        except subprocess.TimeoutExpired:
            logger.warning("Audio extraction timed out")
            process.kill()
            return None
        except FileNotFoundError:
            logger.warning("ffmpeg not found - audio extraction disabled")
            return None
        except Exception as e:
            logger.error(f"Audio extraction failed: {e}")
            return None

    def get_audio_buffer(self) -> Optional[np.ndarray]:
        """
        Get current audio buffer contents

        Returns:
            Audio samples as numpy array, or None if buffer is empty
        """
        if not self.audio_buffer:
            return None
        return np.array(list(self.audio_buffer), dtype=np.float32)


class WebcamDetector:
    """웹캠 전용 간편 탐지기"""

    def __init__(self, detector, camera_index: int = 0):
        """
        Initialize Webcam Detector

        Args:
            detector: Base detector instance
            camera_index: Webcam device index (0 = default)
        """
        self.detector = detector
        self.camera_index = camera_index
        self.stream_detector = StreamDetector(
            detector=detector,
            window_size_frames=90,  # 3 seconds @ 30 FPS
            slide_step_frames=30     # 1 second overlap
        )

    async def start_detection(
        self,
        duration: Optional[float] = None,
        callback: Optional[callable] = None
    ):
        """
        Start webcam detection

        Args:
            duration: Detection duration in seconds (None = unlimited)
            callback: Callback function for each detection result
        """
        logger.info(f"Starting webcam detection on camera {self.camera_index}")

        async for result in self.stream_detector.process_stream(
            stream_source=self.camera_index,
            max_duration=duration,
            enable_vlm=False,  # Fast mode for webcam
            enable_av_sync=False  # No audio from webcam
        ):
            # Call callback if provided
            if callback:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(result)
                    else:
                        callback(result)
                except Exception as e:
                    logger.error(f"Callback error: {e}")

            # Log result
            logger.info(
                f"Webcam detection window {result['window_id']}: "
                f"verdict={result.get('verdict')}, "
                f"confidence={result.get('confidence', 0):.2%}"
            )


class RTSPDetector:
    """RTSP 스트림 탐지기"""

    def __init__(self, detector):
        """
        Initialize RTSP Detector

        Args:
            detector: Base detector instance
        """
        self.detector = detector
        self.stream_detector = StreamDetector(
            detector=detector,
            window_size_frames=60,   # 2 seconds @ 30 FPS (shorter for RTSP)
            slide_step_frames=30     # 1 second overlap
        )

    async def monitor_rtsp_stream(
        self,
        rtsp_url: str,
        alert_threshold: float = 0.7,
        alert_callback: Optional[callable] = None
    ):
        """
        Monitor RTSP stream and alert on deepfakes

        Args:
            rtsp_url: RTSP stream URL
            alert_threshold: Fake probability threshold for alerts
            alert_callback: Callback function when alert is triggered
        """
        logger.info(f"Monitoring RTSP stream: {rtsp_url}")

        async for result in self.stream_detector.process_stream(
            stream_source=rtsp_url,
            enable_vlm=False,
            enable_av_sync=False
        ):
            fake_prob = result.get('fusion_scores', {}).get('final', 0.5)

            # Check if alert should be triggered
            if fake_prob >= alert_threshold:
                logger.warning(
                    f"ALERT: Potential deepfake detected! "
                    f"Window {result['window_id']}, Probability: {fake_prob:.2%}"
                )

                # Call alert callback
                if alert_callback:
                    try:
                        if asyncio.iscoroutinefunction(alert_callback):
                            await alert_callback(result)
                        else:
                            alert_callback(result)
                    except Exception as e:
                        logger.error(f"Alert callback error: {e}")


class StreamVisualizer:
    """스트림 탐지 결과 시각화"""

    @staticmethod
    def overlay_result(
        frame: np.ndarray,
        result: Dict[str, Any]
    ) -> np.ndarray:
        """
        Overlay detection result on frame

        Args:
            frame: Input frame
            result: Detection result

        Returns:
            Frame with overlay
        """
        overlay = frame.copy()

        verdict = result.get('verdict', 'UNCERTAIN')
        confidence = result.get('confidence', 0.0)

        # Color based on verdict
        if verdict == 'FAKE':
            color = (0, 0, 255)  # Red
        elif verdict == 'REAL':
            color = (0, 255, 0)  # Green
        else:
            color = (0, 255, 255)  # Yellow

        # Draw verdict box
        cv2.rectangle(overlay, (10, 10), (300, 80), (0, 0, 0), -1)
        cv2.rectangle(overlay, (10, 10), (300, 80), color, 2)

        # Draw text
        cv2.putText(
            overlay,
            f"Verdict: {verdict}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            color,
            2
        )

        cv2.putText(
            overlay,
            f"Confidence: {confidence:.1%}",
            (20, 65),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1
        )

        # Blend overlay
        alpha = 0.7
        output = cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0)

        return output

    @staticmethod
    async def display_stream(
        stream_detector: StreamDetector,
        stream_source: str,
        window_name: str = "Deepfake Detection - Real-time"
    ):
        """
        Display stream with real-time detection overlay

        Args:
            stream_detector: StreamDetector instance
            stream_source: Stream source
            window_name: OpenCV window name
        """
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

        async for result in stream_detector.process_stream(stream_source):
            # Get current frame from buffer
            if stream_detector.frame_buffer:
                current_frame = stream_detector.frame_buffer[-1]

                # Overlay result
                frame_with_overlay = StreamVisualizer.overlay_result(
                    current_frame,
                    result
                )

                # Display
                cv2.imshow(window_name, frame_with_overlay)

                # Break on 'q' key
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

        cv2.destroyAllWindows()
