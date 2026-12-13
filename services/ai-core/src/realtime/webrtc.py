"""
realtime/webrtc.py — aiortc WebRTC 수신 (Phase 6-1)

브라우저가 카메라 트랙 + 'results' 데이터채널로 offer 를 보내면 answer 를 돌려준다.
수신 프레임은 target_fps 로 샘플링해 RealtimeSession.process_frame() 에 넣고, 결과를 데이터채널로 push 한다.
송신측 RTP 타임스탬프(frame.pts × time_base)는 IAD 타이밍 신호로 쓴다(모든 프레임 기준).

ICE: 외부 STUN 을 쓰지 않는다(iceServers=[]) — 호스트 후보(LAN IP)로 직결. 사내망/동일 LAN 전용.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict, Optional, Set

from loguru import logger

from realtime.session import RealtimeSession

_pcs: Set[Any] = set()


def available() -> bool:
    try:
        import aiortc  # noqa: F401
        return True
    except ImportError:
        return False


async def handle_offer(session: RealtimeSession, sdp: str, sdp_type: str, *, target_fps: float = 5.0,
                       options: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
    from aiortc.mediastreams import MediaStreamError

    opts = dict(options or {})
    pc = RTCPeerConnection(configuration=RTCConfiguration(iceServers=[]))
    _pcs.add(pc)
    channel: Dict[str, Any] = {"dc": None}
    loop = asyncio.get_running_loop()

    @pc.on("datachannel")
    def on_dc(dc):
        channel["dc"] = dc

        @dc.on("message")
        def on_msg(msg):  # 클라이언트 → 서버 제어: 필터 변경, 챌린지 시작
            try:
                m = json.loads(msg)
            except (TypeError, ValueError):
                return
            if m.get("type") == "options":
                opts.update({k: m[k] for k in ("filter_type", "filter_intensity") if k in m})
            elif m.get("type") == "challenge":
                st = session.start_challenge(int(m.get("steps", 3)))
                dc.send(json.dumps({"type": "challenge", "state": st}, ensure_ascii=False))

    async def consume(track):
        # 수신(모든 프레임: 타이밍 측정)과 분석(target_fps, 최신 프레임만)을 분리 — 분석이 느려도 지연이 누적되지 않음
        latest: Dict[str, Any] = {"frame": None, "seq": 0, "ended": False}

        async def reader():
            while True:
                try:
                    frame = await track.recv()
                except MediaStreamError:
                    latest["ended"] = True
                    return
                if frame.pts is not None and frame.time_base:
                    session.iad.add_capture_timestamp(float(frame.pts * frame.time_base))
                latest["frame"] = frame
                latest["seq"] += 1

        rtask = asyncio.ensure_future(reader())
        interval = 1.0 / max(0.5, target_fps)
        seen = 0
        while not latest["ended"] and session.active:
            t0 = time.monotonic()
            if latest["seq"] != seen and latest["frame"] is not None:
                seen = latest["seq"]
                img = latest["frame"].to_ndarray(format="bgr24")
                try:
                    res = await loop.run_in_executor(None, lambda: session.process_frame(
                        img, filter_type=opts.get("filter_type", "none"),
                        filter_intensity=float(opts.get("filter_intensity", 0.5)),
                        want_landmarks=bool(opts.get("landmarks", True))))
                except Exception as e:  # pragma: no cover
                    logger.warning(f"webrtc frame processing failed: {e}")
                    res = None
                dc = channel["dc"]
                if res is not None and dc is not None and dc.readyState == "open":
                    res["source"] = "webrtc"
                    dc.send(json.dumps({"type": "result", "data": res}, ensure_ascii=False))
            await asyncio.sleep(max(0.0, interval - (time.monotonic() - t0)))
        rtask.cancel()
        logger.info(f"webrtc track ended (session {session.id})")

    @pc.on("track")
    def on_track(track):
        if track.kind == "video":
            asyncio.ensure_future(consume(track))

    @pc.on("connectionstatechange")
    async def on_state():
        logger.info(f"webrtc {session.id[:8]} state={pc.connectionState}")
        if pc.connectionState in ("failed", "closed"):
            await pc.close()
            _pcs.discard(pc)

    session.webrtc_pc = pc  # type: ignore[attr-defined]
    await pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type=sdp_type))
    await pc.setLocalDescription(await pc.createAnswer())
    return {"sdp": pc.localDescription.sdp, "type": pc.localDescription.type}


async def close_session_pc(session: RealtimeSession) -> None:
    pc = getattr(session, "webrtc_pc", None)
    if pc is not None:
        await pc.close()
        _pcs.discard(pc)


async def shutdown() -> None:
    await asyncio.gather(*(pc.close() for pc in list(_pcs)), return_exceptions=True)
    _pcs.clear()
