"""
korean_reporter.py - Korean Report Generation using Qwen2.5

한국어 딥페이크 분석 리포트 생성 모듈
Qwen2.5를 활용하여 상세한 한국어 분석 보고서 생성
하이브리드 추론: Ollama (dev) ↔ vLLM (production) via INFERENCE_ENGINE env var
"""

import asyncio
from typing import Dict, Any, List, Optional
from loguru import logger
from pathlib import Path
import yaml

from core.inference_client import get_inference_provider, get_current_engine


class KoreanReporter:
    """
    Qwen2.5 기반 한국어 리포트 생성기

    딥페이크 분석 결과를 한국어로 상세하게 설명하는 보고서 생성
    하이브리드 추론 엔진 지원 (Ollama/vLLM)
    """

    def __init__(self, model_name: str = "qwen2.5:7b"):
        """
        Args:
            model_name: 사용할 모델 이름 (Ollama 또는 HuggingFace 형식)
        """
        self.model_name = model_name
        self._provider = get_inference_provider()
        self.templates = self._load_templates()
        logger.info(f"KoreanReporter initialized: model={model_name}, engine={get_current_engine()}")
        
    def _load_templates(self) -> Dict[str, str]:
        """한국어 리포트 템플릿 로드"""
        template_path = Path(__file__).parent.parent / "config" / "report_templates_ko.yaml"
        
        if template_path.exists():
            with open(template_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        else:
            logger.warning(f"Template file not found: {template_path}, using defaults")
            return self._get_default_templates()
    
    def _get_default_templates(self) -> Dict[str, str]:
        """기본 한국어 템플릿"""
        return {
            "system_prompt": """당신은 딥페이크 탐지 전문가입니다. 
분석 결과를 일반인도 이해할 수 있도록 명확하고 상세한 한국어로 설명해주세요.
전문 용어는 쉬운 말로 풀어서 설명하고, 증거를 논리적으로 제시하세요.""",
            
            "executive_summary": """다음 딥페이크 분석 결과를 바탕으로 **요약 보고서**를 작성하세요:

판정: {verdict}
신뢰도: {confidence}%

**요구사항:**
1. 3-5문장으로 핵심 내용 요약
2. 일반인이 이해할 수 있는 쉬운 표현 사용
3. 가장 중요한 발견사항 강조

분석 데이터:
{analysis_data}""",
            
            "detailed_findings": """다음 딥페이크 분석 결과를 바탕으로 **상세 분석 보고서**를 작성하세요:

**분석 결과:**
- 시각적 분석: {visual_score}
- 오디오 분석: {audio_score}
- 생체신호 분석: {biological_score}
- 최종 점수: {final_score}

**증거 목록:**
{evidence_list}

**요구사항:**
1. 각 분석 모듈별로 발견사항 설명
2. 증거의 중요도 순으로 정리
3. 전문 용어는 괄호 안에 쉬운 설명 추가
4. 마크다운 형식으로 작성 (제목, 목록, 강조 사용)

상세 데이터:
{detailed_data}""",
            
            "evidence_chain": """다음 증거들을 바탕으로 **증거 체인 분석**을 작성하세요:

{evidence_items}

**요구사항:**
1. 증거들 간의 논리적 연결 설명
2. 각 증거가 최종 판정에 어떻게 기여하는지 설명
3. 상충되는 증거가 있다면 어떻게 해석했는지 설명
4. 번호 매긴 목록으로 작성""",
            
            "recommendations": """다음 분석 결과를 바탕으로 **권장사항**을 작성하세요:

판정: {verdict}
신뢰도: {confidence}%
주요 발견: {key_findings}

**요구사항:**
1. 사용자가 취해야 할 구체적인 조치 제안
2. 추가 검증이 필요한 경우 그 방법 설명
3. 주의사항 및 한계점 명시
4. 3-5개의 실행 가능한 권장사항 제시"""
        }
    
    async def generate_report(
        self,
        analysis_result: Dict[str, Any],
        report_type: str = "full"
    ) -> Dict[str, str]:
        """
        한국어 분석 보고서 생성
        
        Args:
            analysis_result: 딥페이크 분석 결과
            report_type: 보고서 타입 ("summary", "detailed", "full")
            
        Returns:
            Dict containing report sections in Korean
        """
        if not self._provider:
            logger.error("Inference provider not available")
            return self._generate_fallback_report(analysis_result)
        
        try:
            report = {}
            
            # 1. 요약 보고서
            if report_type in ["summary", "full"]:
                report["executive_summary"] = await self._generate_executive_summary(analysis_result)
            
            # 2. 상세 분석
            if report_type in ["detailed", "full"]:
                report["detailed_findings"] = await self._generate_detailed_findings(analysis_result)
            
            # 3. 증거 체인
            if report_type == "full":
                report["evidence_chain"] = await self._generate_evidence_chain(analysis_result)
                report["recommendations"] = await self._generate_recommendations(analysis_result)
            
            return report
            
        except Exception as e:
            logger.error(f"Failed to generate Korean report: {e}")
            return self._generate_fallback_report(analysis_result)
    
    async def _generate_executive_summary(self, result: Dict[str, Any]) -> str:
        """요약 보고서 생성"""
        prompt = self.templates["executive_summary"].format(
            verdict=result.get("verdict", "UNCERTAIN"),
            confidence=f"{result.get('confidence', 0) * 100:.1f}",
            analysis_data=self._format_analysis_data(result)
        )
        
        response = await self._provider.chat(
            model=self.model_name,
            messages=[
                {"role": "system", "content": self.templates["system_prompt"]},
                {"role": "user", "content": prompt}
            ]
        )

        return response['message']['content']
    
    async def _generate_detailed_findings(self, result: Dict[str, Any]) -> str:
        """상세 분석 보고서 생성"""
        fusion_scores = result.get("fusion_scores", {})
        
        prompt = self.templates["detailed_findings"].format(
            visual_score=f"{fusion_scores.get('visual', 0):.3f}",
            audio_score=f"{fusion_scores.get('audio', 0):.3f}",
            biological_score=f"{fusion_scores.get('biological', 0):.3f}",
            final_score=f"{fusion_scores.get('final', 0):.3f}",
            evidence_list=self._format_evidence_list(result.get("evidence", [])),
            detailed_data=self._format_detailed_data(result)
        )
        
        response = await self._provider.chat(
            model=self.model_name,
            messages=[
                {"role": "system", "content": self.templates["system_prompt"]},
                {"role": "user", "content": prompt}
            ]
        )

        return response['message']['content']
    
    async def _generate_evidence_chain(self, result: Dict[str, Any]) -> str:
        """증거 체인 분석 생성"""
        evidence_items = result.get("evidence", [])
        formatted_evidence = "\n\n".join([
            f"**증거 {i+1}** [{ev.get('severity', 'INFO')}]\n"
            f"발견사항: {ev.get('finding', 'N/A')}\n"
            f"모듈: {ev.get('source', 'Unknown')}"
            for i, ev in enumerate(evidence_items)
        ])
        
        prompt = self.templates["evidence_chain"].format(
            evidence_items=formatted_evidence
        )
        
        response = await self._provider.chat(
            model=self.model_name,
            messages=[
                {"role": "system", "content": self.templates["system_prompt"]},
                {"role": "user", "content": prompt}
            ]
        )

        return response['message']['content']
    
    async def _generate_recommendations(self, result: Dict[str, Any]) -> str:
        """권장사항 생성"""
        # 주요 발견사항 추출
        evidence = result.get("evidence", [])
        key_findings = [ev.get("finding", "") for ev in evidence[:3]]  # 상위 3개
        
        prompt = self.templates["recommendations"].format(
            verdict=result.get("verdict", "UNCERTAIN"),
            confidence=f"{result.get('confidence', 0) * 100:.1f}",
            key_findings="\n".join([f"- {finding}" for finding in key_findings])
        )
        
        response = await self._provider.chat(
            model=self.model_name,
            messages=[
                {"role": "system", "content": self.templates["system_prompt"]},
                {"role": "user", "content": prompt}
            ]
        )

        return response['message']['content']
    
    def _format_analysis_data(self, result: Dict[str, Any]) -> str:
        """분석 데이터를 텍스트로 포맷"""
        fusion_scores = result.get("fusion_scores", {})
        details = result.get("details", {})
        
        data = f"""
융합 점수:
- 시각적: {fusion_scores.get('visual', 0):.3f}
- 오디오: {fusion_scores.get('audio', 0):.3f}
- 생체신호: {fusion_scores.get('biological', 0):.3f}
- 최종: {fusion_scores.get('final', 0):.3f}

주요 메트릭:
"""
        for key, value in details.items():
            if isinstance(value, (int, float)):
                data += f"- {key}: {value}\n"
        
        return data.strip()
    
    def _format_evidence_list(self, evidence: List[Dict]) -> str:
        """증거 목록을 텍스트로 포맷"""
        if not evidence:
            return "증거 없음"
        
        formatted = []
        for i, ev in enumerate(evidence, 1):
            severity = ev.get("severity", "INFO")
            finding = ev.get("finding", "N/A")
            formatted.append(f"{i}. [{severity}] {finding}")
        
        return "\n".join(formatted)
    
    def _format_detailed_data(self, result: Dict[str, Any]) -> str:
        """상세 데이터를 텍스트로 포맷"""
        details = result.get("details", {})
        
        formatted = []
        for module, metrics in details.items():
            if isinstance(metrics, dict):
                formatted.append(f"\n**{module}:**")
                for key, value in metrics.items():
                    formatted.append(f"  - {key}: {value}")
        
        return "\n".join(formatted)
    
    def _generate_fallback_report(self, result: Dict[str, Any]) -> Dict[str, str]:
        """Ollama 사용 불가 시 기본 한국어 보고서 생성"""
        verdict = result.get("verdict", "UNCERTAIN")
        confidence = result.get("confidence", 0) * 100
        
        verdict_ko = {
            "REAL": "진짜",
            "FAKE": "딥페이크",
            "UNCERTAIN": "불확실"
        }.get(verdict, "알 수 없음")
        
        return {
            "executive_summary": f"""
## 요약

분석 결과, 이 미디어는 **{verdict_ko}**로 판정되었습니다 (신뢰도: {confidence:.1f}%).

주요 발견사항:
{self._format_evidence_list(result.get('evidence', []))}
""",
            "detailed_findings": f"""
## 상세 분석

### 융합 점수
{self._format_analysis_data(result)}

### 증거
{self._format_evidence_list(result.get('evidence', []))}
""",
            "recommendations": f"""
## 권장사항

1. 신뢰도가 {confidence:.1f}%이므로, {'추가 검증을 권장합니다' if confidence < 80 else '높은 확신을 가질 수 있습니다'}.
2. 전문가의 2차 검토를 받으시기 바랍니다.
3. 원본 소스를 확인하여 진위를 검증하세요.
"""
        }


async def main():
    """테스트 함수"""
    reporter = KoreanReporter()
    
    # 샘플 분석 결과
    sample_result = {
        "verdict": "FAKE",
        "confidence": 0.853,
        "fusion_scores": {
            "visual": 0.750,
            "audio": 0.600,
            "biological": 0.850,
            "final": 0.767
        },
        "evidence": [
            {
                "severity": "CRITICAL",
                "finding": "눈 깜빡임이 감지되지 않음",
                "source": "biological_agent"
            },
            {
                "severity": "HIGH",
                "finding": "rPPG 신호 SNR이 임계값 이하",
                "source": "biological_agent"
            },
            {
                "severity": "MEDIUM",
                "finding": "영상 품질 저하 감지",
                "source": "visual_agent"
            }
        ],
        "details": {
            "biological": {
                "blink_count": 0,
                "rppg_snr": -3.35,
                "heart_rate": 0
            },
            "visual": {
                "blur_score": 45.2,
                "compression_artifacts": 0.67
            }
        }
    }
    
    print("Generating Korean report...")
    report = await reporter.generate_report(sample_result, report_type="full")
    
    print("\n=== 요약 보고서 ===")
    print(report.get("executive_summary", "N/A"))
    
    print("\n=== 상세 분석 ===")
    print(report.get("detailed_findings", "N/A"))
    
    print("\n=== 증거 체인 ===")
    print(report.get("evidence_chain", "N/A"))
    
    print("\n=== 권장사항 ===")
    print(report.get("recommendations", "N/A"))


if __name__ == "__main__":
    asyncio.run(main())
