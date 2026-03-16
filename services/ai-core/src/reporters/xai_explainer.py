"""
xai_explainer.py - Explainable AI (XAI) 모듈

AI 기본법 제15조 준수를 위한 설명 가능한 AI 시스템
- 증거 체인 구성
- 한국어/영어 설명 생성
- 법적 신뢰성 확보
"""
import uuid
import json
import hashlib
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Literal
from dataclasses import dataclass, asdict
from loguru import logger

from core.ollama_client import get_ollama_manager
from core.inference_client import get_inference_provider, get_current_engine

# Korean report generation
try:
    from korean_reporter import KoreanReporter
    KOREAN_REPORTER_AVAILABLE = True
except ImportError:
    logger.warning("Korean reporter not available")
    KOREAN_REPORTER_AVAILABLE = False
    KoreanReporter = None


@dataclass
class Evidence:
    """
    개별 증거 항목
    """
    category: Literal["biological", "visual", "audio", "temporal", "metadata"]
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    finding: str
    confidence: float
    method: str  # 탐지 알고리즘
    raw_data: Dict[str, Any]
    timestamp: str

    def to_dict(self) -> dict:
        return asdict(self)


class EvidenceChain:
    """
    법정 증거로 활용 가능한 증거 체인 구성

    AI 기본법 제15조에 따른 설명 요구권 이행
    """

    def __init__(self):
        self.chain_id = str(uuid.uuid4())
        self.created_at = datetime.now().isoformat()
        self.evidence_items: List[Evidence] = []

        logger.info(f"Evidence chain initialized: {self.chain_id}")

    def add_evidence(
        self,
        category: str,
        severity: str,
        finding: str,
        confidence: float,
        method: str,
        raw_data: dict
    ):
        """
        증거 추가

        Args:
            category: 증거 카테고리
            severity: 심각도
            finding: 발견 사항
            confidence: 신뢰도 (0.0 ~ 1.0)
            method: 사용된 탐지 방법
            raw_data: 원본 측정값
        """
        evidence = Evidence(
            category=category,
            severity=severity,
            finding=finding,
            confidence=confidence,
            method=method,
            raw_data=raw_data,
            timestamp=datetime.now().isoformat()
        )

        self.evidence_items.append(evidence)
        logger.debug(f"Evidence added: {severity} - {finding}")

    def get_admissible_evidence(self, min_confidence: float = 0.7) -> List[Evidence]:
        """
        법적 신뢰성 기준을 충족하는 증거만 반환

        Args:
            min_confidence: 최소 신뢰도 임계값

        Returns:
            신뢰할 수 있는 증거 리스트
        """
        return [e for e in self.evidence_items if e.confidence >= min_confidence]

    def get_critical_evidence(self) -> List[Evidence]:
        """
        CRITICAL 및 HIGH 심각도 증거만 반환

        Returns:
            중요 증거 리스트
        """
        return [e for e in self.evidence_items if e.severity in ["CRITICAL", "HIGH"]]

    def export_for_audit(self) -> dict:
        """
        감사 추적용 JSON 내보내기

        Returns:
            감사 로그 형식의 dict
        """
        return {
            "evidence_chain_id": self.chain_id,
            "generated_at": self.created_at,
            "total_evidence_count": len(self.evidence_items),
            "admissible_count": len(self.get_admissible_evidence()),
            "critical_count": len(self.get_critical_evidence()),
            "evidence_items": [e.to_dict() for e in self.evidence_items]
        }

    def compute_chain_hash(self) -> str:
        """
        증거 체인의 무결성 검증을 위한 해시 생성

        Returns:
            SHA256 해시값
        """
        chain_data = json.dumps(self.export_for_audit(), sort_keys=True)
        return hashlib.sha256(chain_data.encode()).hexdigest()


class XAIExplainer:
    """
    설명 가능한 AI (Explainable AI) 설명 생성기

    LLM을 활용하여 일반인도 이해할 수 있는 판정 설명 생성
    """

    def __init__(
        self,
        language: Literal["ko", "en"] = "ko",
        model_name: str = "qwen2.5:7b",
        use_korean_reporter: bool = True
    ):
        """
        Args:
            language: 설명 언어 (ko: 한국어, en: 영어)
            model_name: 사용할 Ollama 모델
            use_korean_reporter: 한국어 리포터 사용 여부
        """
        self.language = language
        self.model_name = model_name
        self.ollama_manager = get_ollama_manager()
        self._provider = get_inference_provider()

        # Korean reporter 초기화
        self.korean_reporter = None
        if use_korean_reporter and KOREAN_REPORTER_AVAILABLE and language == "ko":
            try:
                self.korean_reporter = KoreanReporter(model_name=model_name)
                logger.info("Korean reporter enabled")
            except Exception as e:
                logger.warning(f"Failed to initialize Korean reporter: {e}")

        logger.info(f"XAIExplainer initialized: language={language}, model={model_name}, "
                    f"engine={get_current_engine()}")

    def generate_explanation(
        self,
        verdict: str,
        confidence: float,
        evidence_chain: EvidenceChain,
        fusion_scores: dict
    ) -> str:
        """
        LLM을 활용한 판정 설명 생성

        Args:
            verdict: 최종 판정 (REAL/FAKE/UNCERTAIN)
            confidence: 신뢰도
            evidence_chain: 증거 체인
            fusion_scores: 멀티모달 융합 점수

        Returns:
            설명 텍스트
        """
        logger.info(f"Generating XAI explanation: verdict={verdict}, confidence={confidence:.3f}")

        # 증거 수집
        critical_evidence = evidence_chain.get_critical_evidence()
        admissible_evidence = evidence_chain.get_admissible_evidence(min_confidence=0.75)

        # 프롬프트 구성
        prompt = self._build_prompt(
            verdict=verdict,
            confidence=confidence,
            critical_evidence=critical_evidence,
            admissible_evidence=admissible_evidence,
            fusion_scores=fusion_scores
        )

        # LLM 호출 (inference abstraction layer 사용)
        try:
            import asyncio
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # Already in async context: use sync approach via thread
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as executor:
                        future = executor.submit(
                            asyncio.run,
                            self._provider.chat(
                                model=self.model_name,
                                messages=[{"role": "user", "content": prompt}],
                                temperature=0.3,
                                max_tokens=1000,
                            )
                        )
                        response = future.result(timeout=120)
                else:
                    response = loop.run_until_complete(
                        self._provider.chat(
                            model=self.model_name,
                            messages=[{"role": "user", "content": prompt}],
                            temperature=0.3,
                            max_tokens=1000,
                        )
                    )
            except RuntimeError:
                response = asyncio.run(
                    self._provider.chat(
                        model=self.model_name,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.3,
                        max_tokens=1000,
                    )
                )

            explanation = response.get("message", {}).get("content", "")

            # AI 기본법 제15조 고지 추가
            explanation += self._add_legal_disclaimer()

            logger.info("XAI explanation generated successfully")
            return explanation

        except Exception as e:
            logger.error(f"Failed to generate XAI explanation: {e}")
            return self._generate_fallback_explanation(verdict, confidence, critical_evidence)

    def _build_prompt(
        self,
        verdict: str,
        confidence: float,
        critical_evidence: List[Evidence],
        admissible_evidence: List[Evidence],
        fusion_scores: dict
    ) -> str:
        """
        LLM 프롬프트 구성

        Args:
            verdict: 판정
            confidence: 신뢰도
            critical_evidence: 중요 증거
            admissible_evidence: 신뢰할 수 있는 증거
            fusion_scores: 융합 점수

        Returns:
            프롬프트 문자열
        """
        if self.language == "ko":
            return self._build_korean_prompt(
                verdict, confidence, critical_evidence, admissible_evidence, fusion_scores
            )
        else:
            return self._build_english_prompt(
                verdict, confidence, critical_evidence, admissible_evidence, fusion_scores
            )

    def _build_korean_prompt(
        self,
        verdict: str,
        confidence: float,
        critical_evidence: List[Evidence],
        admissible_evidence: List[Evidence],
        fusion_scores: dict
    ) -> str:
        """한국어 프롬프트 생성"""

        # 증거 포맷팅
        evidence_text = ""
        for idx, evidence in enumerate(critical_evidence, 1):
            evidence_text += f"{idx}. [{evidence.severity}] {evidence.finding} (신뢰도: {evidence.confidence:.1%})\n"

        # 융합 점수 포맷팅
        scores_text = ""
        if fusion_scores:
            for key, value in fusion_scores.items():
                if isinstance(value, (int, float)):
                    scores_text += f"- {key}: {value:.3f}\n"

        prompt = f"""
당신은 딥페이크 탐지 전문가입니다. 다음 분석 결과를 바탕으로 일반인도 이해할 수 있는 설명을 작성하세요.

[분석 결과]
- 최종 판정: {verdict}
- 신뢰도: {confidence:.1%}

[발견된 주요 증거]
{evidence_text if evidence_text else "특이사항 없음"}

[분석 점수]
{scores_text if scores_text else "점수 정보 없음"}

[요구사항]
1. 가장 결정적인 증거를 먼저 언급하세요
2. 전문 용어는 쉬운 설명과 함께 제공하세요
3. 확실한 것과 불확실한 것을 명확히 구분하세요
4. 3-5문장으로 간결하게 작성하세요
5. "~것으로 판단됩니다" 등 정중한 문어체를 사용하세요
6. 신뢰도가 낮으면 불확실성을 명시하세요

설명을 작성해주세요:
"""
        return prompt

    def _build_english_prompt(
        self,
        verdict: str,
        confidence: float,
        critical_evidence: List[Evidence],
        admissible_evidence: List[Evidence],
        fusion_scores: dict
    ) -> str:
        """영어 프롬프트 생성"""

        # Evidence formatting
        evidence_text = ""
        for idx, evidence in enumerate(critical_evidence, 1):
            evidence_text += f"{idx}. [{evidence.severity}] {evidence.finding} (confidence: {evidence.confidence:.1%})\n"

        # Fusion scores formatting
        scores_text = ""
        if fusion_scores:
            for key, value in fusion_scores.items():
                if isinstance(value, (int, float)):
                    scores_text += f"- {key}: {value:.3f}\n"

        prompt = f"""
You are a deepfake detection expert. Based on the following analysis results, provide an explanation that a layperson can understand.

[Analysis Results]
- Final Verdict: {verdict}
- Confidence: {confidence:.1%}

[Key Evidence Found]
{evidence_text if evidence_text else "No anomalies detected"}

[Analysis Scores]
{scores_text if scores_text else "No score information"}

[Requirements]
1. Mention the most decisive evidence first
2. Provide simple explanations for technical terms
3. Clearly distinguish between certain and uncertain findings
4. Write concisely in 3-5 sentences
5. Use formal, professional language
6. If confidence is low, explicitly state the uncertainty

Please provide the explanation:
"""
        return prompt

    def _add_legal_disclaimer(self) -> str:
        """
        AI 기본법 제15조 준수를 위한 법적 고지 추가

        Returns:
            고지 텍스트
        """
        if self.language == "ko":
            return """

---
※ 이 판정은 AI 시스템에 의해 자동으로 생성되었으며, 중요한 결정에 활용하기 전 반드시 전문가의 검토를 거쳐야 합니다.
※ AI 기본법 제15조에 따라 이의 제기 및 설명 요구가 가능합니다.
※ 문의: support@truthlens.ai
"""
        else:
            return """

---
※ This verdict was automatically generated by an AI system and must be reviewed by an expert before being used for important decisions.
※ You have the right to object and request explanation under AI Basic Law Article 15.
※ Contact: support@truthlens.ai
"""

    def _generate_fallback_explanation(
        self,
        verdict: str,
        confidence: float,
        critical_evidence: List[Evidence]
    ) -> str:
        """
        LLM 실패 시 폴백 설명 생성

        Args:
            verdict: 판정
            confidence: 신뢰도
            critical_evidence: 중요 증거

        Returns:
            기본 설명 텍스트
        """
        if self.language == "ko":
            explanation = f"[판정] {verdict} (신뢰도 {confidence:.1%})\n\n"
            explanation += "[주요 근거]\n"

            for idx, evidence in enumerate(critical_evidence, 1):
                explanation += f"{idx}. [{evidence.severity}] {evidence.finding}\n"

            if not critical_evidence:
                explanation += "특이사항이 발견되지 않았습니다.\n"

            explanation += self._add_legal_disclaimer()

        else:
            explanation = f"[Verdict] {verdict} (Confidence: {confidence:.1%})\n\n"
            explanation += "[Key Evidence]\n"

            for idx, evidence in enumerate(critical_evidence, 1):
                explanation += f"{idx}. [{evidence.severity}] {evidence.finding}\n"

            if not critical_evidence:
                explanation += "No anomalies were detected.\n"

            explanation += self._add_legal_disclaimer()

        return explanation

    async def generate_korean_report(
        self,
        verdict: str,
        confidence: float,
        evidence_chain: EvidenceChain,
        fusion_scores: dict,
        report_type: str = "full"
    ) -> Dict[str, str]:
        """
        한국어 상세 보고서 생성 (Qwen2.5 사용)
        
        Args:
            verdict: 판정
            confidence: 신뢰도
            evidence_chain: 증거 체인
            fusion_scores: 융합 점수
            report_type: 보고서 타입 ("summary", "detailed", "full")
            
        Returns:
            한국어 보고서 섹션들
        """
        if not self.korean_reporter:
            logger.warning("Korean reporter not available, using fallback")
            return {}
        
        try:
            # 분석 결과 포맷
            analysis_result = {
                "verdict": verdict,
                "confidence": confidence,
                "fusion_scores": fusion_scores,
                "evidence": [e.to_dict() for e in evidence_chain.evidence_items],
                "details": {}
            }
            
            # Korean reporter로 보고서 생성
            korean_report = await self.korean_reporter.generate_report(
                analysis_result,
                report_type=report_type
            )
            
            logger.info(f"Korean report generated: {len(korean_report)} sections")
            return korean_report
            
        except Exception as e:
            logger.error(f"Failed to generate Korean report: {e}")
            return {}
    
    def generate_structured_report(
        self,
        verdict: str,
        confidence: float,
        evidence_chain: EvidenceChain,
        fusion_scores: dict,
        metadata: dict
    ) -> dict:
        """
        구조화된 보고서 생성 (법정 증거용)

        Args:
            verdict: 판정
            confidence: 신뢰도
            evidence_chain: 증거 체인
            fusion_scores: 융합 점수
            metadata: 추가 메타데이터

        Returns:
            구조화된 보고서 dict
        """
        explanation = self.generate_explanation(verdict, confidence, evidence_chain, fusion_scores)

        report = {
            "report_id": str(uuid.uuid4()),
            "generated_at": datetime.now().isoformat(),
            "language": self.language,

            # 판정
            "verdict": {
                "decision": verdict,
                "confidence": confidence,
                "explanation": explanation
            },

            # 증거
            "evidence": {
                "chain_id": evidence_chain.chain_id,
                "chain_hash": evidence_chain.compute_chain_hash(),
                "total_count": len(evidence_chain.evidence_items),
                "critical_count": len(evidence_chain.get_critical_evidence()),
                "admissible_count": len(evidence_chain.get_admissible_evidence()),
                "items": [e.to_dict() for e in evidence_chain.evidence_items]
            },

            # 분석 점수
            "analysis_scores": fusion_scores,

            # 메타데이터
            "metadata": metadata,

            # 법적 정보
            "legal": {
                "ai_basic_law_compliance": True,
                "article": "AI 기본법 제15조",
                "rights": [
                    "설명 요구권",
                    "이의 제기권",
                    "인간 검토 요청권"
                ],
                "contact": "support@truthlens.ai"
            }
        }

        return report


# 편의 함수
def create_evidence_chain() -> EvidenceChain:
    """
    새로운 증거 체인 생성

    Returns:
        EvidenceChain 인스턴스
    """
    return EvidenceChain()


def create_explainer(language: str = "ko") -> XAIExplainer:
    """
    XAI 설명 생성기 생성

    Args:
        language: 언어 (ko 또는 en)

    Returns:
        XAIExplainer 인스턴스
    """
    return XAIExplainer(language=language)


if __name__ == "__main__":
    # 테스트
    import asyncio

    async def test_xai():
        # 증거 체인 생성
        evidence_chain = create_evidence_chain()

        # 증거 추가
        evidence_chain.add_evidence(
            category="biological",
            severity="CRITICAL",
            finding="눈 깜빡임이 전혀 감지되지 않음",
            confidence=0.98,
            method="MediaPipe EAR Analysis",
            raw_data={"blink_count": 0, "video_duration": 30}
        )

        evidence_chain.add_evidence(
            category="biological",
            severity="HIGH",
            finding="rPPG 심박 신호 품질 매우 낮음 (SNR: -3.45dB)",
            confidence=0.87,
            method="CHROM rPPG Algorithm",
            raw_data={"snr": -3.45, "heart_rate": 0}
        )

        # 설명 생성
        explainer = create_explainer(language="ko")

        explanation = explainer.generate_explanation(
            verdict="FAKE",
            confidence=0.873,
            evidence_chain=evidence_chain,
            fusion_scores={"visual": 0.65, "audio": 0.72, "biological": 0.95}
        )

        print("=== XAI 설명 ===")
        print(explanation)

        # 구조화된 보고서
        report = explainer.generate_structured_report(
            verdict="FAKE",
            confidence=0.873,
            evidence_chain=evidence_chain,
            fusion_scores={"visual": 0.65, "audio": 0.72, "biological": 0.95},
            metadata={"filename": "test_video.mp4", "duration": 30}
        )

        print("\n=== 구조화된 보고서 ===")
        print(json.dumps(report, indent=2, ensure_ascii=False))

    # asyncio.run(test_xai())
    print("XAI Explainer module loaded successfully")
