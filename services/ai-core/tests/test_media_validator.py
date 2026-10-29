"""Phase 0-3: fail-closed input validation (C-03)."""
import io
import os
import sys
import tempfile

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from core.media_validator import validate_media_file, InvalidMediaError, sniff  # noqa: E402


def _tmp(name: str, data: bytes) -> str:
    d = tempfile.mkdtemp()
    p = os.path.join(d, name)
    with open(p, "wb") as f:
        f.write(data)
    return p


def _png(w=128, h=128) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(np.random.randint(0, 255, (h, w, 3), dtype=np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


def _jpeg(w=128, h=128) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(np.random.randint(0, 255, (h, w, 3), dtype=np.uint8)).save(buf, format="JPEG")
    return buf.getvalue()


def _wav(seconds=1.0, sr=16000) -> bytes:
    import soundfile as sf
    buf = io.BytesIO()
    t = np.linspace(0, seconds, int(sr * seconds), endpoint=False)
    sf.write(buf, (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), sr, format="WAV")
    return buf.getvalue()


def _mp4(seconds=1.0, fps=10, size=(96, 96)) -> bytes:
    import cv2
    d = tempfile.mkdtemp()
    p = os.path.join(d, "v.mp4")
    out = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for i in range(int(seconds * fps)):
        out.write(np.full((size[1], size[0], 3), (i * 7) % 255, dtype=np.uint8))
    out.release()
    with open(p, "rb") as f:
        return f.read()


# ── rejections (the C-03 repro set) ───────────────────────────────────
def test_empty_file_rejected():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("empty.jpg", b""))
    assert e.value.code == "EMPTY_FILE"


def test_broken_jpeg_rejected():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("broken.jpg", b"\xff\xd8\xff" + b"\x00" * 200))
    assert e.value.code == "DECODE_FAILED"


def test_exe_rejected_by_extension():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("evil.exe", b"MZ" + b"\x90" * 100))
    assert e.value.code == "EXTENSION_NOT_ALLOWED"


def test_exe_renamed_to_mp4_rejected_by_signature():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("evil.mp4", b"MZ" + b"\x90" * 100))
    assert e.value.code == "UNRECOGNIZED_SIGNATURE"


def test_png_renamed_to_mp4_rejected_as_mismatch():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("photo.mp4", _png()))
    assert e.value.code == "EXTENSION_CONTENT_MISMATCH"


def test_tiny_image_rejected():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("tiny.png", _png(16, 16)))
    assert e.value.code == "BELOW_MIN_RESOLUTION"


def test_short_audio_rejected():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("blip.wav", _wav(0.1)))
    assert e.value.code == "BELOW_MIN_DURATION"


def test_short_video_rejected():
    with pytest.raises(InvalidMediaError) as e:
        validate_media_file(_tmp("blip.mp4", _mp4(seconds=0.3)))
    assert e.value.code in ("BELOW_MIN_DURATION", "BELOW_MIN_FRAMES")


def test_error_payload_has_no_verdict():
    try:
        validate_media_file(_tmp("empty.jpg", b""))
    except InvalidMediaError as e:
        body = e.to_response()
        assert body["verdict"] is None
        assert body["error"] == "InvalidMediaError"


# ── acceptances ───────────────────────────────────────────────────────
def test_valid_png_accepted():
    info = validate_media_file(_tmp("ok.png", _png()))
    assert info.kind == "image" and info.width == 128 and info.decoder == "pil"


def test_valid_jpeg_accepted_with_octet_stream_mime():
    info = validate_media_file(_tmp("ok.jpg", _jpeg()), declared_mime="application/octet-stream")
    assert info.mime == "image/jpeg"


def test_valid_wav_accepted():
    info = validate_media_file(_tmp("ok.wav", _wav(1.5)))
    assert info.kind == "audio" and info.duration_sec and info.duration_sec >= 1.4


def test_valid_mp4_accepted():
    info = validate_media_file(_tmp("ok.mp4", _mp4(seconds=1.5)))
    assert info.kind == "video" and info.frame_count and info.frame_count >= 8


# ── sniffing table ────────────────────────────────────────────────────
@pytest.mark.parametrize("header,kind", [
    (b"\xff\xd8\xff\xe0" + b"\x00" * 8, "image"),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * 8, "image"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image"),
    (b"RIFF\x00\x00\x00\x00WAVEfmt ", "audio"),
    (b"\x00\x00\x00\x18ftypisom", "video"),
    (b"\x1aE\xdf\xa3" + b"\x00" * 8, "video"),
    (b"ID3\x03" + b"\x00" * 8, "audio"),
    (b"OggS" + b"\x00" * 8, "audio"),
    (b"MZ\x90\x00" + b"\x00" * 8, None),
    (b"", None),
])
def test_sniff(header, kind):
    assert sniff(header)[0] == kind


# ── API integration: 422 and no history entry ─────────────────────────
def test_upload_endpoints_return_422_for_invalid_media():
    from fastapi.testclient import TestClient
    from api.server import app, _analysis_history
    client = TestClient(app)
    before = len(_analysis_history)
    for name, data in [("empty.jpg", b""), ("broken.jpg", b"\xff\xd8\xff" + b"\x00" * 50),
                       ("evil.mp4", b"MZ" + b"\x90" * 50)]:
        r = client.post("/detect/async/v2?analysis_mode=standard", files={"file": (name, data, "application/octet-stream")})
        assert r.status_code == 422, f"{name}: {r.status_code} {r.text[:200]}"
        body = r.json()
        detail = body.get("detail") or body.get("message") or body
        assert (detail.get("error") if isinstance(detail, dict) else None) == "InvalidMediaError"
    r = client.post("/detect/async/v2", files={"file": ("evil.exe", b"MZ" * 40, "application/x-msdownload")})
    assert r.status_code == 422
    assert len(_analysis_history) == before, "invalid input must never create a history entry"
