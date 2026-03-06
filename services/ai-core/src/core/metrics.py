"""
metrics.py - Prometheus metrics collection for TruthLens

Provides /metrics endpoint for Prometheus scraping and middleware for request tracking.
"""
import time
from typing import Dict
from collections import defaultdict


class MetricsCollector:
    """Simple metrics collector compatible with Prometheus exposition format."""

    def __init__(self):
        self._request_count: Dict[str, int] = defaultdict(int)
        self._request_duration: Dict[str, float] = defaultdict(float)
        self._request_duration_count: Dict[str, int] = defaultdict(int)
        self._detection_count: Dict[str, int] = defaultdict(int)
        self._active_tasks: int = 0
        self._errors: Dict[str, int] = defaultdict(int)
        self._start_time = time.time()

    def record_request(self, method: str, path: str, status: int, duration: float):
        key = f'{method}:{path}:{status}'
        self._request_count[key] += 1
        self._request_duration[f'{method}:{path}'] += duration
        self._request_duration_count[f'{method}:{path}'] += 1

    def record_detection(self, verdict: str, media_type: str):
        self._detection_count[f'{verdict}:{media_type}'] += 1

    def record_error(self, error_type: str):
        self._errors[error_type] += 1

    def set_active_tasks(self, count: int):
        self._active_tasks = count

    def to_prometheus(self) -> str:
        lines = []
        uptime = time.time() - self._start_time

        lines.append('# HELP truthlens_uptime_seconds Time since server start')
        lines.append('# TYPE truthlens_uptime_seconds gauge')
        lines.append(f'truthlens_uptime_seconds {uptime:.1f}')

        lines.append('')
        lines.append('# HELP truthlens_http_requests_total Total HTTP requests')
        lines.append('# TYPE truthlens_http_requests_total counter')
        for key, count in self._request_count.items():
            method, path, status = key.split(':')
            lines.append(f'truthlens_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}')

        lines.append('')
        lines.append('# HELP truthlens_http_request_duration_seconds HTTP request duration')
        lines.append('# TYPE truthlens_http_request_duration_seconds summary')
        for key, total in self._request_duration.items():
            count = self._request_duration_count.get(key, 1)
            method, path = key.split(':')
            avg = total / count if count > 0 else 0
            lines.append(f'truthlens_http_request_duration_seconds{{method="{method}",path="{path}"}} {avg:.4f}')

        lines.append('')
        lines.append('# HELP truthlens_detections_total Total detections by verdict')
        lines.append('# TYPE truthlens_detections_total counter')
        for key, count in self._detection_count.items():
            verdict, media_type = key.split(':')
            lines.append(f'truthlens_detections_total{{verdict="{verdict}",media_type="{media_type}"}} {count}')

        lines.append('')
        lines.append('# HELP truthlens_active_tasks Current active Celery tasks')
        lines.append('# TYPE truthlens_active_tasks gauge')
        lines.append(f'truthlens_active_tasks {self._active_tasks}')

        lines.append('')
        lines.append('# HELP truthlens_errors_total Total errors by type')
        lines.append('# TYPE truthlens_errors_total counter')
        for error_type, count in self._errors.items():
            lines.append(f'truthlens_errors_total{{type="{error_type}"}} {count}')

        return '\n'.join(lines) + '\n'


# Global instance
_metrics = MetricsCollector()


def get_metrics() -> MetricsCollector:
    return _metrics
