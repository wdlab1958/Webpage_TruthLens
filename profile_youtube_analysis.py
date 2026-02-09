#!/usr/bin/env python3
"""
profile_youtube_analysis.py - YouTube 비디오 분석 성능 프로파일링

사용자가 보고한 10분+ 소요 문제를 진단합니다.
"""
import sys
import asyncio
from pathlib import Path

# src 디렉토리를 path에 추가
sys.path.insert(0, str(Path(__file__).parent / "src"))

from performance_profiler import get_profiler, profile_function
from media_downloader import get_media_downloader
from main import TruthLensDeepfakeDetector
from loguru import logger
import time


async def profile_youtube_analysis(youtube_url: str, quality: str = "720p"):
    """YouTube 비디오 분석을 프로파일링

    Args:
        youtube_url: 분석할 YouTube URL
        quality: 비디오 품질 (360p, 480p, 720p, 1080p)
    """
    profiler = get_profiler()

    print("\n" + "🔍 " * 30)
    print("YouTube Video Analysis Performance Profiling")
    print("🔍 " * 30)
    print(f"\n📺 URL: {youtube_url}")
    print(f"📊 Quality: {quality}")
    print(f"⏰ Start: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")

    try:
        with profiler.profile("total_analysis", {"url": youtube_url, "quality": quality}):
            # 1. YouTube 다운로드
            with profiler.profile("youtube_download", {"quality": quality}):
                downloader = get_media_downloader()
                logger.info(f"Downloading from YouTube: {youtube_url}")

                file_path, metadata = downloader.download_video(
                    youtube_url,
                    quality=quality
                )

                logger.info(f"Download complete: {file_path}")
                logger.info(f"Video metadata: {metadata}")

            # 메타데이터 출력
            print(f"\n📹 Video Info:")
            print(f"  Title: {metadata.get('title', 'Unknown')}")
            print(f"  Duration: {metadata.get('duration', 0)}s")
            print(f"  Resolution: {metadata.get('width', 0)}x{metadata.get('height', 0)}")
            print(f"  FPS: {metadata.get('fps', 0)}")
            print(f"  Size: {metadata.get('filesize', 0) / 1024 / 1024:.1f} MB\n")

            # 2. 딥페이크 탐지
            with profiler.profile("deepfake_detection"):
                detector = TruthLensDeepfakeDetector()

                result = await detector.detect(
                    file_path,
                    media_type="video",
                    download_metadata=metadata
                )

                logger.info(f"Detection complete: {result['verdict']}")

            # 결과 출력
            print(f"\n🎯 Detection Result:")
            print(f"  Verdict: {result['verdict']}")
            print(f"  Confidence: {result['confidence']:.1%}")
            print(f"  Fusion Scores: {result.get('fusion_scores', {})}")

    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        import traceback
        traceback.print_exc()
        print(f"\n❌ Error: {e}")
        return

    # 프로파일링 리포트 출력
    print("\n")
    profiler.print_report()

    # JSON 저장
    report_path = "logs/youtube_analysis_profile.json"
    Path("logs").mkdir(exist_ok=True)
    profiler.save_report(report_path)

    # 병목 분석
    print("\n" + "🚨 " * 30)
    print("BOTTLENECK ANALYSIS")
    print("🚨 " * 30 + "\n")

    bottlenecks = profiler.get_bottlenecks(threshold_seconds=5.0)

    if bottlenecks:
        print("⚠️  다음 작업들이 5초 이상 소요되었습니다:\n")

        for idx, bn in enumerate(bottlenecks, 1):
            duration_min = bn['duration'] / 60
            percentage = (bn['duration'] / profiler.root.duration * 100) if profiler.root else 0

            print(f"{idx}. {bn['name']}")
            print(f"   ⏱️  시간: {bn['duration']:.1f}s ({duration_min:.1f}분)")
            print(f"   📊 비율: {percentage:.1f}% of total")

            if bn['metadata']:
                print(f"   📝 세부정보:")
                for key, value in bn['metadata'].items():
                    print(f"      • {key}: {value}")

            # 최적화 제안
            if bn['name'] == "youtube_download":
                print(f"   💡 최적화 제안:")
                print(f"      • 더 낮은 품질 선택 (현재: {quality})")
                print(f"      • 로컬 파일 직접 업로드 고려")
                print(f"      • sleep_interval 설정 조정 (media_downloader.py)")

            elif "visual" in bn['name'].lower() or "vlm" in bn['name'].lower():
                print(f"   💡 최적화 제안:")
                print(f"      • VLM 비활성화 또는 더 작은 모델 사용")
                print(f"      • OpenCV fallback 모드 사용")
                print(f"      • 샘플링 프레임 수 감소")

            elif "biological" in bn['name'].lower():
                print(f"   💡 최적화 제안:")
                print(f"      • 프레임 샘플링 증가 (모든 프레임 대신 일부만)")
                print(f"      • MediaPipe 설정 최적화")
                print(f"      • rPPG 분석 건너뛰기 옵션 추가")

            elif "audio" in bn['name'].lower():
                print(f"   💡 최적화 제안:")
                print(f"      • 오디오 분석 간소화")
                print(f"      • MFCC 계수 감소")

            print()

    else:
        print("✅ 병목 없음! 모든 작업이 5초 이내에 완료되었습니다.")

    # 총 시간 분석
    total_time = profiler.root.duration
    total_min = total_time / 60

    print("\n" + "📊 " * 30)
    print("SUMMARY")
    print("📊 " * 30 + "\n")

    print(f"⏱️  총 소요 시간: {total_time:.1f}s ({total_min:.1f}분)\n")

    if total_time > 600:  # 10분 이상
        print("🔴 **경고**: 10분 이상 소요되었습니다!")
        print("\n주요 원인 (예상):")
        print("  1. YouTube 다운로드 지연 (네트워크, rate limit)")
        print("  2. VLM (Vision Language Model) 분석 - llava-next:34b는 매우 무거움")
        print("  3. 생체신호 분석 (MediaPipe + rPPG)")
        print("  4. 긴 비디오 길이 (많은 프레임 처리)")

        print("\n권장 해결 방법:")
        print("  1. VLM 비활성화 → OpenCV fallback 사용")
        print("  2. 더 작은 VLM 모델 사용 (llava:13b)")
        print("  3. 비디오 품질 낮추기 (360p, 480p)")
        print("  4. 프레임 샘플링 증가 (모든 프레임 대신 10프레임마다 1개)")
        print("  5. 생체신호 분석 옵션으로 변경")

    elif total_time > 300:  # 5분 이상
        print("🟠 5분 이상 소요되었습니다. 최적화 권장")

    elif total_time > 120:  # 2분 이상
        print("🟡 2분 이상 소요되었습니다. 일부 최적화 고려")

    else:
        print("🟢 정상 범위 (2분 이내)")

    print()


async def main():
    """메인 함수"""
    import argparse

    parser = argparse.ArgumentParser(
        description="YouTube 비디오 분석 성능 프로파일링"
    )
    parser.add_argument(
        "url",
        nargs="?",
        default="https://www.youtube.com/watch?v=TnCUJVPQH3I&list=RDTnCUJVPQH3I&start_radio=1",
        help="분석할 YouTube URL"
    )
    parser.add_argument(
        "-q", "--quality",
        default="720p",
        choices=["360p", "480p", "720p", "1080p", "2160p"],
        help="비디오 품질 (기본값: 720p)"
    )

    args = parser.parse_args()

    await profile_youtube_analysis(args.url, args.quality)


if __name__ == "__main__":
    asyncio.run(main())
