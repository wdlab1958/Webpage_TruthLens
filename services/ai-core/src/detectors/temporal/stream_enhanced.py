"""
Enhanced Stream Detector for TruthLens Rev2.0.

Improvements over v2.2:
1. RTSP auto-reconnection with exponential backoff (max 3 retries)
2. WebSocket broadcast for real-time detection results
3. Session management (max 10 concurrent, 30min timeout)
4. Result buffering via Redis (60s TTL for reconnection)
"""

import asyncio
import time
import uuid
from collections import deque
from datetime import datetime, timedelta
from typing import Dict, Optional, Callable, Any
from dataclasses import dataclass, field
from loguru import logger

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False


@dataclass
class StreamSession:
    """Active streaming session."""
    session_id: str
    source_url: str
    started_at: datetime
    last_activity: datetime
    frame_count: int = 0
    detection_count: int = 0
    status: str = "active"  # active, reconnecting, stopped, expired
    reconnect_attempts: int = 0


class EnhancedStreamDetector:
    """Real-time streaming detection with auto-reconnection and session management."""

    MAX_CONCURRENT_SESSIONS = 10
    SESSION_TIMEOUT_MINUTES = 30
    MAX_RECONNECT_ATTEMPTS = 3
    BUFFER_MAX_FRAMES = 300  # ~10 seconds at 30fps

    def __init__(self):
        self._sessions: Dict[str, StreamSession] = {}
        self._frame_buffers: Dict[str, deque] = {}
        self._stop_events: Dict[str, asyncio.Event] = {}

    async def start_session(self, source_url: str, callback: Optional[Callable] = None) -> str:
        """
        Start a new streaming detection session.

        Args:
            source_url: RTSP/HTTP stream URL or device index
            callback: Async callback for detection results

        Returns:
            session_id
        """
        # Check concurrent session limit
        active = sum(1 for s in self._sessions.values() if s.status == "active")
        if active >= self.MAX_CONCURRENT_SESSIONS:
            raise RuntimeError(f"Maximum concurrent sessions ({self.MAX_CONCURRENT_SESSIONS}) reached")

        session_id = str(uuid.uuid4())[:8]
        session = StreamSession(
            session_id=session_id,
            source_url=source_url,
            started_at=datetime.utcnow(),
            last_activity=datetime.utcnow(),
        )
        self._sessions[session_id] = session
        self._frame_buffers[session_id] = deque(maxlen=self.BUFFER_MAX_FRAMES)
        self._stop_events[session_id] = asyncio.Event()

        # Start processing in background
        asyncio.create_task(self._process_stream(session_id, source_url, callback))

        logger.info(f"Stream session started: {session_id} → {source_url}")
        return session_id

    async def stop_session(self, session_id: str):
        """Stop a streaming session."""
        if session_id in self._stop_events:
            self._stop_events[session_id].set()
        if session_id in self._sessions:
            self._sessions[session_id].status = "stopped"
        logger.info(f"Stream session stopped: {session_id}")

    def get_session_info(self, session_id: str) -> Optional[Dict]:
        """Get session status information."""
        session = self._sessions.get(session_id)
        if not session:
            return None
        return {
            "session_id": session.session_id,
            "source_url": session.source_url,
            "status": session.status,
            "frame_count": session.frame_count,
            "detection_count": session.detection_count,
            "started_at": session.started_at.isoformat(),
            "uptime_seconds": (datetime.utcnow() - session.started_at).total_seconds(),
        }

    def list_sessions(self) -> list:
        """List all active sessions."""
        return [self.get_session_info(sid) for sid in self._sessions]

    async def _process_stream(self, session_id: str, source_url: str,
                               callback: Optional[Callable]):
        """Main stream processing loop with auto-reconnection."""
        if not CV2_AVAILABLE:
            logger.error("OpenCV not available for stream processing")
            return

        session = self._sessions[session_id]
        stop_event = self._stop_events[session_id]

        while not stop_event.is_set():
            cap = None
            try:
                cap = cv2.VideoCapture(source_url)
                if not cap.isOpened():
                    raise ConnectionError(f"Cannot open stream: {source_url}")

                session.status = "active"
                session.reconnect_attempts = 0
                logger.info(f"Stream connected: {session_id}")

                fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
                frame_interval = 1.0 / fps
                analysis_interval = 5  # Analyze every 5 frames

                while not stop_event.is_set():
                    ret, frame = cap.read()
                    if not ret:
                        raise ConnectionError("Stream read failed")

                    session.frame_count += 1
                    session.last_activity = datetime.utcnow()

                    # Buffer frame
                    buffer = self._frame_buffers[session_id]
                    buffer.append(frame)

                    # Periodic analysis
                    if session.frame_count % analysis_interval == 0 and len(buffer) >= 30:
                        detection = await self._analyze_buffer(session_id, list(buffer)[-30:])
                        if detection:
                            session.detection_count += 1
                            # Callback
                            if callback:
                                await callback(session_id, detection)
                            # Cache in Redis
                            await self._cache_result(session_id, detection)

                    # Check session timeout
                    elapsed = (datetime.utcnow() - session.started_at).total_seconds()
                    if elapsed > self.SESSION_TIMEOUT_MINUTES * 60:
                        logger.info(f"Session {session_id} timed out")
                        session.status = "expired"
                        break

                    await asyncio.sleep(frame_interval)

            except ConnectionError as e:
                logger.warning(f"Stream connection lost: {session_id} - {e}")
                session.reconnect_attempts += 1

                if session.reconnect_attempts > self.MAX_RECONNECT_ATTEMPTS:
                    logger.error(f"Max reconnect attempts reached for {session_id}")
                    session.status = "stopped"
                    break

                # Exponential backoff
                session.status = "reconnecting"
                wait_time = 2 ** session.reconnect_attempts
                logger.info(f"Reconnecting {session_id} in {wait_time}s (attempt {session.reconnect_attempts})")
                await asyncio.sleep(wait_time)

            except Exception as e:
                logger.error(f"Stream error: {session_id} - {e}")
                session.status = "stopped"
                break

            finally:
                if cap:
                    cap.release()

        # Cleanup
        self._frame_buffers.pop(session_id, None)
        self._stop_events.pop(session_id, None)

    async def _analyze_buffer(self, session_id: str, frames: list) -> Optional[Dict]:
        """Analyze a buffer of frames for deepfake detection."""
        try:
            import numpy as np
            from detectors.biological.rppg_analyzer import RPPGAnalyzer
            from detectors.biological.blink_analyzer import BlinkAnalyzer

            frame_array = np.array(frames)

            rppg = RPPGAnalyzer()
            rppg_result = rppg.analyze(frame_array)

            blink = BlinkAnalyzer()
            blink_result = blink.analyze(frame_array)

            score = (rppg_result.confidence + blink_result.confidence) / 2
            verdict = "REAL" if rppg_result.is_biological and blink_result.verdict == "NATURAL" else "FAKE"

            return {
                "timestamp": datetime.utcnow().isoformat(),
                "frame_range": f"{max(0, self._sessions[session_id].frame_count - len(frames))}-{self._sessions[session_id].frame_count}",
                "verdict": verdict,
                "score": round(score, 4),
                "rppg_hr": rppg_result.heart_rate_bpm,
                "rppg_snr": rppg_result.signal_snr_db,
                "blink_rate": blink_result.blink_rate,
            }
        except Exception as e:
            logger.debug(f"Stream analysis error: {e}")
            return None

    async def _cache_result(self, session_id: str, result: Dict):
        """Cache detection result in Redis for reconnection recovery."""
        try:
            from core.redis_client import get_redis_client
            redis = await get_redis_client()
            await redis.set_stream_result(session_id, result, ttl=60)
        except Exception:
            pass
