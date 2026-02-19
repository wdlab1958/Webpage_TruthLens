"""
media_downloader.py - YouTube 및 기타 미디어 URL 다운로드 유틸리티

yt-dlp를 사용하여 YouTube, Twitter, Facebook 등 다양한 플랫폼에서 미디어 다운로드
"""
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Optional, Tuple
from loguru import logger
import yt_dlp


class MediaDownloader:
    """
    YouTube 및 기타 온라인 미디어 플랫폼에서 영상 다운로드
    """

    def __init__(self, download_dir: Optional[str] = None):
        """
        Args:
            download_dir: 다운로드 디렉토리 (None이면 임시 디렉토리 사용)
        """
        if download_dir is None:
            self.download_dir = Path(tempfile.gettempdir()) / "deepfake_downloads"
        else:
            self.download_dir = Path(download_dir)

        self.download_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"MediaDownloader initialized: {self.download_dir}")

    def is_valid_url(self, url: str) -> bool:
        """
        유효한 URL인지 확인

        Args:
            url: 검증할 URL 문자열

        Returns:
            True if valid URL, False otherwise
        """
        # 기본 URL 패턴 검증
        url_pattern = re.compile(
            r'^(https?://)?'  # http:// or https://
            r'([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}'  # domain
            r'(/.*)?$'  # path
        )
        return bool(url_pattern.match(url))

    def get_supported_platforms(self) -> list:
        """
        지원되는 플랫폼 목록 반환

        Returns:
            지원 플랫폼 리스트
        """
        return [
            "YouTube (youtube.com, youtu.be)",
            "Twitter/X (twitter.com, x.com)",
            "Facebook (facebook.com)",
            "Instagram (instagram.com)",
            "TikTok (tiktok.com)",
            "Vimeo (vimeo.com)",
            "Dailymotion (dailymotion.com)",
            "그 외 1000+ 사이트 (yt-dlp 지원)"
        ]

    def download_video(
        self,
        url: str,
        filename: Optional[str] = None,
        quality: str = "best",
        progress_callback: Optional[callable] = None
    ) -> Tuple[str, dict]:
        """
        URL에서 비디오 다운로드

        Args:
            url: 다운로드할 미디어 URL
            filename: 저장할 파일명 (None이면 자동 생성)
            quality: 비디오 품질 ('best', 'worst', '720p', '1080p' 등)
            progress_callback: 진행상황 콜백 함수 (선택사항)

        Returns:
            (다운로드된 파일 경로, 메타데이터 dict)

        Raises:
            ValueError: 유효하지 않은 URL
            Exception: 다운로드 실패
        """
        if not self.is_valid_url(url):
            raise ValueError(f"Invalid URL: {url}")

        # 파일명 생성
        if filename is None:
            filename = f"video_{uuid.uuid4().hex[:8]}"

        output_path = self.download_dir / filename

        # yt-dlp 옵션 설정
        ydl_opts = {
            'format': self._get_format_selector(quality),
            'outtmpl': str(output_path.with_suffix('.%(ext)s')),
            'noplaylist': True,  # 플레이리스트 비활성화 - 단일 비디오만 다운로드
            'quiet': False,
            'no_warnings': False,
            'extract_flat': False,
            'nocheckcertificate': True,
            'prefer_insecure': False,
            'age_limit': None,
            'geo_bypass': True,
            'geo_bypass_country': 'US',
            # ffmpeg 경로 지정 (시스템 설치 경로 사용)
            'ffmpeg_location': '/usr/bin',
            # YouTube JS Challenge 해결을 위한 Node.js 런타임 설정
            'js_runtimes': {'node': {'path': '/usr/bin/node'}},
            'remote_components': {'ejs': 'github'},
            # 진행상황 표시
            'progress_hooks': [self._progress_hook] if progress_callback is None else [progress_callback],
            # 메타데이터 추출
            'writethumbnail': False,
            'writesubtitles': False,
            'writeautomaticsub': False,
            # 후처리 (필요시 ffmpeg 사용)
            'postprocessors': [{
                'key': 'FFmpegVideoConvertor',
                'preferedformat': 'mp4',  # MP4로 통일
            }],
            'merge_output_format': 'mp4',
            # YouTube rate limit 방지: 요청 간 지연 추가
            'sleep_interval': 1,  # 기본 지연 시간 (초)
            'max_sleep_interval': 3,  # 최대 지연 시간 (초)
            'sleep_interval_requests': 1,  # 요청 간 지연 시간 (초) - yt-dlp의 -t 옵션
            # 재시도 설정
            'retries': 3,
            'fragment_retries': 3,
            'file_access_retries': 3,
        }

        import time
        
        max_retries = 2
        retry_delay = 5  # 초
        
        for attempt in range(max_retries + 1):
            try:
                logger.info(f"Downloading from: {url} (attempt {attempt + 1}/{max_retries + 1})")

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    # 단일 패스: 메타데이터 추출 + 다운로드 동시 실행
                    info = ydl.extract_info(url, download=True)

                    # 실제 다운로드된 파일 찾기
                    downloaded_file = self._find_downloaded_file(output_path)

                    if not downloaded_file or not downloaded_file.exists():
                        raise Exception(f"Download failed: file not found at {output_path}")

                    metadata = self._extract_metadata(info)

                    logger.info(f"Download complete: {downloaded_file}")
                    logger.info(f"Metadata: {metadata}")

                    return str(downloaded_file), metadata

            except Exception as e:
                error_str = str(e)
                error_lower = error_str.lower()
                logger.error(f"Download failed (attempt {attempt + 1}): {e}")
                
                # YouTube rate limit 오류 감지 (더 정확한 패턴 매칭)
                is_rate_limited = (
                    'rate-limit' in error_lower or 
                    'rate limited' in error_lower or 
                    'rate-limited' in error_lower or
                    ('video unavailable' in error_lower and 'rate' in error_lower) or
                    'session has been rate-limited' in error_lower
                )
                
                if is_rate_limited:
                    # 이미 rate-limited 상태면 재시도하지 않고 즉시 안내
                    raise Exception(
                        f"YouTube에서 다운로드가 제한되었습니다.\n\n"
                        f"현재 세션이 YouTube에 의해 rate-limited 상태입니다. "
                        f"최대 1시간 동안 제한될 수 있습니다.\n\n"
                        f"해결 방법:\n"
                        f"1. 약 1시간 후 다시 시도해주세요\n"
                        f"2. 다른 URL로 시도해보세요\n"
                        f"3. 파일을 직접 다운로드하여 업로드하여 분석하세요\n\n"
                        f"기술적 세부사항: {error_str}"
                    )
                else:
                    # 다른 오류는 재시도
                    if attempt < max_retries:
                        wait_time = retry_delay * (attempt + 1)
                        logger.warning(f"Retrying in {wait_time} seconds...")
                        time.sleep(wait_time)
                        continue
                    else:
                        raise Exception(f"Failed to download from {url}: {error_str}")

    def download_audio(
        self,
        url: str,
        filename: Optional[str] = None,
        progress_callback: Optional[callable] = None
    ) -> Tuple[str, dict]:
        """
        URL에서 오디오만 다운로드 (음성 분석용)

        Args:
            url: 다운로드할 미디어 URL
            filename: 저장할 파일명
            progress_callback: 진행상황 콜백

        Returns:
            (다운로드된 오디오 파일 경로, 메타데이터)
        """
        if filename is None:
            filename = f"audio_{uuid.uuid4().hex[:8]}"

        output_path = self.download_dir / filename

        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': str(output_path.with_suffix('.%(ext)s')),
            'quiet': False,
            'no_warnings': False,
            # ffmpeg 경로 지정 (시스템 설치 경로 사용)
            'ffmpeg_location': '/usr/bin',
            # YouTube JS Challenge 해결을 위한 Node.js 런타임 설정
            'js_runtimes': {'node': {'path': '/usr/bin/node'}},
            'remote_components': {'ejs': 'github'},
            'progress_hooks': [self._progress_hook] if progress_callback is None else [progress_callback],
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
        }

        try:
            logger.info(f"Downloading audio from: {url}")

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # 단일 패스: 메타데이터 추출 + 다운로드 동시 실행
                info = ydl.extract_info(url, download=True)

                downloaded_file = self._find_downloaded_file(output_path, extensions=['.mp3', '.m4a', '.webm'])

                if not downloaded_file or not downloaded_file.exists():
                    raise Exception(f"Audio download failed: file not found")

                metadata = self._extract_metadata(info)

                logger.info(f"Audio download complete: {downloaded_file}")

                return str(downloaded_file), metadata

        except Exception as e:
            logger.error(f"Audio download failed: {e}")
            raise Exception(f"Failed to download audio from {url}: {str(e)}")

    def _get_format_selector(self, quality: str) -> str:
        """
        품질 설정에 따른 format selector 반환

        Args:
            quality: 품질 설정 문자열

        Returns:
            yt-dlp format selector
        """
        # H.264 코덱 우선 (vcodec!=av01: AV1 제외, OpenCV 호환성)
        quality_map = {
            'best': 'bestvideo[vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[vcodec!=av01][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
            'worst': 'worst[vcodec!=av01][ext=mp4]/worst[ext=mp4]/worst',
            '2160p': 'bestvideo[height<=2160][vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=2160][vcodec!=av01][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]',
            '1080p': 'bestvideo[height<=1080][vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080][vcodec!=av01][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]',
            '720p': 'bestvideo[height<=720][vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=720][vcodec!=av01][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]',
            '480p': 'bestvideo[height<=480][vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=480][vcodec!=av01][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]',
            '360p': 'bestvideo[height<=360][vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=360][vcodec!=av01][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]',
        }

        return quality_map.get(quality, quality_map['best'])

    def _progress_hook(self, d):
        """
        다운로드 진행상황 로깅

        Args:
            d: yt-dlp progress dict
        """
        if d['status'] == 'downloading':
            percent = d.get('_percent_str', 'N/A')
            speed = d.get('_speed_str', 'N/A')
            eta = d.get('_eta_str', 'N/A')
            logger.info(f"Downloading: {percent} | Speed: {speed} | ETA: {eta}")
        elif d['status'] == 'finished':
            logger.info("Download finished, now processing...")

    def _find_downloaded_file(
        self,
        base_path: Path,
        extensions: Optional[list] = None
    ) -> Optional[Path]:
        """
        다운로드된 파일 찾기 (확장자가 다를 수 있음)

        Args:
            base_path: 기본 파일 경로
            extensions: 확인할 확장자 리스트

        Returns:
            찾은 파일 경로 또는 None
        """
        if extensions is None:
            extensions = ['.mp4', '.mkv', '.webm', '.avi', '.mov', '.flv']

        # 정확한 경로로 파일 존재 확인
        if base_path.exists():
            return base_path

        # 확장자 변경된 파일 찾기
        for ext in extensions:
            candidate = base_path.with_suffix(ext)
            if candidate.exists():
                return candidate

        # 디렉토리에서 최근 생성된 파일 찾기
        parent_dir = base_path.parent
        stem = base_path.stem

        candidates = []
        for ext in extensions:
            candidates.extend(parent_dir.glob(f"{stem}*{ext}"))

        if candidates:
            # 가장 최근 파일 반환
            return max(candidates, key=lambda p: p.stat().st_mtime)

        return None

    def _extract_metadata(self, info: dict) -> dict:
        """
        yt-dlp info dict에서 유용한 메타데이터 추출

        Args:
            info: yt-dlp extract_info 결과

        Returns:
            정제된 메타데이터 dict
        """
        return {
            'title': info.get('title', 'Unknown'),
            'uploader': info.get('uploader', 'Unknown'),
            'duration': info.get('duration', 0),
            'upload_date': info.get('upload_date', 'Unknown'),
            'view_count': info.get('view_count', 0),
            'like_count': info.get('like_count', 0),
            'description': info.get('description', '')[:200] + '...' if info.get('description') else '',
            'webpage_url': info.get('webpage_url', ''),
            'extractor': info.get('extractor_key', 'Unknown'),
            'format': info.get('format', 'Unknown'),
            'width': info.get('width', 0),
            'height': info.get('height', 0),
            'fps': info.get('fps', 0),
            'filesize': info.get('filesize', 0),
        }

    def cleanup(self, older_than_hours: int = 24):
        """
        오래된 다운로드 파일 정리

        Args:
            older_than_hours: 이 시간보다 오래된 파일 삭제
        """
        import time

        current_time = time.time()
        threshold = older_than_hours * 3600

        deleted_count = 0

        for file_path in self.download_dir.glob('*'):
            if file_path.is_file():
                file_age = current_time - file_path.stat().st_mtime
                if file_age > threshold:
                    try:
                        file_path.unlink()
                        deleted_count += 1
                        logger.info(f"Deleted old file: {file_path.name}")
                    except Exception as e:
                        logger.error(f"Failed to delete {file_path}: {e}")

        logger.info(f"Cleanup complete: {deleted_count} files deleted")


# 전역 인스턴스
_downloader_instance = None


def get_media_downloader() -> MediaDownloader:
    """
    MediaDownloader 싱글톤 인스턴스 반환

    Returns:
        MediaDownloader 인스턴스
    """
    global _downloader_instance
    if _downloader_instance is None:
        _downloader_instance = MediaDownloader()
    return _downloader_instance


# 편의 함수들
def download_from_url(url: str, quality: str = "best") -> Tuple[str, dict]:
    """
    URL에서 비디오 다운로드 (편의 함수)

    Args:
        url: 미디어 URL
        quality: 품질 설정

    Returns:
        (파일 경로, 메타데이터)
    """
    downloader = get_media_downloader()
    return downloader.download_video(url, quality=quality)


def is_url(text: str) -> bool:
    """
    텍스트가 URL인지 확인

    Args:
        text: 확인할 텍스트

    Returns:
        True if URL, False otherwise
    """
    downloader = get_media_downloader()
    return downloader.is_valid_url(text)


if __name__ == "__main__":
    # 테스트
    downloader = MediaDownloader()

    # YouTube 동영상 다운로드 테스트
    test_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    try:
        file_path, metadata = downloader.download_video(test_url, quality="480p")
        print(f"Downloaded: {file_path}")
        print(f"Metadata: {metadata}")
    except Exception as e:
        print(f"Test failed: {e}")
