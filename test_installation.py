#!/usr/bin/env python3
"""
test_installation.py - 설치 검증 스크립트

TruthLens DeepFake Detection 시스템의 설치 상태를 확인합니다.
"""
import sys
import importlib
from pathlib import Path
from typing import Tuple, List

# ANSI 색상 코드
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
RESET = "\033[0m"


def print_header(text: str):
    """섹션 헤더 출력"""
    print(f"\n{BLUE}{'='*60}{RESET}")
    print(f"{BLUE}{text:^60}{RESET}")
    print(f"{BLUE}{'='*60}{RESET}\n")


def check_module(module_name: str, package_name: str = None) -> Tuple[bool, str]:
    """
    Python 모듈 설치 여부 확인

    Args:
        module_name: 확인할 모듈명
        package_name: pip 패키지명 (다를 경우)

    Returns:
        (설치됨, 버전)
    """
    if package_name is None:
        package_name = module_name

    try:
        module = importlib.import_module(module_name)
        version = getattr(module, "__version__", "unknown")
        return True, version
    except ImportError:
        return False, "not installed"


def check_ollama_connection() -> Tuple[bool, str]:
    """Ollama 서버 연결 확인"""
    try:
        import httpx
        response = httpx.get("http://localhost:11434/api/tags", timeout=5.0)
        if response.status_code == 200:
            models = response.json().get("models", [])
            return True, f"{len(models)} models available"
        else:
            return False, f"HTTP {response.status_code}"
    except Exception as e:
        return False, str(e)


def check_ffmpeg() -> Tuple[bool, str]:
    """ffmpeg 설치 확인"""
    import subprocess
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            version_line = result.stdout.split('\n')[0]
            return True, version_line
        else:
            return False, "not installed"
    except FileNotFoundError:
        return False, "not found in PATH"
    except Exception as e:
        return False, str(e)


def check_directories() -> List[Tuple[str, bool]]:
    """필수 디렉토리 존재 확인"""
    required_dirs = [
        "src",
        "logs",
        "logs/audit",
        "data",
        "temp"
    ]

    results = []
    for dir_path in required_dirs:
        path = Path(dir_path)
        exists = path.exists() and path.is_dir()
        results.append((dir_path, exists))

    return results


def check_src_files() -> List[Tuple[str, bool]]:
    """주요 소스 파일 존재 확인"""
    required_files = [
        "src/main.py",
        "src/ui_gradio.py",
        "src/biological_signal_detector.py",
        "src/ollama_client.py",
        "src/vlm_analyzer.py",
        "src/audit_logger.py",
        "src/media_downloader.py",
        "src/xai_explainer.py",
        "requirements.txt"
    ]

    results = []
    for file_path in required_files:
        path = Path(file_path)
        exists = path.exists() and path.is_file()
        results.append((file_path, exists))

    return results


def main():
    """메인 검증 함수"""
    print(f"\n{GREEN}╔══════════════════════════════════════════════════════════╗{RESET}")
    print(f"{GREEN}║  TruthLens DeepFake Detection - Installation Check  ║{RESET}")
    print(f"{GREEN}╚══════════════════════════════════════════════════════════╝{RESET}")

    all_passed = True

    # 1. Python 버전 확인
    print_header("1. Python Version")
    python_version = sys.version.split()[0]
    major, minor = map(int, python_version.split('.')[:2])

    if major == 3 and minor >= 10:
        print(f"{GREEN}✓{RESET} Python {python_version} (OK)")
    else:
        print(f"{RED}✗{RESET} Python {python_version} (Requires 3.10+)")
        all_passed = False

    # 2. 필수 Python 패키지 확인
    print_header("2. Required Python Packages")

    packages = [
        ("langgraph", "langgraph"),
        ("langchain", "langchain"),
        ("ollama", "ollama"),
        ("gradio", "gradio"),
        ("fastapi", "fastapi"),
        ("cv2", "opencv-python"),
        ("mediapipe", "mediapipe"),
        ("librosa", "librosa"),
        ("torch", "torch"),
        ("numpy", "numpy"),
        ("pandas", "pandas"),
        ("yt_dlp", "yt-dlp"),
        ("scipy", "scipy"),
        ("loguru", "loguru")
    ]

    for module_name, package_name in packages:
        installed, version = check_module(module_name, package_name)
        if installed:
            print(f"{GREEN}✓{RESET} {package_name:25} {version}")
        else:
            print(f"{RED}✗{RESET} {package_name:25} {version}")
            all_passed = False

    # 3. Ollama 연결 확인
    print_header("3. Ollama Server")

    connected, message = check_ollama_connection()
    if connected:
        print(f"{GREEN}✓{RESET} Ollama server: {message}")
    else:
        print(f"{RED}✗{RESET} Ollama server: {message}")
        print(f"{YELLOW}  Hint: Run 'ollama serve' in another terminal{RESET}")
        all_passed = False

    # 4. ffmpeg 확인
    print_header("4. FFmpeg")

    ffmpeg_ok, ffmpeg_info = check_ffmpeg()
    if ffmpeg_ok:
        print(f"{GREEN}✓{RESET} {ffmpeg_info}")
    else:
        print(f"{RED}✗{RESET} ffmpeg: {ffmpeg_info}")
        print(f"{YELLOW}  Hint: Install ffmpeg from https://ffmpeg.org{RESET}")
        all_passed = False

    # 5. 디렉토리 구조 확인
    print_header("5. Directory Structure")

    dir_results = check_directories()
    for dir_path, exists in dir_results:
        if exists:
            print(f"{GREEN}✓{RESET} {dir_path}")
        else:
            print(f"{YELLOW}⚠{RESET} {dir_path} (will be created)")
            # 디렉토리 생성 시도
            try:
                Path(dir_path).mkdir(parents=True, exist_ok=True)
                print(f"  {GREEN}→ Created{RESET}")
            except Exception as e:
                print(f"  {RED}→ Failed to create: {e}{RESET}")

    # 6. 소스 파일 확인
    print_header("6. Source Files")

    file_results = check_src_files()
    missing_files = []
    for file_path, exists in file_results:
        if exists:
            print(f"{GREEN}✓{RESET} {file_path}")
        else:
            print(f"{RED}✗{RESET} {file_path}")
            missing_files.append(file_path)
            all_passed = False

    # 7. 최종 결과
    print_header("Installation Status")

    if all_passed:
        print(f"{GREEN}╔══════════════════════════════════════╗{RESET}")
        print(f"{GREEN}║  ✓ All checks passed!             ║{RESET}")
        print(f"{GREEN}║                                      ║{RESET}")
        print(f"{GREEN}║  Ready to run:                       ║{RESET}")
        print(f"{GREEN}║  $ python src/ui_gradio.py           ║{RESET}")
        print(f"{GREEN}╚══════════════════════════════════════╝{RESET}\n")
        return 0
    else:
        print(f"{RED}╔══════════════════════════════════════╗{RESET}")
        print(f"{RED}║  ✗ Installation incomplete           ║{RESET}")
        print(f"{RED}║                                      ║{RESET}")
        print(f"{RED}║  Please fix the issues above         ║{RESET}")
        print(f"{RED}╚══════════════════════════════════════╝{RESET}\n")

        print(f"\n{YELLOW}Next steps:{RESET}")
        print(f"1. Install missing packages: pip install -r requirements.txt")
        print(f"2. Start Ollama server: ollama serve")
        print(f"3. Download models: ollama pull qwen2.5:72b-instruct-q4_K_M")
        print(f"4. Install ffmpeg: https://ffmpeg.org/download.html")
        print(f"5. Re-run this script: python test_installation.py\n")

        return 1


if __name__ == "__main__":
    sys.exit(main())
