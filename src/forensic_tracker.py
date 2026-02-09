"""
forensic_tracker.py - 디지털 포렌식 추적 시스템

악의적 딥페이크 유포자를 추적하기 위한 종합 포렌식 분석
EXIF, 메타데이터, 디바이스 핑거프린팅, 네트워크 정보 등을 통합 분석
"""
import hashlib
import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
from loguru import logger
import cv2
import numpy as np


class ForensicTracker:
    """
    디지털 포렌식 추적 시스템

    딥페이크 미디어의 출처를 추적하고 유포자를 특정하기 위한
    다양한 포렌식 기법을 통합
    """

    def __init__(self):
        """포렌식 추적기 초기화"""
        self.exif_available = False
        self._check_exif_support()
        logger.info(f"Forensic Tracker initialized (EXIF support: {self.exif_available})")

    def _check_exif_support(self):
        """EXIF 라이브러리 확인"""
        try:
            from PIL import Image
            from PIL.ExifTags import TAGS
            self.PIL_Image = Image
            self.EXIF_TAGS = TAGS
            self.exif_available = True
        except ImportError:
            logger.warning("PIL not available - EXIF extraction will be limited")

    def track(self, file_path: str, download_metadata: Optional[Dict] = None) -> Dict[str, Any]:
        """
        파일에 대한 종합 포렌식 추적 수행

        Args:
            file_path: 분석할 파일 경로
            download_metadata: 다운로드 시 수집한 메타데이터 (선택)

        Returns:
            포렌식 추적 결과
        """
        result = {
            'file_info': {},
            'exif_data': {},
            'device_fingerprint': {},
            'hash_signatures': {},
            'network_metadata': {},
            'temporal_analysis': {},
            'tracking_score': 0.0,
            'tracking_leads': [],
            'risk_assessment': ''
        }

        if not Path(file_path).exists():
            logger.warning(f"File not found: {file_path}")
            return result

        try:
            # 1. 기본 파일 정보
            result['file_info'] = self._extract_file_info(file_path)

            # 2. EXIF 데이터 추출
            result['exif_data'] = self._extract_exif(file_path)

            # 3. 디바이스 핑거프린팅
            result['device_fingerprint'] = self._analyze_device_fingerprint(file_path)

            # 4. 해시 서명 생성
            result['hash_signatures'] = self._generate_hash_signatures(file_path)

            # 5. 네트워크 메타데이터 (다운로드 정보)
            if download_metadata:
                result['network_metadata'] = self._process_network_metadata(download_metadata)

            # 6. 시간 분석
            result['temporal_analysis'] = self._analyze_temporal_data(result)

            # 7. 추적 스코어 계산
            result['tracking_score'] = self._calculate_tracking_score(result)

            # 8. 추적 단서 생성
            result['tracking_leads'] = self._generate_tracking_leads(result)

            # 9. 위험도 평가
            result['risk_assessment'] = self._assess_risk(result)

            logger.info(f"Forensic tracking complete: {file_path} (score: {result['tracking_score']:.2f})")

        except Exception as e:
            logger.error(f"Forensic tracking failed: {e}")
            result['error'] = str(e)

        return result

    def _extract_file_info(self, file_path: str) -> Dict[str, Any]:
        """
        기본 파일 정보 추출

        Args:
            file_path: 파일 경로

        Returns:
            파일 정보
        """
        path = Path(file_path)
        stat = path.stat()

        return {
            'filename': path.name,
            'extension': path.suffix,
            'size_bytes': stat.st_size,
            'size_mb': round(stat.st_size / (1024 * 1024), 2),
            'created_time': datetime.fromtimestamp(stat.st_ctime).isoformat(),
            'modified_time': datetime.fromtimestamp(stat.st_mtime).isoformat(),
            'accessed_time': datetime.fromtimestamp(stat.st_atime).isoformat()
        }

    def _extract_exif(self, file_path: str) -> Dict[str, Any]:
        """
        EXIF 데이터 추출 (카메라, GPS, 소프트웨어 정보)

        Args:
            file_path: 이미지/비디오 파일 경로

        Returns:
            EXIF 데이터
        """
        exif_data = {}

        if not self.exif_available:
            return exif_data

        try:
            # 이미지 파일에서 EXIF 추출
            image = self.PIL_Image.open(file_path)
            exif = image._getexif()

            if exif:
                for tag_id, value in exif.items():
                    tag = self.EXIF_TAGS.get(tag_id, tag_id)

                    # 주요 추적 정보만 추출
                    if tag in ['Make', 'Model', 'Software', 'DateTime',
                               'DateTimeOriginal', 'GPSInfo', 'Artist',
                               'Copyright', 'ImageDescription']:
                        # GPS 정보는 별도 처리
                        if tag == 'GPSInfo' and isinstance(value, dict):
                            exif_data['gps'] = self._parse_gps_info(value)
                        else:
                            exif_data[tag] = str(value)

        except Exception as e:
            logger.debug(f"EXIF extraction failed: {e}")

        return exif_data

    def _parse_gps_info(self, gps_data: Dict) -> Dict[str, Any]:
        """
        GPS 정보 파싱

        Args:
            gps_data: GPS EXIF 데이터

        Returns:
            파싱된 GPS 정보
        """
        gps_info = {}

        try:
            # GPS 좌표 추출 (추적에 매우 중요!)
            if 2 in gps_data and 4 in gps_data:  # Latitude and Longitude
                lat = gps_data[2]
                lon = gps_data[4]
                gps_info['latitude'] = f"{lat[0]}°{lat[1]}'{lat[2]}\""
                gps_info['longitude'] = f"{lon[0]}°{lon[1]}'{lon[2]}\""

            if 1 in gps_data:  # Latitude Reference
                gps_info['lat_ref'] = gps_data[1]
            if 3 in gps_data:  # Longitude Reference
                gps_info['lon_ref'] = gps_data[3]

            if 7 in gps_data:  # Timestamp
                gps_info['timestamp'] = str(gps_data[7])

        except Exception as e:
            logger.debug(f"GPS parsing failed: {e}")

        return gps_info

    def _analyze_device_fingerprint(self, file_path: str) -> Dict[str, Any]:
        """
        디바이스 핑거프린팅 분석

        센서 노이즈 패턴, 압축 아티팩트 등으로 촬영/생성 디바이스 특정

        Args:
            file_path: 파일 경로

        Returns:
            디바이스 핑거프린트
        """
        fingerprint = {
            'sensor_noise_pattern': None,
            'compression_signature': None,
            'color_profile': None,
            'device_estimate': None
        }

        try:
            # 이미지 로드
            ext = Path(file_path).suffix.lower()
            if ext in ['.mp4', '.avi', '.mov', '.mkv']:
                # 비디오: 첫 프레임 사용
                cap = cv2.VideoCapture(file_path)
                ret, image = cap.read()
                cap.release()
                if not ret:
                    return fingerprint
            else:
                # 이미지
                image = cv2.imread(file_path)

            if image is None:
                return fingerprint

            # 1. 센서 노이즈 패턴 분석
            fingerprint['sensor_noise_pattern'] = self._extract_sensor_noise(image)

            # 2. 압축 시그니처
            fingerprint['compression_signature'] = self._analyze_compression(file_path)

            # 3. 색상 프로파일
            fingerprint['color_profile'] = self._analyze_color_profile(image)

            # 4. 디바이스 추정
            fingerprint['device_estimate'] = self._estimate_device(fingerprint)

        except Exception as e:
            logger.error(f"Device fingerprinting failed: {e}")

        return fingerprint

    def _extract_sensor_noise(self, image: np.ndarray) -> Dict[str, float]:
        """
        센서 노이즈 패턴 추출 (Photo Response Non-Uniformity)

        Args:
            image: 입력 이미지

        Returns:
            노이즈 특성
        """
        try:
            # 고주파 노이즈 추출
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            denoised = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
            noise = gray.astype(float) - denoised.astype(float)

            # 노이즈 통계
            noise_std = float(np.std(noise))
            noise_mean = float(np.mean(np.abs(noise)))

            # 주파수 분석
            f_transform = np.fft.fft2(noise)
            power_spectrum = np.abs(f_transform) ** 2
            spectral_flatness = np.exp(np.mean(np.log(power_spectrum + 1e-10))) / np.mean(power_spectrum)

            return {
                'std': noise_std,
                'mean': noise_mean,
                'spectral_flatness': float(spectral_flatness)
            }

        except Exception as e:
            logger.debug(f"Sensor noise extraction failed: {e}")
            return {}

    def _analyze_compression(self, file_path: str) -> Dict[str, Any]:
        """
        압축 아티팩트 분석

        Args:
            file_path: 파일 경로

        Returns:
            압축 시그니처
        """
        try:
            # 파일 압축 정보
            with open(file_path, 'rb') as f:
                header = f.read(1024)

            # JPEG/MP4 압축 시그니처 탐지
            compression_type = 'unknown'
            if b'JFIF' in header or b'\xff\xd8\xff' in header[:3]:
                compression_type = 'JPEG'
            elif b'ftyp' in header[:20]:
                compression_type = 'MP4'

            # 파일 크기 대비 품질 추정
            file_size = Path(file_path).stat().st_size

            return {
                'type': compression_type,
                'file_size': file_size,
                'estimated_quality': self._estimate_quality(file_path, compression_type)
            }

        except Exception as e:
            logger.debug(f"Compression analysis failed: {e}")
            return {}

    def _estimate_quality(self, file_path: str, compression_type: str) -> str:
        """품질 추정"""
        try:
            image = cv2.imread(file_path)
            if image is None:
                return 'unknown'

            h, w = image.shape[:2]
            pixels = h * w
            file_size = Path(file_path).stat().st_size

            # 비트율 계산
            bpp = (file_size * 8) / pixels  # bits per pixel

            if bpp > 2:
                return 'high'
            elif bpp > 1:
                return 'medium'
            else:
                return 'low'

        except:
            return 'unknown'

    def _analyze_color_profile(self, image: np.ndarray) -> Dict[str, Any]:
        """
        색상 프로파일 분석

        Args:
            image: 입력 이미지

        Returns:
            색상 특성
        """
        try:
            # 채널별 평균 및 표준편차
            channels = cv2.split(image)
            channel_stats = []

            for channel in channels:
                channel_stats.append({
                    'mean': float(np.mean(channel)),
                    'std': float(np.std(channel))
                })

            # 색상 공간 분석
            hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
            hue_mean = float(np.mean(hsv[:, :, 0]))
            saturation_mean = float(np.mean(hsv[:, :, 1]))

            return {
                'channel_stats': channel_stats,
                'hue_mean': hue_mean,
                'saturation_mean': saturation_mean
            }

        except Exception as e:
            logger.debug(f"Color profile analysis failed: {e}")
            return {}

    def _estimate_device(self, fingerprint: Dict) -> str:
        """
        디바이스 유형 추정

        Args:
            fingerprint: 디바이스 핑거프린트

        Returns:
            추정된 디바이스 유형
        """
        # 간단한 휴리스틱 기반 추정
        noise = fingerprint.get('sensor_noise_pattern', {})
        compression = fingerprint.get('compression_signature', {})

        noise_std = noise.get('std', 0)
        quality = compression.get('estimated_quality', 'unknown')

        if noise_std < 2 and quality == 'high':
            return 'professional_camera'
        elif noise_std < 5 and quality in ['high', 'medium']:
            return 'smartphone'
        elif noise_std > 10 or quality == 'low':
            return 'webcam_or_screen_recording'
        else:
            return 'unknown'

    def _generate_hash_signatures(self, file_path: str) -> Dict[str, str]:
        """
        파일 해시 서명 생성 (추적 및 중복 탐지용)

        Args:
            file_path: 파일 경로

        Returns:
            해시 서명들
        """
        hashes = {}

        try:
            with open(file_path, 'rb') as f:
                content = f.read()

                # SHA256 (파일 무결성)
                hashes['sha256'] = hashlib.sha256(content).hexdigest()

                # MD5 (호환성)
                hashes['md5'] = hashlib.md5(content).hexdigest()

            # Perceptual Hash (콘텐츠 유사도)
            hashes['perceptual_hash'] = self._compute_perceptual_hash(file_path)

        except Exception as e:
            logger.error(f"Hash generation failed: {e}")

        return hashes

    def _compute_perceptual_hash(self, file_path: str) -> str:
        """
        지각적 해시 계산 (유사 이미지 탐지)

        Args:
            file_path: 파일 경로

        Returns:
            Perceptual hash
        """
        try:
            # 이미지 로드 및 리사이즈
            image = cv2.imread(file_path)
            if image is None:
                return ""

            # 8x8로 축소
            resized = cv2.resize(image, (8, 8), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

            # DCT 수행
            dct = cv2.dct(gray.astype(float))

            # 좌상단 8x8 영역의 평균
            dct_low = dct[:8, :8]
            median = np.median(dct_low)

            # 비트 문자열 생성
            hash_bits = (dct_low > median).flatten()
            hash_str = ''.join(['1' if b else '0' for b in hash_bits])

            return hash_str

        except Exception as e:
            logger.debug(f"Perceptual hash failed: {e}")
            return ""

    def _process_network_metadata(self, metadata: Dict) -> Dict[str, Any]:
        """
        네트워크/다운로드 메타데이터 처리

        Args:
            metadata: 다운로드 메타데이터

        Returns:
            처리된 네트워크 정보
        """
        network_info = {
            'source_url': metadata.get('webpage_url', ''),
            'uploader': metadata.get('uploader', ''),
            'upload_date': metadata.get('upload_date', ''),
            'platform': metadata.get('extractor', ''),
            'view_count': metadata.get('view_count', 0),
            'like_count': metadata.get('like_count', 0),
            'title': metadata.get('title', ''),
            'description': metadata.get('description', '')[:200]
        }

        # 플랫폼별 유포자 식별
        if network_info['platform']:
            network_info['distributor_id'] = self._extract_distributor_id(network_info)

        return network_info

    def _extract_distributor_id(self, network_info: Dict) -> str:
        """
        유포자 식별자 추출

        Args:
            network_info: 네트워크 정보

        Returns:
            유포자 ID
        """
        platform = network_info.get('platform', '').lower()
        url = network_info.get('source_url', '')
        uploader = network_info.get('uploader', '')

        if 'youtube' in platform:
            # YouTube 채널 ID
            if '/channel/' in url:
                return url.split('/channel/')[1].split('/')[0]
            elif uploader:
                return f"youtube_user:{uploader}"

        elif 'twitter' in platform or 'x.com' in url:
            # Twitter 사용자명
            if uploader:
                return f"twitter:{uploader}"

        return f"{platform}:{uploader}" if uploader else 'unknown'

    def _analyze_temporal_data(self, result: Dict) -> Dict[str, Any]:
        """
        시간 관련 데이터 분석

        Args:
            result: 포렌식 결과

        Returns:
            시간 분석 결과
        """
        temporal = {
            'file_creation': result['file_info'].get('created_time'),
            'file_modification': result['file_info'].get('modified_time'),
            'exif_datetime': result['exif_data'].get('DateTime'),
            'upload_date': result['network_metadata'].get('upload_date'),
            'timeline_consistency': True,
            'suspicious_timing': False
        }

        # 타임라인 일관성 검사
        try:
            created = datetime.fromisoformat(temporal['file_creation'])
            modified = datetime.fromisoformat(temporal['file_modification'])

            # 수정 시간이 생성 시간보다 이전이면 의심
            if modified < created:
                temporal['timeline_consistency'] = False
                temporal['suspicious_timing'] = True

        except:
            pass

        return temporal

    def _calculate_tracking_score(self, result: Dict) -> float:
        """
        추적 가능성 스코어 계산 (0-100)

        Args:
            result: 포렌식 결과

        Returns:
            추적 스코어
        """
        score = 0.0

        # EXIF 데이터 존재 (최대 30점)
        if result['exif_data']:
            score += len(result['exif_data']) * 3
            if 'gps' in result['exif_data']:
                score += 15  # GPS는 매우 중요

        # 네트워크 메타데이터 (최대 30점)
        network = result['network_metadata']
        if network.get('source_url'):
            score += 10
        if network.get('uploader'):
            score += 10
        if network.get('distributor_id'):
            score += 10

        # 디바이스 핑거프린트 (최대 20점)
        device = result['device_fingerprint']
        if device.get('device_estimate') and device['device_estimate'] != 'unknown':
            score += 10
        if device.get('sensor_noise_pattern'):
            score += 10

        # 해시 서명 (최대 20점)
        if result['hash_signatures'].get('sha256'):
            score += 10
        if result['hash_signatures'].get('perceptual_hash'):
            score += 10

        return min(score, 100.0)

    def _generate_tracking_leads(self, result: Dict) -> List[str]:
        """
        추적 단서 생성

        Args:
            result: 포렌식 결과

        Returns:
            추적 단서 리스트
        """
        leads = []

        # EXIF 기반 단서
        exif = result['exif_data']
        if exif.get('Make') or exif.get('Model'):
            leads.append(f"촬영 디바이스: {exif.get('Make', '')} {exif.get('Model', '')}")
        if exif.get('Software'):
            leads.append(f"사용 소프트웨어: {exif.get('Software')}")
        if 'gps' in exif:
            leads.append(f"GPS 위치 정보 포함 (추적 가능)")

        # 네트워크 기반 단서
        network = result['network_metadata']
        if network.get('distributor_id'):
            leads.append(f"유포자 ID: {network['distributor_id']}")
        if network.get('source_url'):
            leads.append(f"원본 URL: {network['source_url']}")
        if network.get('upload_date'):
            leads.append(f"업로드 날짜: {network['upload_date']}")

        # 디바이스 핑거프린트 기반
        device = result['device_fingerprint']
        if device.get('device_estimate'):
            leads.append(f"추정 디바이스: {device['device_estimate']}")

        # 해시 기반
        if result['hash_signatures'].get('sha256'):
            sha = result['hash_signatures']['sha256'][:16]
            leads.append(f"파일 해시 (SHA256): {sha}...")

        return leads

    def _assess_risk(self, result: Dict) -> str:
        """
        악의적 유포 위험도 평가

        Args:
            result: 포렌식 결과

        Returns:
            위험도 평가
        """
        tracking_score = result['tracking_score']

        if tracking_score >= 70:
            return "LOW - 추적 가능성 높음 (유포자 특정 용이)"
        elif tracking_score >= 40:
            return "MEDIUM - 부분적 추적 가능 (일부 단서 확보)"
        else:
            return "HIGH - 추적 어려움 (메타데이터 삭제됨)"

    def generate_report(self, tracking_result: Dict) -> str:
        """
        포렌식 추적 리포트 생성

        Args:
            tracking_result: track() 메서드 결과

        Returns:
            마크다운 형식 리포트
        """
        report_lines = ["## 🔍 디지털 포렌식 추적 리포트", ""]

        # 추적 스코어
        score = tracking_result['tracking_score']
        report_lines.extend([
            f"**추적 가능성 스코어**: {score:.1f}/100",
            f"**위험도 평가**: {tracking_result['risk_assessment']}",
            ""
        ])

        # 추적 단서
        if tracking_result['tracking_leads']:
            report_lines.append("### 🎯 추적 단서")
            for lead in tracking_result['tracking_leads']:
                report_lines.append(f"- {lead}")
            report_lines.append("")

        # EXIF 데이터
        exif = tracking_result['exif_data']
        if exif:
            report_lines.append("### 📷 EXIF 메타데이터")
            for key, value in exif.items():
                if key != 'gps':
                    report_lines.append(f"- **{key}**: {value}")
            if 'gps' in exif:
                report_lines.append("- **GPS 위치**: ✅ 포함 (추적 가능)")
            report_lines.append("")

        # 네트워크 정보
        network = tracking_result['network_metadata']
        if network and network.get('source_url'):
            report_lines.append("### 🌐 네트워크 출처")
            report_lines.append(f"- **플랫폼**: {network.get('platform', 'unknown')}")
            report_lines.append(f"- **업로더**: {network.get('uploader', 'unknown')}")
            report_lines.append(f"- **업로드 날짜**: {network.get('upload_date', 'unknown')}")
            if network.get('distributor_id'):
                report_lines.append(f"- **유포자 ID**: `{network['distributor_id']}`")
            report_lines.append("")

        # 디바이스 정보
        device = tracking_result['device_fingerprint']
        if device.get('device_estimate'):
            report_lines.append("### 📱 디바이스 분석")
            report_lines.append(f"- **추정 디바이스**: {device['device_estimate']}")
            if device.get('sensor_noise_pattern'):
                noise = device['sensor_noise_pattern']
                report_lines.append(f"- **센서 노이즈**: std={noise.get('std', 0):.2f}")
            report_lines.append("")

        # 해시 서명
        hashes = tracking_result['hash_signatures']
        if hashes:
            report_lines.append("### 🔐 파일 서명")
            if hashes.get('sha256'):
                report_lines.append(f"- **SHA256**: `{hashes['sha256'][:32]}...`")
            if hashes.get('md5'):
                report_lines.append(f"- **MD5**: `{hashes['md5']}`")
            report_lines.append("")

        return "\n".join(report_lines)


# 전역 인스턴스
_forensic_tracker = None


def get_forensic_tracker() -> ForensicTracker:
    """포렌식 추적기 싱글톤 인스턴스 반환"""
    global _forensic_tracker
    if _forensic_tracker is None:
        _forensic_tracker = ForensicTracker()
    return _forensic_tracker


if __name__ == "__main__":
    # 테스트
    tracker = ForensicTracker()

    test_file = "test_video.mp4"
    if Path(test_file).exists():
        result = tracker.track(test_file)
        print(tracker.generate_report(result))
    else:
        print(f"Test file not found: {test_file}")
