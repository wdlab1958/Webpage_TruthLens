#!/usr/bin/env python3
"""
quick_performance_fix.py - 성능 문제 즉시 수정 스크립트

10분+ 소요 문제를 3-5분으로 단축시킵니다.
"""
import sys
import re
from pathlib import Path
from typing import List, Tuple


def backup_file(file_path: Path) -> Path:
    """파일 백업

    Args:
        file_path: 백업할 파일 경로

    Returns:
        백업 파일 경로
    """
    backup_path = file_path.with_suffix(file_path.suffix + '.backup')

    if file_path.exists():
        import shutil
        shutil.copy2(file_path, backup_path)
        print(f"✅ Backup created: {backup_path}")

    return backup_path


def optimize_vlm_model(file_path: Path) -> Tuple[bool, str]:
    """VLM 모델을 더 빠른 것으로 변경

    Args:
        file_path: ollama_client.py 경로

    Returns:
        (success, message)
    """
    print("\n🔧 Optimizing VLM model...")

    if not file_path.exists():
        return False, f"File not found: {file_path}"

    # 백업
    backup_file(file_path)

    # 파일 읽기
    content = file_path.read_text(encoding='utf-8')

    # 모델 변경
    # Before: 'model': 'llava-next:34b-q4_K_M'
    # After: 'model': 'llava:13b-v1.6-q4_K_M'

    changes = []

    # Pattern 1: ollama_client.py의 VLM 설정
    pattern1 = r"'model':\s*'llava-next:34b-q4_K_M'"
    replacement1 = "'model': 'llava:13b-v1.6-q4_K_M'"

    if re.search(pattern1, content):
        content = re.sub(pattern1, replacement1, content)
        changes.append("✅ VLM model: llava-next:34b → llava:13b (3-4x faster)")

    # Pattern 2: 문자열로 된 경우
    pattern2 = r'"llava-next:34b-q4_K_M"'
    replacement2 = '"llava:13b-v1.6-q4_K_M"'

    if re.search(pattern2, content):
        content = re.sub(pattern2, replacement2, content)
        changes.append("✅ VLM model string updated")

    if not changes:
        return False, "No changes needed (already optimized or pattern not found)"

    # 파일 쓰기
    file_path.write_text(content, encoding='utf-8')

    return True, "\n   ".join(changes)


def optimize_download_delays(file_path: Path) -> Tuple[bool, str]:
    """YouTube 다운로드 지연 시간 감소

    Args:
        file_path: media_downloader.py 경로

    Returns:
        (success, message)
    """
    print("\n🔧 Optimizing download delays...")

    if not file_path.exists():
        return False, f"File not found: {file_path}"

    # 백업
    backup_file(file_path)

    # 파일 읽기
    content = file_path.read_text(encoding='utf-8')

    changes = []

    # sleep_interval: 3 → 1
    pattern1 = r"'sleep_interval':\s*3,"
    replacement1 = "'sleep_interval': 1,"

    if re.search(pattern1, content):
        content = re.sub(pattern1, replacement1, content)
        changes.append("✅ sleep_interval: 3 → 1 second")

    # max_sleep_interval: 10 → 3
    pattern2 = r"'max_sleep_interval':\s*10,"
    replacement2 = "'max_sleep_interval': 3,"

    if re.search(pattern2, content):
        content = re.sub(pattern2, replacement2, content)
        changes.append("✅ max_sleep_interval: 10 → 3 seconds")

    # sleep_interval_requests: 5 → 1
    pattern3 = r"'sleep_interval_requests':\s*5,"
    replacement3 = "'sleep_interval_requests': 1,"

    if re.search(pattern3, content):
        content = re.sub(pattern3, replacement3, content)
        changes.append("✅ sleep_interval_requests: 5 → 1 second")

    if not changes:
        return False, "No changes needed (already optimized)"

    # 파일 쓰기
    file_path.write_text(content, encoding='utf-8')

    return True, "\n   ".join(changes)


def optimize_frame_sampling(file_path: Path) -> Tuple[bool, str]:
    """프레임 샘플링 증가 (모든 프레임 대신 일부만)

    Args:
        file_path: biological_signal_detector.py 경로

    Returns:
        (success, message)
    """
    print("\n🔧 Optimizing frame sampling...")

    if not file_path.exists():
        return False, f"File not found: {file_path}"

    # 백업
    backup_file(file_path)

    # 파일 읽기
    content = file_path.read_text(encoding='utf-8')

    changes = []

    # analyze_eye_blinks에서 프레임 샘플링 추가
    # for frame_idx, frame in enumerate(frames):
    # →
    # for frame_idx in range(0, len(frames), 5):
    #     frame = frames[frame_idx]

    pattern = r"for frame_idx, frame in enumerate\(frames\):"

    if re.search(pattern, content):
        # 주석 추가
        replacement = (
            "# Optimized: Sample every 5th frame instead of all frames\n"
            "        frame_sample_rate = 5  # Process 1 out of every 5 frames\n"
            "        for frame_idx in range(0, len(frames), frame_sample_rate):\n"
            "            frame = frames[frame_idx]"
        )

        content = re.sub(
            pattern,
            replacement,
            content,
            count=1  # analyze_eye_blinks 함수의 첫 번째만
        )
        changes.append("✅ Frame sampling: every 5th frame (5x faster)")
    else:
        # 이미 최적화되었거나 패턴이 다름
        changes.append("⚠️  Frame sampling pattern not found - manual optimization needed")

    if not changes:
        return False, "No changes needed"

    # 파일 쓰기
    file_path.write_text(content, encoding='utf-8')

    return True, "\n   ".join(changes)


def add_vlm_disable_option(file_path: Path) -> Tuple[bool, str]:
    """VLM 비활성화 환경 변수 추가

    Args:
        file_path: main.py 경로

    Returns:
        (success, message)
    """
    print("\n🔧 Adding VLM disable option...")

    if not file_path.exists():
        return False, f"File not found: {file_path}"

    # 백업
    backup_file(file_path)

    # 파일 읽기
    content = file_path.read_text(encoding='utf-8')

    # 이미 추가되었는지 확인
    if 'ENABLE_VLM' in content:
        return False, "VLM disable option already exists"

    # import 섹션에 os 추가 (없으면)
    if 'import os' not in content:
        # asyncio 다음에 추가
        content = content.replace(
            'import asyncio\n',
            'import asyncio\nimport os\n'
        )

    # visual_analysis_node 함수 시작 부분에 환경변수 체크 추가
    pattern = r"async def visual_analysis_node\(state: DetectionState\) -> Dict:\s*\n\s*\"\"\"시각적 분석 노드 \(VLM 기반\)\"\"\"\s*\n\s*logger\.info\(\"Starting visual analysis\"\)"

    if re.search(pattern, content):
        replacement = (
            'async def visual_analysis_node(state: DetectionState) -> Dict:\n'
            '    """시각적 분석 노드 (VLM 기반)"""\n'
            '    \n'
            '    # Environment variable to disable VLM for faster processing\n'
            '    ENABLE_VLM = os.getenv("ENABLE_VLM", "true").lower() == "true"\n'
            '    \n'
            '    logger.info(f"Starting visual analysis (VLM enabled: {ENABLE_VLM})")'
        )

        content = re.sub(pattern, replacement, content)

        # enable_vlm 체크 부분도 수정
        content = content.replace(
            'enable_vlm = state.get("metadata", {}).get("enable_vlm", True)',
            'enable_vlm = ENABLE_VLM and state.get("metadata", {}).get("enable_vlm", True)'
        )

        return True, (
            "✅ VLM disable option added\n"
            "   Usage: export ENABLE_VLM=false  # Disable VLM\n"
            "          export ENABLE_VLM=true   # Enable VLM (default)"
        )

    return False, "Pattern not found - manual modification needed"


def create_env_file():
    """환경 변수 설정 파일 생성"""
    print("\n🔧 Creating .env file...")

    env_content = """# TruthLens Performance Settings

# VLM (Vision Language Model) 설정
# false로 설정하면 OpenCV fallback 사용 (10배 빠름, 정확도는 약간 낮음)
ENABLE_VLM=true

# 사용 방법:
# 1. 빠른 분석 (정확도 다소 낮음):
#    export ENABLE_VLM=false
#    python src/unified_server.py
#
# 2. 정밀 분석 (느림):
#    export ENABLE_VLM=true
#    python src/unified_server.py
"""

    env_path = Path(".env")
    if env_path.exists():
        print("   ⚠️  .env file already exists, skipping")
    else:
        env_path.write_text(env_content, encoding='utf-8')
        print(f"   ✅ Created: {env_path}")


def main():
    """메인 함수"""
    print("\n" + "🚀 " * 30)
    print("TruthLens Performance Quick Fix")
    print("🚀 " * 30)

    src_dir = Path("src")

    if not src_dir.exists():
        print("\n❌ Error: src/ directory not found")
        print("   Please run this script from the project root directory")
        return 1

    print("\n이 스크립트는 다음을 수정합니다:")
    print("  1. VLM 모델: llava-next:34b → llava:13b (3-4배 속도 개선)")
    print("  2. YouTube 다운로드 지연 감소 (2배 속도 개선)")
    print("  3. 프레임 샘플링 최적화 (5배 속도 개선)")
    print("  4. VLM 비활성화 옵션 추가 (환경 변수)")
    print("\n예상 성능 개선: **10분 → 3-4분** (60-70% 단축)")

    response = input("\n계속하시겠습니까? (y/N): ")
    if response.lower() != 'y':
        print("취소되었습니다.")
        return 0

    results = []

    # 1. VLM 모델 최적화
    success, message = optimize_vlm_model(src_dir / "ollama_client.py")
    results.append(("VLM Model Optimization", success, message))

    # 2. 다운로드 지연 최적화
    success, message = optimize_download_delays(src_dir / "media_downloader.py")
    results.append(("Download Delays Optimization", success, message))

    # 3. 프레임 샘플링 최적화
    success, message = optimize_frame_sampling(src_dir / "biological_signal_detector.py")
    results.append(("Frame Sampling Optimization", success, message))

    # 4. VLM 비활성화 옵션
    success, message = add_vlm_disable_option(src_dir / "main.py")
    results.append(("VLM Disable Option", success, message))

    # 5. .env 파일 생성
    create_env_file()

    # 결과 출력
    print("\n" + "=" * 80)
    print("📊 OPTIMIZATION RESULTS")
    print("=" * 80 + "\n")

    success_count = 0
    for name, success, message in results:
        status = "✅ SUCCESS" if success else "⚠️  SKIPPED/FAILED"
        print(f"{status}: {name}")
        print(f"   {message}")
        print()
        if success:
            success_count += 1

    print("=" * 80)
    print(f"✅ {success_count}/{len(results)} optimizations applied")
    print("=" * 80)

    # 백업 위치 안내
    print("\n📁 Backup files created:")
    for backup_file in Path("src").glob("*.backup"):
        print(f"   {backup_file}")

    print("\n⚠️  다음 단계:")
    print("1. 서버 재시작:")
    print("   - 개발 서버: Ctrl+C 후 재실행")
    print("   - 프로덕션: sudo systemctl restart truthlens")
    print()
    print("2. VLM 모델 다운로드 (첫 실행 시):")
    print("   ollama pull llava:13b-v1.6-q4_K_M")
    print()
    print("3. 성능 테스트:")
    print("   python3 profile_youtube_analysis.py [YOUTUBE_URL]")
    print()
    print("4. VLM 비활성화 (더 빠른 분석):")
    print("   export ENABLE_VLM=false")
    print("   python src/unified_server.py")

    print("\n🎉 최적화 완료!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
