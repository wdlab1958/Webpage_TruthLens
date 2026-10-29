"""
core/media_validator.py — Phase 0-3: 입력 검증 fail-closed

점검결과 C-03 해소: 빈 파일·깨진 파일·.exe 가 판정을 받던 fail-open 구조를 차단한다.

검증 단계 (모두 통과해야 판정 파이프라인에 진입):
  1. 크기 > 0, 상한 이하
  2. 확장자 화이트리스트
  3. 매직바이트 스니핑 → 컨테이너/코덱 종류 식별 (libmagic 의존 없음)
  4. 확장자 종류(image/video/audio) 와 매직바이트 종류 일치
  5. 디코딩 사전검사: 이미지(PIL verify+load), 영상(OpenCV 첫 프레임 + ffprobe), 오디오(soundfile/librosa/ffprobe)
  6. 최소 조건: 이미지 ≥ 64×64, 영상 ≥ 0.5초·8프레임·64×64, 오디오 ≥ 0.5초

실패 시 InvalidMediaError(code, message, detected) → API 에서는 422 로 변환하고 판정을 생성하지 않는다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, Optional, Tuple

from loguru import logger

# ─────────────────────────────────────────────────────────────────────
# Policy
# ─────────────────────────────────────────────────────────────────────
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff", ".tif"}
VIDEO_EXTS = {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac"}
ALLOWED_EXTS = IMAGE_EXTS | VIDEO_EXTS | AUDIO_EXTS

MIN_IMAGE_DIM = int(os.getenv("TRUTHLENS_MIN_IMAGE_DIM", "64"))
MIN_VIDEO_DIM = int(os.getenv("TRUTHLENS_MIN_VIDEO_DIM", "64"))
MIN_VIDEO_SECONDS = float(os.getenv("TRUTHLENS_MIN_VIDEO_SECONDS", "0.5"))
MIN_VIDEO_FRAMES = int(os.getenv("TRUTHLENS_MIN_VIDEO_FRAMES", "8"))
MIN_AUDIO_SECONDS = float(os.getenv("TRUTHLENS_MIN_AUDIO_SECONDS", "0.5"))
MAX_FILE_BYTES = int(os.getenv("UPLOAD_MAX_SIZE", str(500 * 1024 * 1024)))


class InvalidMediaError(Exception):
    """Fail-closed validation failure. Mapped to HTTP 422 by the API layer."""

    def __init__(self, code: str, message: str, detected: Optional[Dict] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detected = detected or {}

    def to_response(self) -> Dict:
        return {
            "error": "InvalidMediaError",
            "code": self.code,
            "message": self.message,
            "detected": self.detected,
            "verdict": None,
            "hint": "유효한 이미지/영상/오디오 파일만 분석할 수 있습니다. 판정은 생성되지 않았습니다.",
        }


@dataclass
class MediaInfo:
    kind: str                 # image | video | audio
    mime: str
    container: str
    size_bytes: int
    width: Optional[int] = None
    height: Optional[int] = None
    duration_sec: Optional[float] = None
    frame_count: Optional[int] = None
    fps: Optional[float] = None
    has_audio: Optional[bool] = None
    sample_rate: Optional[int] = None
    decoder: str = ""

    def as_dict(self) -> Dict:
        return asdict(self)


# ─────────────────────────────────────────────────────────────────────
# Magic-byte sniffing
# ─────────────────────────────────────────────────────────────────────
def sniff(header: bytes) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (kind, mime, container) from the first bytes of a file."""
    h = header
    if len(h) < 4:
        return None, None, None
    # Images
    if h.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg", "jpeg"
    if h.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png", "png"
    if h.startswith((b"GIF87a", b"GIF89a")):
        return "image", "image/gif", "gif"
    if h.startswith(b"BM"):
        return "image", "image/bmp", "bmp"
    if h.startswith((b"II*\x00", b"MM\x00*")):
        return "image", "image/tiff", "tiff"
    if h.startswith(b"RIFF") and len(h) >= 12:
        fourcc = h[8:12]
        if fourcc == b"WEBP":
            return "image", "image/webp", "webp"
        if fourcc == b"WAVE":
            return "audio", "audio/wav", "wav"
        if fourcc in (b"AVI ", b"AVIX"):
            return "video", "video/x-msvideo", "avi"
        return None, None, "riff"
    # ISO BMFF (mp4/mov/m4a/3gp)
    if len(h) >= 12 and h[4:8] == b"ftyp":
        brand = h[8:12]
        if brand in (b"M4A ", b"M4B "):
            return "audio", "audio/mp4", "m4a"
        if brand.startswith(b"qt"):
            return "video", "video/quicktime", "mov"
        return "video", "video/mp4", "mp4"
    # Matroska / WebM (EBML)
    if h.startswith(b"\x1aE\xdf\xa3"):
        if b"webm" in h[:64]:
            return "video", "video/webm", "webm"
        return "video", "video/x-matroska", "mkv"
    # Audio
    if h.startswith(b"ID3"):
        return "audio", "audio/mpeg", "mp3"
    if h[0] == 0xFF and (h[1] & 0xE0) == 0xE0 and (h[1] & 0x18) != 0x08 and (h[1] & 0x06) != 0:
        return "audio", "audio/mpeg", "mp3"
    if h.startswith(b"OggS"):
        return "audio", "audio/ogg", "ogg"
    if h.startswith(b"fLaC"):
        return "audio", "audio/flac", "flac"
    if h.startswith((b"\xff\xf1", b"\xff\xf9")):
        return "audio", "audio/aac", "aac"
    return None, None, None


def kind_from_extension(ext: str) -> Optional[str]:
    ext = ext.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    return None


# ─────────────────────────────────────────────────────────────────────
# Decoding pre-checks
# ─────────────────────────────────────────────────────────────────────
def _ffprobe(path: str) -> Optional[Dict]:
    exe = shutil.which("ffprobe")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
            capture_output=True, timeout=30,
        )
        if out.returncode != 0:
            return None
        return json.loads(out.stdout.decode("utf-8", "ignore") or "{}")
    except Exception:
        return None


def _check_image(path: str, info: MediaInfo) -> None:
    try:
        from PIL import Image, UnidentifiedImageError
    except Exception as e:  # pragma: no cover
        raise InvalidMediaError("DECODER_UNAVAILABLE", f"PIL unavailable: {e}")
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im.load()
            w, h = im.size
    except UnidentifiedImageError:
        raise InvalidMediaError("DECODE_FAILED", "이미지를 디코딩할 수 없습니다 (손상 또는 비표준 포맷)")
    except Exception as e:
        raise InvalidMediaError("DECODE_FAILED", f"이미지 디코딩 실패: {e}")
    info.width, info.height, info.decoder = int(w), int(h), "pil"
    if w < MIN_IMAGE_DIM or h < MIN_IMAGE_DIM:
        raise InvalidMediaError(
            "BELOW_MIN_RESOLUTION",
            f"이미지 해상도 {w}x{h} 가 최소 {MIN_IMAGE_DIM}x{MIN_IMAGE_DIM} 미만입니다",
            info.as_dict(),
        )


def _check_video(path: str, info: MediaInfo) -> None:
    width = height = None
    fps = None
    frame_count = None
    duration = None
    has_audio = None

    probe = _ffprobe(path)
    if probe:
        streams = probe.get("streams", [])
        vstreams = [s for s in streams if s.get("codec_type") == "video"]
        astreams = [s for s in streams if s.get("codec_type") == "audio"]
        has_audio = bool(astreams)
        if vstreams:
            v = vstreams[0]
            width, height = v.get("width"), v.get("height")
            try:
                num, den = (v.get("avg_frame_rate") or "0/1").split("/")
                fps = float(num) / float(den) if float(den) else None
            except Exception:
                fps = None
            if v.get("nb_frames", "").isdigit():
                frame_count = int(v["nb_frames"])
        try:
            duration = float(probe.get("format", {}).get("duration"))
        except Exception:
            duration = None
        if not vstreams:
            raise InvalidMediaError("NO_VIDEO_STREAM", "영상 스트림이 없습니다", info.as_dict())

    # OpenCV decode of first frame (actual decode, not just header)
    try:
        import cv2
        cap = cv2.VideoCapture(path)
        ok, frame = cap.read()
        if ok and frame is not None:
            height = height or int(frame.shape[0])
            width = width or int(frame.shape[1])
            fps = fps or float(cap.get(cv2.CAP_PROP_FPS) or 0) or None
            frame_count = frame_count or int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) or None
        cap.release()
        if not ok or frame is None:
            raise InvalidMediaError("DECODE_FAILED", "영상의 첫 프레임을 디코딩할 수 없습니다", info.as_dict())
        info.decoder = "opencv" + ("+ffprobe" if probe else "")
    except InvalidMediaError:
        raise
    except Exception as e:
        if not probe:
            raise InvalidMediaError("DECODE_FAILED", f"영상 디코딩 실패: {e}", info.as_dict())
        info.decoder = "ffprobe"

    if duration is None and fps and frame_count:
        duration = frame_count / fps
    if frame_count is None and fps and duration:
        frame_count = int(duration * fps)

    info.width, info.height = width, height
    info.fps, info.frame_count, info.duration_sec, info.has_audio = fps, frame_count, duration, has_audio

    if width and height and (width < MIN_VIDEO_DIM or height < MIN_VIDEO_DIM):
        raise InvalidMediaError("BELOW_MIN_RESOLUTION",
                                f"영상 해상도 {width}x{height} 가 최소 {MIN_VIDEO_DIM}px 미만입니다", info.as_dict())
    if duration is not None and duration < MIN_VIDEO_SECONDS:
        raise InvalidMediaError("BELOW_MIN_DURATION",
                                f"영상 길이 {duration:.2f}s 가 최소 {MIN_VIDEO_SECONDS}s 미만입니다", info.as_dict())
    if frame_count is not None and frame_count < MIN_VIDEO_FRAMES:
        raise InvalidMediaError("BELOW_MIN_FRAMES",
                                f"영상 프레임 수 {frame_count} 가 최소 {MIN_VIDEO_FRAMES} 미만입니다", info.as_dict())


def _check_audio(path: str, info: MediaInfo) -> None:
    duration = None
    sr = None
    try:
        import soundfile as sf
        with sf.SoundFile(path) as f:
            sr = int(f.samplerate)
            duration = float(len(f)) / sr if sr else None
        info.decoder = "soundfile"
    except Exception:
        probe = _ffprobe(path)
        if probe:
            astreams = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
            if not astreams:
                raise InvalidMediaError("NO_AUDIO_STREAM", "오디오 스트림이 없습니다", info.as_dict())
            try:
                duration = float(probe.get("format", {}).get("duration"))
            except Exception:
                duration = None
            try:
                sr = int(astreams[0].get("sample_rate"))
            except Exception:
                sr = None
            info.decoder = "ffprobe"
        else:
            try:
                import librosa
                duration = float(librosa.get_duration(path=path))
                info.decoder = "librosa"
            except Exception as e:
                raise InvalidMediaError("DECODE_FAILED", f"오디오 디코딩 실패: {e}", info.as_dict())
    info.duration_sec, info.sample_rate = duration, sr
    if duration is not None and duration < MIN_AUDIO_SECONDS:
        raise InvalidMediaError("BELOW_MIN_DURATION",
                                f"오디오 길이 {duration:.2f}s 가 최소 {MIN_AUDIO_SECONDS}s 미만입니다", info.as_dict())


# ─────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────
def validate_media_file(path: str, declared_name: Optional[str] = None,
                        declared_mime: Optional[str] = None) -> MediaInfo:
    """Validate a media file on disk. Raises InvalidMediaError (fail-closed)."""
    p = Path(path)
    if not p.exists() or not p.is_file():
        raise InvalidMediaError("FILE_NOT_FOUND", f"파일이 존재하지 않습니다: {p.name}")

    size = p.stat().st_size
    if size == 0:
        raise InvalidMediaError("EMPTY_FILE", "빈 파일(0 바이트)은 분석할 수 없습니다", {"size_bytes": 0})
    if size > MAX_FILE_BYTES:
        raise InvalidMediaError("FILE_TOO_LARGE",
                                f"파일 크기 {size} 바이트가 상한 {MAX_FILE_BYTES} 을 초과합니다",
                                {"size_bytes": size})

    name = declared_name or p.name
    ext = Path(name).suffix.lower() or p.suffix.lower()
    ext_kind = kind_from_extension(ext)
    if ext_kind is None:
        raise InvalidMediaError("EXTENSION_NOT_ALLOWED",
                                f"허용되지 않은 확장자: {ext or '(없음)'}",
                                {"extension": ext, "size_bytes": size})

    with open(p, "rb") as f:
        header = f.read(64)
    kind, mime, container = sniff(header)
    if kind is None:
        raise InvalidMediaError("UNRECOGNIZED_SIGNATURE",
                                "파일 시그니처(매직바이트)를 인식할 수 없습니다 — 손상되었거나 미디어 파일이 아닙니다",
                                {"extension": ext, "header_hex": header[:16].hex(), "size_bytes": size})
    if kind != ext_kind:
        raise InvalidMediaError("EXTENSION_CONTENT_MISMATCH",
                                f"확장자({ext}, {ext_kind}) 와 실제 콘텐츠({mime}, {kind}) 가 일치하지 않습니다",
                                {"extension": ext, "detected_mime": mime, "size_bytes": size})
    if declared_mime and declared_mime not in ("", "application/octet-stream"):
        dk = declared_mime.split("/")[0]
        if dk in ("image", "video", "audio") and dk != kind:
            logger.warning(f"Declared MIME {declared_mime} disagrees with sniffed {mime} for {name}")

    info = MediaInfo(kind=kind, mime=mime, container=container or "", size_bytes=size)
    if kind == "image":
        _check_image(str(p), info)
    elif kind == "video":
        _check_video(str(p), info)
    else:
        _check_audio(str(p), info)
    logger.info(f"Media validated: {name} → {info.kind}/{info.container} "
                f"{info.width or ''}x{info.height or ''} dur={info.duration_sec} frames={info.frame_count}")
    return info
