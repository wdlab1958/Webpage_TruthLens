"""Unit tests for core/metrics.py"""
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from core.metrics import MetricsCollector


class TestMetricsCollector:
    def test_record_request(self):
        m = MetricsCollector()
        m.record_request('POST', '/detect/upload', 200, 1.5)
        output = m.to_prometheus()
        assert 'truthlens_http_requests_total' in output
        assert 'POST' in output
        assert '/detect/upload' in output

    def test_record_detection(self):
        m = MetricsCollector()
        m.record_detection('FAKE', 'video')
        m.record_detection('REAL', 'image')
        output = m.to_prometheus()
        assert 'truthlens_detections_total' in output
        assert 'FAKE' in output
        assert 'REAL' in output

    def test_record_error(self):
        m = MetricsCollector()
        m.record_error('timeout')
        m.record_error('timeout')
        output = m.to_prometheus()
        assert 'truthlens_errors_total{type="timeout"} 2' in output

    def test_active_tasks(self):
        m = MetricsCollector()
        m.set_active_tasks(5)
        output = m.to_prometheus()
        assert 'truthlens_active_tasks 5' in output

    def test_uptime(self):
        m = MetricsCollector()
        output = m.to_prometheus()
        assert 'truthlens_uptime_seconds' in output

    def test_prometheus_format(self):
        m = MetricsCollector()
        m.record_request('GET', '/health', 200, 0.01)
        output = m.to_prometheus()
        # Should have HELP and TYPE lines
        assert '# HELP' in output
        assert '# TYPE' in output
        assert output.endswith('\n')
