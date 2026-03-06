"""
performance_profiler.py - 성능 프로파일링 도구

딥페이크 탐지 시스템의 각 단계별 실행 시간을 측정하고 병목 지점을 찾습니다.
"""
import time
import asyncio
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from contextlib import contextmanager
from pathlib import Path
import json
from datetime import datetime
from loguru import logger


@dataclass
class ProfileResult:
    """프로파일링 결과"""
    name: str
    duration: float  # seconds
    start_time: float
    end_time: float
    children: List['ProfileResult'] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """딕셔너리로 변환"""
        return {
            "name": self.name,
            "duration": round(self.duration, 3),
            "duration_ms": round(self.duration * 1000, 1),
            "start_time": self.start_time,
            "end_time": self.end_time,
            "children": [c.to_dict() for c in self.children],
            "metadata": self.metadata
        }

    def print_tree(self, indent: int = 0):
        """트리 구조로 출력"""
        prefix = "  " * indent
        emoji = "🔴" if self.duration > 60 else "🟠" if self.duration > 10 else "🟢"
        print(f"{prefix}{emoji} {self.name}: {self.duration:.2f}s ({self.duration * 1000:.0f}ms)")

        if self.metadata:
            for key, value in self.metadata.items():
                print(f"{prefix}  └─ {key}: {value}")

        for child in self.children:
            child.print_tree(indent + 1)


class PerformanceProfiler:
    """성능 프로파일링 도구"""

    def __init__(self):
        self.stack: List[ProfileResult] = []
        self.root: Optional[ProfileResult] = None
        self.enabled = True

    @contextmanager
    def profile(self, name: str, metadata: Optional[Dict] = None):
        """컨텍스트 매니저로 특정 구간 프로파일링

        Usage:
            with profiler.profile("download_video", {"url": "..."}):
                # 측정할 코드
                download_video()
        """
        if not self.enabled:
            yield
            return

        start_time = time.time()
        result = ProfileResult(
            name=name,
            duration=0,
            start_time=start_time,
            end_time=0,
            metadata=metadata or {}
        )

        # 스택에 푸시
        if self.stack:
            self.stack[-1].children.append(result)
        else:
            self.root = result

        self.stack.append(result)

        try:
            yield result
        finally:
            end_time = time.time()
            result.end_time = end_time
            result.duration = end_time - start_time

            # 스택에서 팝
            self.stack.pop()

            # 로그 출력
            indent = "  " * len(self.stack)
            logger.info(f"{indent}⏱️  {name}: {result.duration:.2f}s")

    def get_summary(self) -> Dict:
        """프로파일링 결과 요약

        Returns:
            요약 딕셔너리
        """
        if not self.root:
            return {}

        def collect_stats(node: ProfileResult, stats: Dict):
            """재귀적으로 통계 수집"""
            if node.name not in stats:
                stats[node.name] = {
                    "total_duration": 0,
                    "count": 0,
                    "max_duration": 0,
                    "min_duration": float('inf')
                }

            stats[node.name]["total_duration"] += node.duration
            stats[node.name]["count"] += 1
            stats[node.name]["max_duration"] = max(stats[node.name]["max_duration"], node.duration)
            stats[node.name]["min_duration"] = min(stats[node.name]["min_duration"], node.duration)

            for child in node.children:
                collect_stats(child, stats)

        stats = {}
        collect_stats(self.root, stats)

        # 평균 계산
        for name, data in stats.items():
            data["avg_duration"] = data["total_duration"] / data["count"]

        return stats

    def get_bottlenecks(self, threshold_seconds: float = 5.0) -> List[Dict]:
        """병목 지점 찾기

        Args:
            threshold_seconds: 이 시간보다 오래 걸린 작업을 병목으로 간주

        Returns:
            병목 리스트 (느린 순으로 정렬)
        """
        if not self.root:
            return []

        bottlenecks = []

        def find_slow_nodes(node: ProfileResult):
            if node.duration >= threshold_seconds:
                bottlenecks.append({
                    "name": node.name,
                    "duration": node.duration,
                    "metadata": node.metadata,
                    "children_count": len(node.children)
                })

            for child in node.children:
                find_slow_nodes(child)

        find_slow_nodes(self.root)

        # 느린 순으로 정렬
        bottlenecks.sort(key=lambda x: x["duration"], reverse=True)

        return bottlenecks

    def print_report(self):
        """프로파일링 리포트 출력"""
        if not self.root:
            print("No profiling data available")
            return

        print("\n" + "=" * 80)
        print("🔍 Performance Profiling Report")
        print("=" * 80)

        # 트리 구조 출력
        print("\n📊 Execution Tree:")
        print("-" * 80)
        self.root.print_tree()

        # 통계 출력
        print("\n📈 Statistics:")
        print("-" * 80)
        stats = self.get_summary()
        for name, data in sorted(stats.items(), key=lambda x: x[1]["total_duration"], reverse=True):
            print(f"  {name}:")
            print(f"    Total: {data['total_duration']:.2f}s")
            print(f"    Count: {data['count']}")
            print(f"    Avg: {data['avg_duration']:.2f}s")
            print(f"    Min: {data['min_duration']:.2f}s")
            print(f"    Max: {data['max_duration']:.2f}s")

        # 병목 지점 출력
        print("\n🔴 Bottlenecks (>5s):")
        print("-" * 80)
        bottlenecks = self.get_bottlenecks(threshold_seconds=5.0)
        if bottlenecks:
            for idx, bn in enumerate(bottlenecks, 1):
                print(f"  {idx}. {bn['name']}: {bn['duration']:.2f}s")
                if bn['metadata']:
                    for key, value in bn['metadata'].items():
                        print(f"     └─ {key}: {value}")
        else:
            print("  No bottlenecks found (all operations < 5s)")

        # 전체 시간
        print("\n⏱️  Total Time:")
        print("-" * 80)
        print(f"  {self.root.duration:.2f}s ({self.root.duration / 60:.1f} minutes)")

        print("=" * 80 + "\n")

    def save_report(self, output_path: str):
        """리포트를 JSON 파일로 저장

        Args:
            output_path: 저장할 파일 경로
        """
        if not self.root:
            logger.warning("No profiling data to save")
            return

        report = {
            "timestamp": datetime.now().isoformat(),
            "total_duration": self.root.duration,
            "tree": self.root.to_dict(),
            "statistics": self.get_summary(),
            "bottlenecks": self.get_bottlenecks(threshold_seconds=5.0)
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        logger.info(f"Performance report saved to: {output_path}")

    def reset(self):
        """프로파일러 리셋"""
        self.stack.clear()
        self.root = None


# 전역 인스턴스
_profiler: Optional[PerformanceProfiler] = None


def get_profiler() -> PerformanceProfiler:
    """PerformanceProfiler 싱글톤 인스턴스 반환"""
    global _profiler
    if _profiler is None:
        _profiler = PerformanceProfiler()
    return _profiler


# 데코레이터
def profile_function(name: Optional[str] = None):
    """함수 실행 시간을 자동으로 프로파일링하는 데코레이터

    Usage:
        @profile_function("my_function")
        def my_function():
            ...

        @profile_function()  # 함수 이름 자동 사용
        async def my_async_function():
            ...
    """
    def decorator(func):
        func_name = name or func.__name__

        if asyncio.iscoroutinefunction(func):
            async def async_wrapper(*args, **kwargs):
                profiler = get_profiler()
                with profiler.profile(func_name):
                    return await func(*args, **kwargs)
            return async_wrapper
        else:
            def sync_wrapper(*args, **kwargs):
                profiler = get_profiler()
                with profiler.profile(func_name):
                    return func(*args, **kwargs)
            return sync_wrapper

    return decorator


if __name__ == "__main__":
    # 테스트
    import time

    profiler = PerformanceProfiler()

    with profiler.profile("main"):
        with profiler.profile("step1", {"description": "Download video"}):
            time.sleep(0.5)

        with profiler.profile("step2", {"description": "Preprocess"}):
            time.sleep(0.3)

            with profiler.profile("substep2.1", {"frames": 100}):
                time.sleep(0.2)

        with profiler.profile("step3", {"description": "Analysis"}):
            time.sleep(1.0)

            with profiler.profile("substep3.1"):
                time.sleep(0.4)

            with profiler.profile("substep3.2"):
                time.sleep(0.6)

    profiler.print_report()

    # JSON 저장
    profiler.save_report("performance_report.json")
