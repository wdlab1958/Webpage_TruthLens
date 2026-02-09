"""
text_forensics.py - 텍스트 기반 딥페이크 탐지

텍스트 포렌식 분석:
- AI 생성 텍스트 탐지
- 문법/맥락 오류 검출
- 폰트 일관성 분석
"""

import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from loguru import logger

try:
    from transformers import pipeline
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    logger.warning("Transformers not installed. AI text detection will be limited.")
    TRANSFORMERS_AVAILABLE = False


@dataclass
class TextAnomalyFinding:
    """텍스트 이상 징후"""
    type: str  # grammar, context, ai_generated, font_inconsistency
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    description: str
    confidence: float
    evidence: Dict[str, Any]


class TextForensics:
    """
    텍스트 포렌식 분석기
    
    AI 생성 텍스트, 문법 오류, 맥락 오류 탐지
    """
    
    def __init__(self, use_ai_detector: bool = False):
        """
        Args:
            use_ai_detector: AI 생성 텍스트 탐지기 사용 여부
        """
        self.use_ai_detector = use_ai_detector
        self.ai_detector = None
        
        if use_ai_detector and TRANSFORMERS_AVAILABLE:
            try:
                # AI 생성 텍스트 탐지 모델 (예: GPTZero 등)
                # 실제로는 적절한 모델로 교체 필요
                logger.info("AI text detector would be initialized here")
            except Exception as e:
                logger.warning(f"Failed to initialize AI detector: {e}")
    
    def analyze_text(
        self,
        text: str,
        context: Optional[str] = None
    ) -> List[TextAnomalyFinding]:
        """
        텍스트 종합 분석
        
        Args:
            text: 분석할 텍스트
            context: 추가 맥락 정보
            
        Returns:
            발견된 이상 징후 리스트
        """
        findings = []
        
        # 1. 문법 오류 검사
        grammar_findings = self._check_grammar(text)
        findings.extend(grammar_findings)
        
        # 2. 맥락 오류 검사
        if context:
            context_findings = self._check_context(text, context)
            findings.extend(context_findings)
        
        # 3. AI 생성 텍스트 탐지
        if self.use_ai_detector:
            ai_findings = self._detect_ai_generated(text)
            findings.extend(ai_findings)
        
        # 4. 특수 패턴 검사
        pattern_findings = self._check_suspicious_patterns(text)
        findings.extend(pattern_findings)
        
        return findings
    
    def _check_grammar(self, text: str) -> List[TextAnomalyFinding]:
        """
        문법 오류 검사 (간단한 규칙 기반)
        
        Args:
            text: 검사할 텍스트
            
        Returns:
            문법 오류 리스트
        """
        findings = []
        
        # 한국어 기본 문법 규칙 검사
        # 1. 조사 오류 (예: "을를", "이가" 중복)
        duplicate_particles = re.findall(r'(을를|이가|은는|과와)', text)
        if duplicate_particles:
            findings.append(TextAnomalyFinding(
                type="grammar",
                severity="MEDIUM",
                description=f"중복된 조사 발견: {', '.join(set(duplicate_particles))}",
                confidence=0.7,
                evidence={"duplicates": duplicate_particles}
            ))
        
        # 2. 띄어쓰기 오류 (연속된 공백)
        multiple_spaces = re.findall(r'\s{3,}', text)
        if multiple_spaces:
            findings.append(TextAnomalyFinding(
                type="grammar",
                severity="LOW",
                description="비정상적인 띄어쓰기 발견",
                confidence=0.5,
                evidence={"count": len(multiple_spaces)}
            ))
        
        # 3. 문장 부호 오류
        weird_punctuation = re.findall(r'[.]{3,}|[!]{2,}|[?]{2,}', text)
        if weird_punctuation:
            findings.append(TextAnomalyFinding(
                type="grammar",
                severity="LOW",
                description="비정상적인 문장 부호 사용",
                confidence=0.6,
                evidence={"patterns": weird_punctuation}
            ))
        
        return findings
    
    def _check_context(
        self,
        text: str,
        context: str
    ) -> List[TextAnomalyFinding]:
        """
        맥락 일관성 검사
        
        Args:
            text: 검사할 텍스트
            context: 비교할 맥락
            
        Returns:
            맥락 오류 리스트
        """
        findings = []
        
        # 간단한 키워드 기반 맥락 검사
        text_lower = text.lower()
        context_lower = context.lower()
        
        # 주요 키워드 추출 (간단한 버전)
        text_words = set(re.findall(r'\b\w+\b', text_lower))
        context_words = set(re.findall(r'\b\w+\b', context_lower))
        
        # 공통 단어 비율
        if text_words and context_words:
            common_words = text_words & context_words
            similarity = len(common_words) / len(text_words.union(context_words))
            
            # 유사도가 너무 낮으면 맥락 불일치
            if similarity < 0.1:
                findings.append(TextAnomalyFinding(
                    type="context",
                    severity="MEDIUM",
                    description="텍스트와 맥락 간 유사도가 매우 낮음",
                    confidence=0.6,
                    evidence={"similarity": similarity}
                ))
        
        return findings
    
    def _detect_ai_generated(self, text: str) -> List[TextAnomalyFinding]:
        """
        AI 생성 텍스트 탐지
        
        Args:
            text: 검사할 텍스트
            
        Returns:
            AI 생성 징후 리스트
        """
        findings = []
        
        # AI 생성 텍스트의 특징적 패턴 검사
        # 1. 과도하게 완벽한 문법
        # 2. 반복적인 구조
        # 3. 특정 표현의 과다 사용
        
        # 간단한 휴리스틱: 문장 길이의 일관성
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        if len(sentences) > 3:
            lengths = [len(s) for s in sentences]
            avg_length = sum(lengths) / len(lengths)
            std_length = (sum((l - avg_length)**2 for l in lengths) / len(lengths))**0.5
            
            # 문장 길이가 너무 일관되면 AI 생성 의심
            cv = std_length / (avg_length + 1e-6)
            if cv < 0.2:  # Coefficient of variation이 낮음
                findings.append(TextAnomalyFinding(
                    type="ai_generated",
                    severity="LOW",
                    description="문장 길이가 비정상적으로 일관됨 (AI 생성 의심)",
                    confidence=0.4,
                    evidence={"cv": cv, "avg_length": avg_length}
                ))
        
        return findings
    
    def _check_suspicious_patterns(self, text: str) -> List[TextAnomalyFinding]:
        """
        의심스러운 패턴 검사
        
        Args:
            text: 검사할 텍스트
            
        Returns:
            의심스러운 패턴 리스트
        """
        findings = []
        
        # 1. 깨진 문자 (�, □ 등)
        broken_chars = re.findall(r'[�□▯]', text)
        if broken_chars:
            findings.append(TextAnomalyFinding(
                type="encoding_error",
                severity="HIGH",
                description="깨진 문자 발견 (인코딩 오류 또는 조작 흔적)",
                confidence=0.8,
                evidence={"count": len(broken_chars)}
            ))
        
        # 2. 비정상적인 유니코드 문자
        unusual_unicode = re.findall(r'[\u200B-\u200D\uFEFF]', text)  # Zero-width characters
        if unusual_unicode:
            findings.append(TextAnomalyFinding(
                type="hidden_characters",
                severity="MEDIUM",
                description="숨겨진 유니코드 문자 발견",
                confidence=0.7,
                evidence={"count": len(unusual_unicode)}
            ))
        
        # 3. 반복되는 단어/구문
        words = text.split()
        if len(words) > 10:
            word_freq = {}
            for word in words:
                word_freq[word] = word_freq.get(word, 0) + 1
            
            # 가장 빈번한 단어
            max_freq = max(word_freq.values())
            if max_freq > len(words) * 0.2:  # 20% 이상 반복
                most_common = [w for w, f in word_freq.items() if f == max_freq][0]
                findings.append(TextAnomalyFinding(
                    type="repetition",
                    severity="LOW",
                    description=f"단어 '{most_common}'가 과도하게 반복됨",
                    confidence=0.5,
                    evidence={"word": most_common, "frequency": max_freq}
                ))
        
        return findings
    
    def calculate_forgery_score(
        self,
        findings: List[TextAnomalyFinding]
    ) -> float:
        """
        위조 점수 계산
        
        Args:
            findings: 발견된 이상 징후 리스트
            
        Returns:
            위조 점수 (0.0 ~ 1.0)
        """
        if not findings:
            return 0.0
        
        # 심각도별 가중치
        severity_weights = {
            "CRITICAL": 0.4,
            "HIGH": 0.3,
            "MEDIUM": 0.2,
            "LOW": 0.1
        }
        
        total_score = 0.0
        for finding in findings:
            weight = severity_weights.get(finding.severity, 0.1)
            total_score += weight * finding.confidence
        
        # 정규화 (0.0 ~ 1.0)
        normalized_score = min(total_score, 1.0)
        
        return normalized_score


def create_text_forensics(use_ai_detector: bool = False) -> TextForensics:
    """
    텍스트 포렌식 분석기 생성
    
    Args:
        use_ai_detector: AI 탐지기 사용 여부
        
    Returns:
        TextForensics 인스턴스
    """
    return TextForensics(use_ai_detector=use_ai_detector)


if __name__ == "__main__":
    # 테스트
    forensics = create_text_forensics()
    
    # 샘플 텍스트
    test_texts = [
        "이것은 정상적인 텍스트입니다.",
        "이것은을를 이상한 조사가 있는 텍스트입니다.",
        "깨진문자�가포함된텍스트입니다.",
        "반복 반복 반복 반복 반복 반복 반복 반복 반복 반복 단어"
    ]
    
    for text in test_texts:
        print(f"\n분석 텍스트: {text}")
        findings = forensics.analyze_text(text)
        
        if findings:
            print(f"  발견된 이상 징후: {len(findings)}개")
            for finding in findings:
                print(f"    - [{finding.severity}] {finding.description} (신뢰도: {finding.confidence:.2f})")
        else:
            print("  이상 없음")
        
        score = forensics.calculate_forgery_score(findings)
        print(f"  위조 점수: {score:.3f}")
