"""
TruthLens ADAG - TextHumanizer Module
======================================

AI 생성 텍스트의 통계적 패턴을 교란하여
TruthLens의 Document Agent 탐지를 우회합니다.

연구 목적: Red Team 테스트를 통한 AI 텍스트 탐지 강화
주의: 본 모듈은 내부 테스트 용도로만 사용됩니다.

Dependencies:
    pip install numpy

Author: TruthLens ADAG Team
Version: 1.0.0
Date: 2026-01-28
"""

import numpy as np
import re
import random
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional
from enum import Enum


class HumanizationStrategy(Enum):
    """텍스트 인간화 전략"""
    STATISTICAL_NOISE = "statistical_noise"
    TYPO_INJECTION = "typo_injection"
    STYLE_VARIATION = "style_variation"
    COMBINED = "combined"


@dataclass
class TextHumanizerConfig:
    """텍스트 인간화 설정"""
    # 통계적 노이즈 파라미터
    intensity: float = 0.03                # 전체 강도 (0.01-0.05)
    perplexity_noise: float = 0.05         # Perplexity 변동 추가
    burstiness_factor: float = 0.3         # Burstiness 증가 계수

    # 오타 주입 파라미터
    typo_rate: float = 0.005               # 글자당 오타 확률
    typo_correction_rate: float = 0.5      # 오타 후 수정 비율

    # 스타일 변동 파라미터
    sentence_length_variation: float = 0.4  # 문장 길이 변동성
    vocabulary_diversity: float = 0.2       # 어휘 다양성 조절
    repetition_rate: float = 0.05          # 반복 표현 삽입 비율

    # 언어 설정
    language: str = "ko"                    # ko: 한국어, en: 영어
    strategy: HumanizationStrategy = HumanizationStrategy.COMBINED


class KeyboardAdjacencyMap:
    """키보드 인접 키 매핑 (오타 시뮬레이션용)"""

    # 한국어 두벌식 키보드 인접 키
    KO_ADJACENCY = {
        'ㅂ': ['ㅈ', 'ㅁ'], 'ㅈ': ['ㅂ', 'ㄷ', 'ㅁ'], 'ㄷ': ['ㅈ', 'ㄱ'],
        'ㄱ': ['ㄷ', 'ㅅ'], 'ㅅ': ['ㄱ', 'ㅛ'], 'ㅛ': ['ㅅ', 'ㅕ'],
        'ㅕ': ['ㅛ', 'ㅑ'], 'ㅑ': ['ㅕ', 'ㅐ'], 'ㅐ': ['ㅑ', 'ㅔ'],
        'ㅔ': ['ㅐ'], 'ㅁ': ['ㅂ', 'ㅈ', 'ㄴ'], 'ㄴ': ['ㅁ', 'ㅇ'],
        'ㅇ': ['ㄴ', 'ㄹ'], 'ㄹ': ['ㅇ', 'ㅎ'], 'ㅎ': ['ㄹ', 'ㅗ'],
        'ㅗ': ['ㅎ', 'ㅓ'], 'ㅓ': ['ㅗ', 'ㅏ'], 'ㅏ': ['ㅓ', 'ㅣ'],
        'ㅣ': ['ㅏ'], 'ㅋ': ['ㅌ', 'ㅊ'], 'ㅌ': ['ㅋ', 'ㅊ'],
        'ㅊ': ['ㅋ', 'ㅌ', 'ㅍ'], 'ㅍ': ['ㅊ', 'ㅠ'],
        'ㅠ': ['ㅍ', 'ㅜ'], 'ㅜ': ['ㅠ', 'ㅡ'], 'ㅡ': ['ㅜ'],
    }

    # 영문 QWERTY 인접 키
    EN_ADJACENCY = {
        'q': ['w', 'a'], 'w': ['q', 'e', 's', 'a'], 'e': ['w', 'r', 'd', 's'],
        'r': ['e', 't', 'f', 'd'], 't': ['r', 'y', 'g', 'f'], 'y': ['t', 'u', 'h', 'g'],
        'u': ['y', 'i', 'j', 'h'], 'i': ['u', 'o', 'k', 'j'], 'o': ['i', 'p', 'l', 'k'],
        'p': ['o', 'l'], 'a': ['q', 'w', 's', 'z'], 's': ['a', 'w', 'e', 'd', 'x', 'z'],
        'd': ['s', 'e', 'r', 'f', 'c', 'x'], 'f': ['d', 'r', 't', 'g', 'v', 'c'],
        'g': ['f', 't', 'y', 'h', 'b', 'v'], 'h': ['g', 'y', 'u', 'j', 'n', 'b'],
        'j': ['h', 'u', 'i', 'k', 'm', 'n'], 'k': ['j', 'i', 'o', 'l', 'm'],
        'l': ['k', 'o', 'p'], 'z': ['a', 's', 'x'], 'x': ['z', 's', 'd', 'c'],
        'c': ['x', 'd', 'f', 'v'], 'v': ['c', 'f', 'g', 'b'], 'b': ['v', 'g', 'h', 'n'],
        'n': ['b', 'h', 'j', 'm'], 'm': ['n', 'j', 'k'],
    }

    @staticmethod
    def get_adjacent_key(char: str, language: str = "en") -> Optional[str]:
        """인접 키 반환"""
        adj_map = (KeyboardAdjacencyMap.KO_ADJACENCY if language == "ko"
                   else KeyboardAdjacencyMap.EN_ADJACENCY)

        char_lower = char.lower()
        if char_lower in adj_map:
            adjacent = random.choice(adj_map[char_lower])
            return adjacent if char.islower() else adjacent.upper()
        return None


class StatisticalNoiseInjector:
    """
    AI 텍스트의 통계적 패턴 교란기

    AI 텍스트의 균일한 perplexity와 낮은 burstiness를
    인간 텍스트 패턴으로 교란합니다.
    """

    def __init__(self, config: TextHumanizerConfig):
        self.config = config

        # 한국어 반복 표현 (인간 습관 패턴)
        self.ko_fillers = [
            "음, ", "아, ", "그러니까 ", "사실 ", "뭐랄까, ",
            "어쨌든 ", "그래서 ", "아무튼 ", "솔직히 ",
        ]

        # 영어 반복 표현
        self.en_fillers = [
            "well, ", "actually, ", "I mean, ", "you know, ",
            "basically, ", "honestly, ", "so, ", "like, ",
        ]

        # 한국어 문장 종결 변형
        self.ko_endings = {
            "입니다.": ["입니다.", "이에요.", "이거든요.", "인 셈이죠."],
            "합니다.": ["합니다.", "해요.", "하거든요.", "하는 거죠."],
            "됩니다.": ["됩니다.", "돼요.", "되거든요.", "되는 거예요."],
        }

    def inject(self, text: str) -> str:
        """
        통계적 노이즈 주입

        Args:
            text: 입력 텍스트

        Returns:
            통계적 패턴이 교란된 텍스트
        """
        sentences = self._split_sentences(text)
        result = []

        for i, sentence in enumerate(sentences):
            # 문장 길이 변동성 추가
            sentence = self._vary_sentence_length(sentence, i)

            # 반복 표현 삽입 (인간 습관 시뮬레이션)
            if random.random() < self.config.repetition_rate:
                fillers = (self.ko_fillers if self.config.language == "ko"
                           else self.en_fillers)
                sentence = random.choice(fillers) + sentence[0].lower() + sentence[1:]

            # 문장 종결 변형 (한국어)
            if self.config.language == "ko":
                sentence = self._vary_ending(sentence)

            result.append(sentence)

        return " ".join(result)

    def _split_sentences(self, text: str) -> List[str]:
        """문장 분리"""
        if self.config.language == "ko":
            sentences = re.split(r'(?<=[.!?다요죠])\s+', text)
        else:
            sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]

    def _vary_sentence_length(self, sentence: str, index: int) -> str:
        """문장 길이 변동성 추가"""
        if random.random() > self.config.sentence_length_variation:
            return sentence

        words = sentence.split()
        if len(words) < 5:
            return sentence

        # 간헐적으로 짧은 문장 생성 (인간 패턴)
        if index % 5 == 0 and random.random() < 0.3:
            cut_point = max(3, len(words) // 2)
            return " ".join(words[:cut_point]) + "."

        return sentence

    def _vary_ending(self, sentence: str) -> str:
        """한국어 문장 종결 변형"""
        for original, variants in self.ko_endings.items():
            if sentence.endswith(original):
                if random.random() < self.config.intensity * 5:
                    return sentence[:-len(original)] + random.choice(variants)
        return sentence


class TypoInjector:
    """
    자연스러운 오타 주입기

    인간의 타이핑 오류 패턴을 시뮬레이션합니다.
    - 인접 키 대체
    - 글자 전치 (transposition)
    - 글자 누락 (omission)
    - 글자 반복 (duplication)
    """

    def __init__(self, config: TextHumanizerConfig):
        self.config = config

    def inject(self, text: str) -> str:
        """
        오타 주입

        Args:
            text: 입력 텍스트

        Returns:
            오타가 주입된 텍스트
        """
        chars = list(text)
        result = []
        i = 0

        while i < len(chars):
            if random.random() < self.config.typo_rate and chars[i].isalpha():
                typo_type = random.choices(
                    ['adjacent', 'transpose', 'omit', 'duplicate'],
                    weights=[0.4, 0.25, 0.2, 0.15]
                )[0]

                if typo_type == 'adjacent':
                    adj = KeyboardAdjacencyMap.get_adjacent_key(
                        chars[i], self.config.language)
                    if adj:
                        result.append(adj)
                    else:
                        result.append(chars[i])
                elif typo_type == 'transpose' and i + 1 < len(chars):
                    result.append(chars[i + 1])
                    result.append(chars[i])
                    i += 1
                elif typo_type == 'omit':
                    pass  # 글자 누락
                elif typo_type == 'duplicate':
                    result.append(chars[i])
                    result.append(chars[i])
            else:
                result.append(chars[i])

            i += 1

        return "".join(result)


class StyleVariator:
    """
    텍스트 스타일 변동 주입기

    AI 텍스트의 균일한 스타일을 인간의 불규칙한 스타일 패턴으로 변환합니다.
    """

    def __init__(self, config: TextHumanizerConfig):
        self.config = config

        # 한국어 동의어/유의어 매핑
        self.ko_synonyms = {
            "또한": ["그리고", "아울러", "더불어", "게다가"],
            "그러나": ["하지만", "반면", "반면에", "그렇지만"],
            "따라서": ["그러므로", "그래서", "그런 이유로", "결과적으로"],
            "특히": ["무엇보다", "그 중에서도", "특히나", "더욱이"],
            "매우": ["아주", "굉장히", "상당히", "무척"],
            "중요한": ["핵심적인", "필수적인", "주요한", "결정적인"],
        }

        # 영어 동의어 매핑
        self.en_synonyms = {
            "however": ["but", "yet", "nevertheless", "although"],
            "therefore": ["thus", "hence", "consequently", "so"],
            "additionally": ["also", "moreover", "furthermore", "besides"],
            "important": ["crucial", "significant", "essential", "vital"],
            "very": ["quite", "extremely", "really", "rather"],
            "utilize": ["use", "employ", "leverage", "apply"],
        }

    def vary(self, text: str) -> str:
        """
        스타일 변동 적용

        Args:
            text: 입력 텍스트

        Returns:
            스타일이 변동된 텍스트
        """
        synonyms = (self.ko_synonyms if self.config.language == "ko"
                     else self.en_synonyms)

        result = text
        for original, alternatives in synonyms.items():
            if original in result and random.random() < self.config.vocabulary_diversity:
                replacement = random.choice(alternatives)
                # 첫 번째 출현만 교체 (자연스러움)
                result = result.replace(original, replacement, 1)

        return result


class TextHumanizer:
    """
    AI 텍스트 인간화 메인 클래스

    AI 생성 텍스트의 통계적 특성을 교란하여
    AI 탐지를 우회합니다.
    """

    def __init__(self, config: TextHumanizerConfig = None):
        self.config = config or TextHumanizerConfig()
        self.statistical_injector = StatisticalNoiseInjector(self.config)
        self.typo_injector = TypoInjector(self.config)
        self.style_variator = StyleVariator(self.config)

    def humanize(self, text: str) -> str:
        """
        텍스트 인간화 적용

        Args:
            text: AI 생성 텍스트

        Returns:
            인간화된 텍스트
        """
        strategy = self.config.strategy

        if strategy == HumanizationStrategy.STATISTICAL_NOISE:
            return self.statistical_injector.inject(text)
        elif strategy == HumanizationStrategy.TYPO_INJECTION:
            return self.typo_injector.inject(text)
        elif strategy == HumanizationStrategy.STYLE_VARIATION:
            return self.style_variator.vary(text)
        elif strategy == HumanizationStrategy.COMBINED:
            result = self.statistical_injector.inject(text)
            result = self.style_variator.vary(result)
            result = self.typo_injector.inject(result)
            return result

        return text

    def humanize_with_strategy(
        self,
        text: str,
        strategy: HumanizationStrategy
    ) -> str:
        """특정 전략으로 인간화"""
        if strategy == HumanizationStrategy.STATISTICAL_NOISE:
            return self.statistical_injector.inject(text)
        elif strategy == HumanizationStrategy.TYPO_INJECTION:
            return self.typo_injector.inject(text)
        elif strategy == HumanizationStrategy.STYLE_VARIATION:
            return self.style_variator.vary(text)
        return text


class TextHumanizerEvaluator:
    """텍스트 인간화 효과 평가"""

    @staticmethod
    def evaluate(original: str, humanized: str) -> dict:
        """
        인간화 효과 평가

        Returns:
            dict: 평가 지표
        """
        # 문장 길이 분포 분석
        orig_lengths = TextHumanizerEvaluator._sentence_lengths(original)
        human_lengths = TextHumanizerEvaluator._sentence_lengths(humanized)

        orig_length_std = float(np.std(orig_lengths)) if orig_lengths else 0
        human_length_std = float(np.std(human_lengths)) if human_lengths else 0

        # Burstiness 분석 (문장 길이 변동)
        burstiness_increase = (human_length_std - orig_length_std) / max(orig_length_std, 1)

        # 어휘 다양성
        orig_diversity = TextHumanizerEvaluator._vocabulary_diversity(original)
        human_diversity = TextHumanizerEvaluator._vocabulary_diversity(humanized)

        # 텍스트 보존율
        preservation_rate = TextHumanizerEvaluator._text_similarity(original, humanized)

        return {
            "original_length_std": orig_length_std,
            "humanized_length_std": human_length_std,
            "burstiness_increase": burstiness_increase,
            "original_vocab_diversity": orig_diversity,
            "humanized_vocab_diversity": human_diversity,
            "text_preservation_rate": preservation_rate,
            "quality_score": preservation_rate * 0.6 + min(burstiness_increase, 1.0) * 0.4
        }

    @staticmethod
    def _sentence_lengths(text: str) -> List[int]:
        """문장 길이 리스트"""
        sentences = re.split(r'[.!?]+', text)
        return [len(s.split()) for s in sentences if s.strip()]

    @staticmethod
    def _vocabulary_diversity(text: str) -> float:
        """어휘 다양성 (Type-Token Ratio)"""
        words = text.lower().split()
        if not words:
            return 0
        return len(set(words)) / len(words)

    @staticmethod
    def _text_similarity(original: str, humanized: str) -> float:
        """텍스트 유사도 (단어 수준)"""
        orig_words = set(original.lower().split())
        human_words = set(humanized.lower().split())

        if not orig_words:
            return 0

        intersection = orig_words & human_words
        return len(intersection) / len(orig_words)


# ========================================
# CLI
# ========================================
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="ADAG TextHumanizer")
    parser.add_argument("--input", "-i", required=True, help="입력 텍스트 파일 경로")
    parser.add_argument("--output", "-o", required=True, help="출력 텍스트 파일 경로")
    parser.add_argument("--intensity", type=float, default=0.03, help="인간화 강도 (0.01-0.05)")
    parser.add_argument("--language", choices=["ko", "en"], default="ko", help="언어")
    parser.add_argument("--strategy", choices=["statistical", "typo", "style", "combined"],
                        default="combined", help="인간화 전략")
    args = parser.parse_args()

    strategy_map = {
        "statistical": HumanizationStrategy.STATISTICAL_NOISE,
        "typo": HumanizationStrategy.TYPO_INJECTION,
        "style": HumanizationStrategy.STYLE_VARIATION,
        "combined": HumanizationStrategy.COMBINED
    }

    config = TextHumanizerConfig(
        intensity=args.intensity,
        language=args.language,
        strategy=strategy_map[args.strategy]
    )

    # 텍스트 로드
    with open(args.input, 'r', encoding='utf-8') as f:
        text = f.read()

    print(f"Loaded text: {len(text)} characters")

    # 인간화 적용
    humanizer = TextHumanizer(config)
    output_text = humanizer.humanize(text)

    # 효과 평가
    evaluator = TextHumanizerEvaluator()
    results = evaluator.evaluate(text, output_text)

    print("\n=== Humanization Results ===")
    print(f"Burstiness Increase: {results['burstiness_increase']:.2f}")
    print(f"Vocab Diversity (Before): {results['original_vocab_diversity']:.4f}")
    print(f"Vocab Diversity (After): {results['humanized_vocab_diversity']:.4f}")
    print(f"Text Preservation Rate: {results['text_preservation_rate']:.2%}")
    print(f"Quality Score: {results['quality_score']:.4f}")

    # 저장
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(output_text)

    print(f"\nOutput saved to {args.output}")
