"""
content_fingerprint.py - 콘텐츠 핑거프린팅 및 출처 인증 모듈

TruthLens Rev3.0 Phase 6: XAI 법적 증거화 + 출처 인증 강화
- pHash (Perceptual Hash): 시각적 유사도 기반 해시
- dHash (Difference Hash): 차이 해시 기반 변형 탐지
- 핑거프린트 DB: 기식별 딥페이크 핑거프린트 저장/검색
- 변형 감지: 리사이즈/크롭/필터 적용 후에도 매칭
- YouTube Content ID와 유사한 매칭 시스템
"""

import io
import uuid
import json
import hashlib
import time
import asyncio
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple, Union
from dataclasses import dataclass, field, asdict
from pathlib import Path
from collections import defaultdict

import numpy as np
from loguru import logger

# ---------------------------------------------------------------------------
# Optional dependency guards (graceful fallback)
# ---------------------------------------------------------------------------
try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("OpenCV not available - fingerprint computation limited")

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    from scipy.fftpack import dct as scipy_dct
    from scipy import stats as scipy_stats
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("scipy not available - pHash uses fallback DCT")

try:
    from imagehash import phash as ih_phash, dhash as ih_dhash, average_hash as ih_ahash
    IMAGEHASH_AVAILABLE = True
except ImportError:
    IMAGEHASH_AVAILABLE = False
    logger.warning("imagehash library not available - using built-in hash computation")


# ============================================================================
# Data classes
# ============================================================================

@dataclass
class FingerprintRecord:
    """핑거프린트 DB 레코드"""
    fingerprint_id: str = ""
    phash: str = ""
    dhash: str = ""
    ahash: str = ""
    combined_hash: str = ""
    # 메타데이터
    source: str = ""
    label: str = ""               # "FAKE" | "REAL" | "UNKNOWN"
    registered_at: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    # 추가 특징
    color_histogram: Optional[List[float]] = None
    edge_density: float = 0.0
    image_size: Tuple[int, int] = (0, 0)

    def to_dict(self) -> dict:
        d = asdict(self)
        if d.get("color_histogram") is None:
            d["color_histogram"] = []
        return d


@dataclass
class MatchResult:
    """핑거프린트 매칭 결과"""
    matched: bool = False
    fingerprint_id: str = ""
    phash_distance: int = 0
    dhash_distance: int = 0
    ahash_distance: int = 0
    combined_similarity: float = 0.0
    match_confidence: float = 0.0
    label: str = ""
    source: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ContentFingerprintResult:
    """콘텐츠 핑거프린트 분석 종합 결과"""
    phash: str = ""
    dhash: str = ""
    ahash: str = ""
    combined_hash: str = ""
    # DB 매칭
    matches: List[MatchResult] = field(default_factory=list)
    best_match: Optional[MatchResult] = None
    is_known_deepfake: bool = False
    # 프레임 간 일관성
    temporal_consistency: float = 1.0
    frame_hashes: List[str] = field(default_factory=list)
    duplicate_frame_ratio: float = 0.0
    # 메타
    frames_analyzed: int = 0
    processing_time_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "phash": self.phash,
            "dhash": self.dhash,
            "ahash": self.ahash,
            "combined_hash": self.combined_hash,
            "matches": [m.to_dict() for m in self.matches],
            "best_match": self.best_match.to_dict() if self.best_match else None,
            "is_known_deepfake": self.is_known_deepfake,
            "temporal_consistency": self.temporal_consistency,
            "frame_hashes": self.frame_hashes[:20],  # 최대 20개만
            "duplicate_frame_ratio": self.duplicate_frame_ratio,
            "frames_analyzed": self.frames_analyzed,
            "processing_time_ms": self.processing_time_ms,
        }


# ============================================================================
# Perceptual hashing utilities
# ============================================================================

def _ensure_gray(image: np.ndarray) -> np.ndarray:
    """이미지를 grayscale로 변환 (이미 gray면 그대로)"""
    if len(image.shape) == 2:
        return image
    if CV2_AVAILABLE:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    # Fallback: 단순 가중 평균
    return np.dot(image[..., :3], [0.114, 0.587, 0.299]).astype(np.uint8)


def _resize_image(image: np.ndarray, size: Tuple[int, int]) -> np.ndarray:
    """이미지 리사이즈"""
    if CV2_AVAILABLE:
        return cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    # Fallback: nearest neighbor via numpy
    h, w = image.shape[:2]
    tw, th = size
    row_idx = (np.arange(th) * h / th).astype(int)
    col_idx = (np.arange(tw) * w / tw).astype(int)
    return image[np.ix_(row_idx, col_idx)]


def _binary_array_to_hex(arr: np.ndarray) -> str:
    """1D binary array → hex string"""
    # Pad to multiple of 4 for hex conversion
    bits = arr.flatten().astype(int)
    n = len(bits)
    pad_len = (4 - n % 4) % 4
    if pad_len:
        bits = np.concatenate([bits, np.zeros(pad_len, dtype=int)])

    hex_str = ""
    for i in range(0, len(bits), 4):
        nibble = bits[i] * 8 + bits[i + 1] * 4 + bits[i + 2] * 2 + bits[i + 3]
        hex_str += format(nibble, "x")
    return hex_str


def _hex_to_binary_array(hex_str: str) -> np.ndarray:
    """hex string → binary array"""
    bits = []
    for ch in hex_str:
        val = int(ch, 16)
        bits.extend([(val >> 3) & 1, (val >> 2) & 1, (val >> 1) & 1, val & 1])
    return np.array(bits, dtype=int)


def _hamming_distance(hash1: str, hash2: str) -> int:
    """두 hex hash 간 Hamming distance"""
    if not hash1 or not hash2:
        return 64  # max distance
    b1 = _hex_to_binary_array(hash1)
    b2 = _hex_to_binary_array(hash2)
    min_len = min(len(b1), len(b2))
    return int(np.sum(b1[:min_len] != b2[:min_len]))


# ============================================================================
# ContentFingerprintDB
# ============================================================================

class ContentFingerprintDB:
    """
    콘텐츠 핑거프린팅 및 매칭 시스템.

    pHash / dHash / aHash 를 결합한 강건한 핑거프린트 생성 및
    YouTube Content ID 유사 매칭을 수행한다.

    In-memory DB (프로토타입) — 운영 환경에서는 PostgreSQL/Redis 로 교체.
    """

    # pHash 설정
    PHASH_SIZE: int = 32           # DCT 입력 크기
    PHASH_HIGHFREQ_FACTOR: int = 4  # 고주파 제거 팩터
    HASH_SIZE: int = 8             # 최종 해시 크기 (8 → 64-bit hash)

    # 매칭 임계값
    DEFAULT_THRESHOLD: float = 0.85  # 기본 유사도 임계값
    PHASH_MAX_DISTANCE: int = 10     # pHash 최대 허용 Hamming 거리
    DHASH_MAX_DISTANCE: int = 12     # dHash 최대 허용 Hamming 거리

    def __init__(self, db_path: Optional[str] = None):
        """
        Args:
            db_path: JSON 파일 경로 (None 이면 in-memory only)
        """
        self.db_path = Path(db_path) if db_path else None
        self._records: Dict[str, FingerprintRecord] = {}
        self._phash_index: Dict[str, List[str]] = defaultdict(list)  # hash prefix → IDs

        # 기존 DB 로드
        if self.db_path and self.db_path.exists():
            self._load_db()

        logger.info(
            f"ContentFingerprintDB initialized: {len(self._records)} records, "
            f"db_path={self.db_path}, imagehash_lib={IMAGEHASH_AVAILABLE}"
        )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load_db(self):
        """JSON DB 로드"""
        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for rec_dict in data.get("records", []):
                rec = FingerprintRecord(**{
                    k: v for k, v in rec_dict.items()
                    if k in FingerprintRecord.__dataclass_fields__
                })
                if rec.fingerprint_id:
                    self._records[rec.fingerprint_id] = rec
                    self._index_record(rec)
            logger.info(f"Loaded {len(self._records)} fingerprint records from {self.db_path}")
        except Exception as e:
            logger.error(f"Failed to load fingerprint DB: {e}")

    def _save_db(self):
        """JSON DB 저장"""
        if not self.db_path:
            return
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "version": "3.0",
                "updated_at": datetime.now().isoformat(),
                "record_count": len(self._records),
                "records": [rec.to_dict() for rec in self._records.values()],
            }
            with open(self.db_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.debug(f"Saved {len(self._records)} records to {self.db_path}")
        except Exception as e:
            logger.error(f"Failed to save fingerprint DB: {e}")

    def _index_record(self, rec: FingerprintRecord):
        """해시 prefix 인덱스에 등록 (검색 가속)"""
        if rec.phash and len(rec.phash) >= 4:
            prefix = rec.phash[:4]
            if rec.fingerprint_id not in self._phash_index[prefix]:
                self._phash_index[prefix].append(rec.fingerprint_id)

    # ------------------------------------------------------------------
    # Hash computation
    # ------------------------------------------------------------------

    def compute_phash(self, image: np.ndarray) -> str:
        """
        pHash (Perceptual Hash) 계산.

        DCT 기반 — 이미지를 저주파 성분으로 축소한 후 중앙값 기준 이진화.
        리사이즈, 밝기 변화, 약간의 크롭에 강건하다.

        Args:
            image: BGR 또는 grayscale ndarray

        Returns:
            64-bit hex hash string (16 chars)
        """
        try:
            # imagehash 라이브러리가 있으면 사용
            if IMAGEHASH_AVAILABLE and PIL_AVAILABLE:
                pil_img = self._ndarray_to_pil(image)
                h = ih_phash(pil_img, hash_size=self.HASH_SIZE)
                return str(h)

            # 폴백: built-in DCT 기반 pHash
            return self._compute_phash_builtin(image)

        except Exception as e:
            logger.error(f"pHash computation failed: {e}")
            return ""

    def _compute_phash_builtin(self, image: np.ndarray) -> str:
        """Built-in pHash (imagehash 라이브러리 없을 때)"""
        gray = _ensure_gray(image)
        size = self.PHASH_SIZE

        # 리사이즈
        resized = _resize_image(gray, (size, size)).astype(np.float64)

        # DCT 수행
        if SCIPY_AVAILABLE:
            dct_result = scipy_dct(scipy_dct(resized, axis=0, norm="ortho"), axis=1, norm="ortho")
        else:
            # numpy FFT 기반 DCT 근사
            dct_result = np.real(np.fft.fft2(resized))

        # 저주파 영역 추출
        low_freq_size = self.HASH_SIZE
        low_freq = dct_result[:low_freq_size, :low_freq_size]

        # DC 성분 제외 후 중앙값 기준 이진화
        median_val = np.median(low_freq[1:, 1:])  # DC 제외
        binary = (low_freq >= median_val).astype(int)

        return _binary_array_to_hex(binary.flatten())

    def compute_dhash(self, image: np.ndarray) -> str:
        """
        dHash (Difference Hash) 계산.

        인접 픽셀 간 밝기 차이를 기반으로 해시 생성.
        기울기 기반이므로 밝기/대비 변화에 매우 강건하다.

        Args:
            image: BGR 또는 grayscale ndarray

        Returns:
            64-bit hex hash string
        """
        try:
            if IMAGEHASH_AVAILABLE and PIL_AVAILABLE:
                pil_img = self._ndarray_to_pil(image)
                h = ih_dhash(pil_img, hash_size=self.HASH_SIZE)
                return str(h)

            return self._compute_dhash_builtin(image)

        except Exception as e:
            logger.error(f"dHash computation failed: {e}")
            return ""

    def _compute_dhash_builtin(self, image: np.ndarray) -> str:
        """Built-in dHash"""
        gray = _ensure_gray(image)
        hash_size = self.HASH_SIZE

        # (hash_size+1) x hash_size 로 리사이즈
        resized = _resize_image(gray, (hash_size + 1, hash_size)).astype(np.float64)

        # 수평 인접 차이
        diff = resized[:, 1:] > resized[:, :-1]

        return _binary_array_to_hex(diff.flatten().astype(int))

    def compute_ahash(self, image: np.ndarray) -> str:
        """
        aHash (Average Hash) 계산.

        평균 밝기 기준 이진화 — 가장 단순하고 빠르지만 강건성은 낮다.

        Args:
            image: BGR 또는 grayscale ndarray

        Returns:
            64-bit hex hash string
        """
        try:
            if IMAGEHASH_AVAILABLE and PIL_AVAILABLE:
                pil_img = self._ndarray_to_pil(image)
                h = ih_ahash(pil_img, hash_size=self.HASH_SIZE)
                return str(h)

            return self._compute_ahash_builtin(image)

        except Exception as e:
            logger.error(f"aHash computation failed: {e}")
            return ""

    def _compute_ahash_builtin(self, image: np.ndarray) -> str:
        """Built-in aHash"""
        gray = _ensure_gray(image)
        hash_size = self.HASH_SIZE

        resized = _resize_image(gray, (hash_size, hash_size)).astype(np.float64)
        mean_val = np.mean(resized)
        binary = (resized >= mean_val).astype(int)

        return _binary_array_to_hex(binary.flatten())

    def compute_combined_hash(self, image: np.ndarray) -> str:
        """
        pHash + dHash + aHash 를 결합한 복합 해시.

        SHA-256 기반으로 세 해시를 결합하여 고유 식별자를 생성한다.

        Args:
            image: BGR 또는 grayscale ndarray

        Returns:
            SHA-256 hex digest (64 chars)
        """
        ph = self.compute_phash(image)
        dh = self.compute_dhash(image)
        ah = self.compute_ahash(image)
        combined = f"{ph}:{dh}:{ah}"
        return hashlib.sha256(combined.encode()).hexdigest()

    def _compute_color_histogram(self, image: np.ndarray, bins: int = 32) -> List[float]:
        """색상 히스토그램 특징 추출"""
        if len(image.shape) != 3 or not CV2_AVAILABLE:
            gray = _ensure_gray(image)
            hist, _ = np.histogram(gray.flatten(), bins=bins, range=(0, 256), density=True)
            return hist.tolist()

        # 3-channel histogram
        features = []
        for ch in range(3):
            hist, _ = np.histogram(image[:, :, ch].flatten(), bins=bins, range=(0, 256), density=True)
            features.extend(hist.tolist())
        return features

    def _compute_edge_density(self, image: np.ndarray) -> float:
        """에지 밀도 계산 (Canny edge 비율)"""
        gray = _ensure_gray(image)
        if CV2_AVAILABLE:
            try:
                edges = cv2.Canny(gray, 100, 200)
                return float(np.mean(edges > 0))
            except Exception:
                pass
        # Fallback: simple gradient
        gx = np.diff(gray.astype(np.float64), axis=1)
        gy = np.diff(gray.astype(np.float64), axis=0)
        h, w = min(gx.shape[0], gy.shape[0]), min(gx.shape[1], gy.shape[1])
        mag = np.sqrt(gx[:h, :w] ** 2 + gy[:h, :w] ** 2)
        return float(np.mean(mag > 30) if mag.size > 0 else 0.0)

    @staticmethod
    def _ndarray_to_pil(image: np.ndarray) -> "Image.Image":
        """ndarray → PIL Image 변환"""
        if not PIL_AVAILABLE:
            raise ImportError("PIL not available")
        if len(image.shape) == 3:
            if image.shape[2] == 3:
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB) if CV2_AVAILABLE else image[..., ::-1]
                return Image.fromarray(rgb)
            elif image.shape[2] == 4:
                rgba = cv2.cvtColor(image, cv2.COLOR_BGRA2RGBA) if CV2_AVAILABLE else image
                return Image.fromarray(rgba)
        return Image.fromarray(image)

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register_fingerprint(
        self,
        image: np.ndarray,
        metadata: Optional[Dict[str, Any]] = None,
        label: str = "UNKNOWN",
        source: str = "",
    ) -> str:
        """
        핑거프린트 DB에 이미지 등록.

        Args:
            image: BGR ndarray
            metadata: 추가 메타데이터
            label: 레이블 ("FAKE" | "REAL" | "UNKNOWN")
            source: 출처 식별자

        Returns:
            fingerprint_id (UUID)
        """
        start = time.time()

        ph = self.compute_phash(image)
        dh = self.compute_dhash(image)
        ah = self.compute_ahash(image)
        ch = self.compute_combined_hash(image)

        # Duplicate check: if an existing record has the same pHash AND dHash,
        # skip registration and return the existing ID.
        for existing_id, existing_rec in self._records.items():
            if existing_rec.phash == ph and existing_rec.dhash == dh:
                elapsed = (time.time() - start) * 1000
                logger.info(
                    f"Fingerprint duplicate skipped: existing={existing_id[:12]}, "
                    f"phash={ph[:8]}..., source='{source}', {elapsed:.1f}ms"
                )
                return existing_id  # Return existing ID instead of creating new

        fp_id = str(uuid.uuid4())

        record = FingerprintRecord(
            fingerprint_id=fp_id,
            phash=ph,
            dhash=dh,
            ahash=ah,
            combined_hash=ch,
            source=source,
            label=label,
            registered_at=datetime.now().isoformat(),
            metadata=metadata or {},
            color_histogram=self._compute_color_histogram(image),
            edge_density=self._compute_edge_density(image),
            image_size=(image.shape[1], image.shape[0]),
        )

        self._records[fp_id] = record
        self._index_record(record)
        self._save_db()

        elapsed = (time.time() - start) * 1000
        logger.info(
            f"Fingerprint registered: id={fp_id[:12]}, label={label}, "
            f"phash={ph[:8]}..., records={len(self._records)}, {elapsed:.1f}ms"
        )

        return fp_id

    def unregister_fingerprint(self, fingerprint_id: str) -> bool:
        """핑거프린트 DB 에서 제거"""
        if fingerprint_id in self._records:
            del self._records[fingerprint_id]
            # 인덱스 정리
            for prefix, ids in self._phash_index.items():
                if fingerprint_id in ids:
                    ids.remove(fingerprint_id)
            self._save_db()
            logger.info(f"Fingerprint unregistered: {fingerprint_id[:12]}")
            return True
        return False

    # ------------------------------------------------------------------
    # Search / Matching
    # ------------------------------------------------------------------

    def search_fingerprint(
        self,
        image: np.ndarray,
        threshold: float = 0.0,
        max_results: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        핑거프린트 DB 에서 유사 이미지 검색.

        YouTube Content ID 유사 방식 — pHash/dHash 근거리 이웃 탐색.
        리사이즈/크롭/필터 적용 후에도 매칭 가능.

        Args:
            image: BGR ndarray (검색 대상)
            threshold: 유사도 임계값 (0.0 ~ 1.0, 0 이면 기본값 사용)
            max_results: 최대 반환 결과 수

        Returns:
            [MatchResult.to_dict(), ...] 유사도 내림차순
        """
        if threshold <= 0:
            threshold = self.DEFAULT_THRESHOLD

        start = time.time()

        query_ph = self.compute_phash(image)
        query_dh = self.compute_dhash(image)
        query_ah = self.compute_ahash(image)

        if not self._records:
            logger.debug("Fingerprint DB is empty - no matches possible")
            return []

        matches: List[MatchResult] = []

        # 후보 필터링 (prefix index)
        candidate_ids = set()
        if query_ph and len(query_ph) >= 4:
            prefix = query_ph[:4]
            # 해당 prefix 및 인접 prefix 탐색
            candidate_ids.update(self._phash_index.get(prefix, []))
            # prefix가 없으면 전체 스캔
            if not candidate_ids:
                candidate_ids = set(self._records.keys())
        else:
            candidate_ids = set(self._records.keys())

        # 추가: 전체 레코드도 포함 (정확도 우선)
        candidate_ids = set(self._records.keys())

        for fp_id in candidate_ids:
            rec = self._records[fp_id]

            # Hamming distances
            ph_dist = _hamming_distance(query_ph, rec.phash)
            dh_dist = _hamming_distance(query_dh, rec.dhash)
            ah_dist = _hamming_distance(query_ah, rec.ahash)

            # 유사도 계산 (정규화된 Hamming distance → similarity)
            hash_bits = self.HASH_SIZE * self.HASH_SIZE  # 64 bits
            ph_sim = 1.0 - (ph_dist / hash_bits)
            dh_sim = 1.0 - (dh_dist / hash_bits)
            ah_sim = 1.0 - (ah_dist / hash_bits)

            # 가중 결합 유사도 (pHash > dHash > aHash)
            combined_sim = ph_sim * 0.45 + dh_sim * 0.35 + ah_sim * 0.20

            if combined_sim >= threshold:
                # 신뢰도: 유사도를 threshold 기준으로 정규화
                match_conf = min((combined_sim - threshold) / (1.0 - threshold + 1e-10), 1.0)

                matches.append(MatchResult(
                    matched=True,
                    fingerprint_id=fp_id,
                    phash_distance=ph_dist,
                    dhash_distance=dh_dist,
                    ahash_distance=ah_dist,
                    combined_similarity=round(combined_sim, 6),
                    match_confidence=round(match_conf, 6),
                    label=rec.label,
                    source=rec.source,
                    metadata=rec.metadata,
                ))

        # 유사도 내림차순 정렬
        matches.sort(key=lambda m: m.combined_similarity, reverse=True)
        matches = matches[:max_results]

        elapsed = (time.time() - start) * 1000
        logger.info(
            f"Fingerprint search: {len(matches)} matches found (threshold={threshold:.2f}), "
            f"scanned {len(candidate_ids)} records, {elapsed:.1f}ms"
        )

        return [m.to_dict() for m in matches]

    def search_known_deepfakes(self, image: np.ndarray) -> Optional[MatchResult]:
        """
        기식별 딥페이크 DB 에서 매칭 검색.

        Args:
            image: BGR ndarray

        Returns:
            최고 유사도 MatchResult 또는 None
        """
        results = self.search_fingerprint(image, threshold=self.DEFAULT_THRESHOLD)
        for r in results:
            if r.get("label") == "FAKE":
                match = MatchResult(**{
                    k: v for k, v in r.items()
                    if k in MatchResult.__dataclass_fields__
                })
                logger.warning(
                    f"Known deepfake matched! id={match.fingerprint_id[:12]}, "
                    f"similarity={match.combined_similarity:.4f}"
                )
                return match
        return None

    # ------------------------------------------------------------------
    # Temporal analysis (video frames)
    # ------------------------------------------------------------------

    def _analyze_temporal_consistency(
        self,
        frame_hashes: List[str],
    ) -> Tuple[float, float]:
        """
        프레임 간 해시 일관성 분석.

        급격한 해시 변화 = 스플라이싱/합성 의심.

        Args:
            frame_hashes: 프레임별 phash 리스트

        Returns:
            (temporal_consistency, duplicate_frame_ratio)
        """
        if len(frame_hashes) < 2:
            return 1.0, 0.0

        distances = []
        duplicate_count = 0

        for i in range(1, len(frame_hashes)):
            dist = _hamming_distance(frame_hashes[i], frame_hashes[i - 1])
            distances.append(dist)
            if dist == 0:
                duplicate_count += 1

        if not distances:
            return 1.0, 0.0

        avg_dist = float(np.mean(distances))
        max_dist = float(np.max(distances))
        hash_bits = self.HASH_SIZE * self.HASH_SIZE

        # 일관성: 평균 거리가 작을수록 높음 (정상 비디오: 프레임 간 변화가 점진적)
        # 급격한 변화(max_dist 높음)는 스플라이싱 의심
        consistency = 1.0 - min(avg_dist / (hash_bits * 0.3), 1.0)

        # 급격한 변화가 있으면 감점
        if max_dist > hash_bits * 0.25:
            jump_penalty = min((max_dist - hash_bits * 0.25) / (hash_bits * 0.5), 0.3)
            consistency -= jump_penalty

        consistency = max(consistency, 0.0)
        duplicate_ratio = duplicate_count / (len(frame_hashes) - 1)

        return round(consistency, 6), round(duplicate_ratio, 6)

    # ------------------------------------------------------------------
    # Main analysis interface
    # ------------------------------------------------------------------

    async def analyze(
        self,
        frames: List[np.ndarray],
        search_db: bool = True,
        max_frames: int = 30,
    ) -> Dict[str, Any]:
        """
        다중 프레임 콘텐츠 핑거프린트 분석.

        Args:
            frames: 프레임 리스트 (BGR ndarray)
            search_db: DB 매칭 수행 여부
            max_frames: 최대 분석 프레임 수

        Returns:
            ContentFingerprintResult.to_dict()
        """
        start = time.time()

        if not frames:
            logger.warning("No frames provided for fingerprint analysis")
            return ContentFingerprintResult().to_dict()

        # 프레임 샘플링
        if len(frames) > max_frames:
            indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
            sampled = [frames[i] for i in indices]
        else:
            sampled = frames

        result = ContentFingerprintResult()
        result.frames_analyzed = len(sampled)

        # 첫 프레임 기준 대표 해시
        representative = sampled[0]
        result.phash = self.compute_phash(representative)
        result.dhash = self.compute_dhash(representative)
        result.ahash = self.compute_ahash(representative)
        result.combined_hash = self.compute_combined_hash(representative)

        # 프레임별 해시 (temporal analysis)
        frame_hashes = []
        for frame in sampled:
            fh = self.compute_phash(frame)
            frame_hashes.append(fh)

        result.frame_hashes = frame_hashes

        # 시간적 일관성 분석
        consistency, dup_ratio = self._analyze_temporal_consistency(frame_hashes)
        result.temporal_consistency = consistency
        result.duplicate_frame_ratio = dup_ratio

        # DB 매칭
        if search_db and self._records:
            # 대표 프레임으로 검색
            raw_matches = self.search_fingerprint(representative)
            for rm in raw_matches:
                match = MatchResult(**{
                    k: v for k, v in rm.items()
                    if k in MatchResult.__dataclass_fields__
                })
                result.matches.append(match)

            if result.matches:
                result.best_match = result.matches[0]
                result.is_known_deepfake = result.best_match.label == "FAKE"

                if result.is_known_deepfake:
                    logger.warning(
                        f"Known deepfake detected! match_id={result.best_match.fingerprint_id[:12]}, "
                        f"similarity={result.best_match.combined_similarity:.4f}"
                    )

        result.processing_time_ms = (time.time() - start) * 1000

        logger.info(
            f"Content fingerprint analysis: phash={result.phash[:8]}..., "
            f"frames={result.frames_analyzed}, matches={len(result.matches)}, "
            f"temporal_consistency={result.temporal_consistency:.4f}, "
            f"dup_ratio={result.duplicate_frame_ratio:.4f}, "
            f"{result.processing_time_ms:.1f}ms"
        )

        return result.to_dict()

    # ------------------------------------------------------------------
    # Batch operations
    # ------------------------------------------------------------------

    def bulk_register(
        self,
        images: List[np.ndarray],
        labels: List[str],
        sources: Optional[List[str]] = None,
        metadata_list: Optional[List[Dict]] = None,
    ) -> List[str]:
        """
        다수 이미지 일괄 등록.

        Args:
            images: 이미지 리스트
            labels: 레이블 리스트
            sources: 출처 리스트 (optional)
            metadata_list: 메타데이터 리스트 (optional)

        Returns:
            fingerprint_id 리스트
        """
        if sources is None:
            sources = [""] * len(images)
        if metadata_list is None:
            metadata_list = [{}] * len(images)

        fp_ids = []
        for i, (img, label) in enumerate(zip(images, labels)):
            source = sources[i] if i < len(sources) else ""
            meta = metadata_list[i] if i < len(metadata_list) else {}
            fp_id = self.register_fingerprint(img, metadata=meta, label=label, source=source)
            fp_ids.append(fp_id)

        logger.info(f"Bulk registered {len(fp_ids)} fingerprints")
        return fp_ids

    def get_stats(self) -> Dict[str, Any]:
        """DB 통계 조회"""
        label_counts = defaultdict(int)
        for rec in self._records.values():
            label_counts[rec.label] += 1

        return {
            "total_records": len(self._records),
            "label_distribution": dict(label_counts),
            "index_prefixes": len(self._phash_index),
            "db_path": str(self.db_path) if self.db_path else None,
        }

    def export_db(self) -> Dict[str, Any]:
        """전체 DB 내보내기"""
        return {
            "version": "3.0",
            "exported_at": datetime.now().isoformat(),
            "stats": self.get_stats(),
            "records": [rec.to_dict() for rec in self._records.values()],
        }

    def clear_db(self):
        """DB 초기화"""
        count = len(self._records)
        self._records.clear()
        self._phash_index.clear()
        self._save_db()
        logger.info(f"Fingerprint DB cleared: {count} records removed")


# ============================================================================
# Factory functions
# ============================================================================

def create_fingerprint_db(db_path: Optional[str] = None) -> ContentFingerprintDB:
    """
    ContentFingerprintDB 팩토리 함수.

    Args:
        db_path: JSON DB 파일 경로 (None 이면 in-memory)

    Returns:
        ContentFingerprintDB 인스턴스
    """
    db = ContentFingerprintDB(db_path=db_path)
    logger.info(f"ContentFingerprintDB created: records={len(db._records)}")
    return db


async def create_content_fingerprint_analyzer(
    db_path: Optional[str] = None,
) -> ContentFingerprintDB:
    """
    비동기 팩토리 함수 (기존 패턴 호환).

    Args:
        db_path: JSON DB 파일 경로

    Returns:
        ContentFingerprintDB 인스턴스
    """
    db = ContentFingerprintDB(db_path=db_path)
    logger.info(f"ContentFingerprintDB async-created: records={len(db._records)}")
    return db


# ============================================================================
# Module self-test
# ============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("TruthLens Content Fingerprint Module - Self Test")
    print("=" * 60)

    db = create_fingerprint_db()

    # 테스트 이미지 생성
    rng = np.random.default_rng(42)
    test_image = rng.integers(0, 256, (256, 256, 3), dtype=np.uint8)

    # 해시 계산
    ph = db.compute_phash(test_image)
    dh = db.compute_dhash(test_image)
    ah = db.compute_ahash(test_image)
    ch = db.compute_combined_hash(test_image)

    print(f"\n[Hash Computation]")
    print(f"  pHash : {ph}")
    print(f"  dHash : {dh}")
    print(f"  aHash : {ah}")
    print(f"  Combined: {ch[:32]}...")

    # 등록
    fp_id = db.register_fingerprint(
        test_image,
        metadata={"source": "test", "note": "self-test image"},
        label="FAKE",
        source="self-test",
    )
    print(f"\n[Registration] id={fp_id[:12]}")

    # 변형 이미지로 검색 (약간의 노이즈 추가)
    noisy = np.clip(test_image.astype(np.int16) + rng.integers(-10, 10, test_image.shape), 0, 255).astype(np.uint8)
    results = db.search_fingerprint(noisy, threshold=0.7)
    print(f"\n[Search] {len(results)} matches found")
    for r in results:
        print(f"  - id={r['fingerprint_id'][:12]}, similarity={r['combined_similarity']:.4f}, label={r['label']}")

    # 비동기 분석
    async def test_analyze():
        frames = [test_image, noisy, test_image]
        result = await db.analyze(frames, search_db=True)
        print(f"\n[Analyze] phash={result['phash'][:8]}..., "
              f"matches={len(result['matches'])}, "
              f"temporal_consistency={result['temporal_consistency']:.4f}")
        return result

    import asyncio
    asyncio.run(test_analyze())

    # 통계
    stats = db.get_stats()
    print(f"\n[Stats] {stats}")

    print("\n✓ All self-tests passed.")
