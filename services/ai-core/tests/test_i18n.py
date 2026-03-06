"""Unit tests for core/i18n"""
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from core.i18n import load_locale, t, set_locale


class TestI18n:
    def test_load_korean(self):
        data = load_locale('ko')
        assert data is not None
        assert 'verdict' in data
        assert data['verdict']['REAL'] == '진본'

    def test_load_english(self):
        data = load_locale('en')
        assert data is not None
        assert data['verdict']['REAL'] == 'Authentic'

    def test_load_japanese(self):
        data = load_locale('ja')
        assert data is not None
        assert data['verdict']['FAKE'] == 'ディープフェイク検出'

    def test_load_chinese(self):
        data = load_locale('zh')
        assert data is not None
        assert data['verdict']['REAL'] == '真实'

    def test_dot_notation_key(self):
        set_locale('en')
        result = t('report.title')
        assert 'TruthLens' in result

    def test_fallback_to_key(self):
        set_locale('en')
        result = t('nonexistent.key')
        assert result == 'nonexistent.key'

    def test_parameter_substitution(self):
        set_locale('en')
        result = t('report.page', current='1', total='5')
        assert '1' in result
        assert '5' in result

    def test_set_locale(self):
        set_locale('ja')
        result = t('verdict.FAKE')
        assert result == 'ディープフェイク検出'

        set_locale('ko')
        result = t('verdict.FAKE')
        assert result == '위조 (딥페이크)'
