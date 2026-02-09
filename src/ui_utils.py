"""
ui_utils.py - Gradio UI 유틸리티 함수

탐지 결과를 UI 친화적인 형식으로 변환하고 시각화하는 함수들
"""
from typing import Dict, Any, List, Tuple
import pandas as pd
from datetime import datetime


def format_detection_result(result: Dict[str, Any]) -> Tuple[str, str, str]:
    """
    탐지 결과를 UI 친화적 형식으로 변환

    Args:
        result: TruthLensDeepfakeDetector.detect()의 반환값

    Returns:
        (판정 텍스트, 신뢰도 텍스트, 색상 코드)
    """
    verdict = result.get("verdict", "UNCERTAIN")
    confidence = result.get("confidence", 0.0)

    # 판정에 따른 색상 코드
    color_map = {
        "REAL": "#22c55e",     # 녹색
        "FAKE": "#ef4444",     # 빨강
        "UNCERTAIN": "#f59e0b" # 주황
    }

    # 한국어 판정 텍스트
    verdict_text_map = {
        "REAL": "진짜 (REAL)",
        "FAKE": "딥페이크 (FAKE)",
        "UNCERTAIN": "불확실 (UNCERTAIN)"
    }

    verdict_text = verdict_text_map.get(verdict, verdict)
    confidence_text = f"{confidence * 100:.1f}%"
    color = color_map.get(verdict, "#6b7280")

    return verdict_text, confidence_text, color


def create_confidence_html(verdict: str, confidence: float) -> str:
    """
    판정 결과를 HTML 카드로 생성

    Args:
        verdict: 판정 결과
        confidence: 신뢰도 (0.0-1.0)

    Returns:
        HTML 문자열
    """
    verdict_text, confidence_text, color = format_detection_result({
        "verdict": verdict,
        "confidence": confidence
    })

    # 진행 바 너비 계산
    bar_width = int(confidence * 100)

    html = f"""
    <div style="padding: 20px; border-radius: 10px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; margin: 10px 0;">
        <h2 style="margin: 0 0 10px 0; font-size: 24px;">판정 결과</h2>
        <div style="background: rgba(255,255,255,0.2); padding: 15px; border-radius: 8px; margin: 10px 0;">
            <div style="font-size: 32px; font-weight: bold; color: {color}; margin-bottom: 10px;">
                {verdict_text}
            </div>
            <div style="font-size: 18px; margin-bottom: 5px;">
                신뢰도: {confidence_text}
            </div>
            <div style="background: rgba(255,255,255,0.3); height: 20px; border-radius: 10px; overflow: hidden;">
                <div style="background: {color}; height: 100%; width: {bar_width}%; transition: width 0.5s ease;"></div>
            </div>
        </div>
    </div>
    """

    return html


def create_analysis_scores_html(fusion_scores: Dict[str, float]) -> str:
    """
    각 분석 모듈별 점수를 HTML로 생성

    Args:
        fusion_scores: 융합 점수 딕셔너리

    Returns:
        HTML 문자열
    """
    html = """
    <div style="padding: 20px; border: 2px solid #e5e7eb; border-radius: 10px; margin: 10px 0;">
        <h3 style="margin: 0 0 15px 0; color: #1f2937;">분석 모듈별 점수</h3>
    """

    module_names = {
        "visual": "시각적 분석",
        "audio": "오디오 분석",
        "biological": "생체신호 분석",
        "final": "종합 점수"
    }

    for key, score in fusion_scores.items():
        if key == "final":
            continue

        module_name = module_names.get(key, key)
        # numpy 타입을 float로 변환 (안전장치)
        try:
            score_float = float(score)
        except (TypeError, ValueError):
            score_float = 0.0
        score_percent = score_float * 100

        # 색상 그라디언트 (낮을수록 녹색, 높을수록 빨강)
        if score_float < 0.35:
            color = "#22c55e"
        elif score_float < 0.65:
            color = "#f59e0b"
        else:
            color = "#ef4444"

        html += f"""
        <div style="margin: 10px 0;">
            <div style="display: flex; justify-content: space-between; margin-bottom: 5px;">
                <span style="font-weight: 500;">{module_name}</span>
                <span style="font-weight: bold; color: {color};">{score_percent:.1f}%</span>
            </div>
            <div style="background: #e5e7eb; height: 10px; border-radius: 5px; overflow: hidden;">
                <div style="background: {color}; height: 100%; width: {score_percent}%; transition: width 0.5s ease;"></div>
            </div>
        </div>
        """

    html += "</div>"
    return html


def generate_evidence_html(evidence: List[Dict[str, Any]], explanation: str) -> str:
    """
    증거 체인을 HTML로 포맷팅

    Args:
        evidence: 증거 리스트
        explanation: XAI 설명 텍스트

    Returns:
        HTML 문자열
    """
    html = """
    <div style="padding: 20px; border: 2px solid #e5e7eb; border-radius: 10px; margin: 10px 0;">
        <h3 style="margin: 0 0 15px 0; color: #1f2937;">증거 체인 및 설명</h3>
    """

    # 설명 텍스트
    if explanation:
        html += f"""
        <div style="background: #f9fafb; padding: 15px; border-radius: 8px; margin-bottom: 15px; border-left: 4px solid #3b82f6;">
            <div style="white-space: pre-wrap; line-height: 1.6;">{explanation}</div>
        </div>
        """

    # 증거 목록
    if evidence:
        html += "<h4 style='margin: 15px 0 10px 0; color: #4b5563;'>발견된 이상 징후</h4>"

        severity_colors = {
            "HIGH": "#ef4444",
            "MEDIUM": "#f59e0b",
            "LOW": "#3b82f6"
        }

        for ev in evidence:
            severity = ev.get("severity", "MEDIUM")
            finding = ev.get("finding", "")
            ev_type = ev.get("type", "")

            color = severity_colors.get(severity, "#6b7280")

            html += f"""
            <div style="background: #f9fafb; padding: 12px; border-radius: 6px; margin: 8px 0; border-left: 4px solid {color};">
                <div style="display: flex; align-items: center; gap: 10px;">
                    <span style="background: {color}; color: white; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: bold;">
                        {severity}
                    </span>
                    <span style="color: #6b7280; font-size: 12px;">[{ev_type}]</span>
                </div>
                <div style="margin-top: 8px; color: #1f2937;">
                    {finding}
                </div>
            </div>
            """
    else:
        html += """
        <div style="background: #f0fdf4; padding: 15px; border-radius: 8px; border-left: 4px solid #22c55e; color: #166534;">
            주요 이상 징후가 발견되지 않았습니다.
        </div>
        """

    html += "</div>"
    return html


def create_details_dataframe(details: Dict[str, Any]) -> pd.DataFrame:
    """
    상세 분석 결과를 DataFrame으로 변환

    Args:
        details: 상세 분석 정보

    Returns:
        pandas DataFrame
    """
    rows = []

    # 시각적 분석
    if visual := details.get("visual"):
        if not visual.get("skipped"):
            rows.append({
                "분석 모듈": "시각적 분석",
                "메트릭": "평균 라플라시안 분산",
                "값": f"{visual.get('average_laplacian', 0):.2f}",
                "상태": "의심스러움" if visual.get("is_suspicious") else "정상"
            })
            rows.append({
                "분석 모듈": "시각적 분석",
                "메트릭": "얼굴 검출율",
                "값": f"{visual.get('face_detection_rate', 0) * 100:.1f}%",
                "상태": "정상" if visual.get('face_detection_rate', 0) > 0.5 else "의심스러움"
            })

    # 오디오 분석
    if audio := details.get("audio"):
        if not audio.get("skipped"):
            rows.append({
                "분석 모듈": "오디오 분석",
                "메트릭": "MFCC 표준편차",
                "값": f"{audio.get('mfcc_std', 0):.2f}",
                "상태": "의심스러움" if audio.get("is_suspicious") else "정상"
            })
            rows.append({
                "분석 모듈": "오디오 분석",
                "메트릭": "ZCR 표준편차",
                "값": f"{audio.get('zcr_std', 0):.4f}",
                "상태": "정상" if audio.get('zcr_std', 0) > 0.02 else "의심스러움"
            })

    # 생체신호 분석
    if bio := details.get("biological"):
        if not bio.get("skipped"):
            if eye_blink := bio.get("eye_blink"):
                rows.append({
                    "분석 모듈": "생체신호 분석",
                    "메트릭": "눈 깜빡임 빈도",
                    "값": f"{eye_blink.get('blink_rate', 0):.1f} 회/분",
                    "상태": "정상" if eye_blink.get("is_normal_rate") else "비정상"
                })

            if rppg := bio.get("rppg"):
                rows.append({
                    "분석 모듈": "생체신호 분석",
                    "메트릭": "심박수 (rPPG)",
                    "값": f"{rppg.get('heart_rate', 0):.1f} BPM",
                    "상태": "유효함" if rppg.get("is_valid") else "유효하지 않음"
                })
                rows.append({
                    "분석 모듈": "생체신호 분석",
                    "메트릭": "신호 품질 (SNR)",
                    "값": f"{rppg.get('snr', 0):.2f} dB",
                    "상태": "양호" if rppg.get("snr", 0) > -2.5 else "불량"
                })

    return pd.DataFrame(rows) if rows else pd.DataFrame(columns=["분석 모듈", "메트릭", "값", "상태"])


def create_batch_results_dataframe(batch_results: List[Dict[str, Any]]) -> pd.DataFrame:
    """
    배치 처리 결과를 DataFrame으로 변환

    Args:
        batch_results: 배치 결과 리스트

    Returns:
        pandas DataFrame
    """
    rows = []

    for idx, result in enumerate(batch_results):
        filename = result.get("filename", f"File {idx+1}")
        verdict = result.get("verdict", "UNCERTAIN")
        confidence = result.get("confidence", 0.0)

        # 한국어 판정
        verdict_map = {
            "REAL": "진짜",
            "FAKE": "딥페이크",
            "UNCERTAIN": "불확실"
        }

        rows.append({
            "파일명": filename,
            "판정": verdict_map.get(verdict, verdict),
            "신뢰도": f"{confidence * 100:.1f}%",
            "처리시간": result.get("processing_time", "N/A"),
            "상태": "완료" if result.get("success") else "오류"
        })

    return pd.DataFrame(rows)


def format_timestamp() -> str:
    """현재 타임스탬프를 포맷팅"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def create_system_info_markdown() -> str:
    """시스템 정보를 마크다운으로 생성"""
    return """
# TruthLens DeepFake Detection System v1.0.0

## 시스템 개요
**LangGraph + CrewAI + Ollama** 기반 멀티에이전트 딥페이크 탐지 시스템입니다.
7개 탐지 에이전트와 4개 ADAG Red Team 모듈이 Red Team-Blue Team 피드백 루프로 연동되어,
탐지 성능을 지속적으로 강화합니다.

---

## Blue Team — 탐지 모듈 (7개 에이전트)

### 1. 생체신호 분석 (BiologicalSignalDetector)
- **rPPG (Remote Photoplethysmography)**: 얼굴 영상에서 FFT 기반 심박 신호 추출
  - 정상 범위: 42-180 BPM / SNR 기준: 진짜 -1.97dB, 딥페이크 -3.35dB
- **눈 깜빡임 분석**: MediaPipe 랜드마크 기반 생리학적 정상 범위 검증
  - 빈도 15-20회/분, 간격 2-10초, 지속시간 100-400ms
- **HRV 분석**: 심박 변이도 + 시선 추적

### 2. 시각적 포렌식 (VLMAnalyzer)
- **VLM 분석**: llava-next 기반 시각적 아티팩트 탐지
- **얼굴 조작 탐지**: Face Swap, Face2Face 등 조작 기법 식별
- 모드: primary(정확도), high_precision, fast
- 폴백: OpenCVFallbackAnalyzer

### 3. 오디오/A-V 동기화 분석 (AVSyncAnalyzer)
- **립싱크 검증**: MediaPipe Face Mesh + Librosa 오디오 에너지 상관분석
- **화자 일관성**: Resemblyzer 음성 임베딩 기반 화자 동일성 검증
- **음성 복제 탐지**: MFCC, ZCR 기반 TTS/복제 음성 식별

### 4. SynthID / AI 워터마크 탐지 (SynthIDDetector)
- DCT 주파수 분석 + 스테가노그래피 검출
- 지원 모델: Stable Diffusion, Midjourney, DALL-E, SynthID
- 엔트로피 기반 AI 생성물 식별

### 5. OCR / 문서 분석 (OCRAnalyzer)
- **PaddleOCR** 기반 텍스트 추출 및 조작 탐지
- 자막 변조 검출, 문서 위조 감지
- 프레임 간 텍스트 시간적 일관성 검증

### 6. 텍스트 포렌식 (TextForensics)
- AI 생성 텍스트 탐지 (ChatGPT, LLM 출력물 식별)
- 문법 오류 패턴, 문맥 이상 탐지
- 폰트 일관성 분석
- Transformers pipeline 기반

### 7. 교차 모달 검증 (CrossModalVerifier)
- **Audio-Text**: Whisper 전사 vs. 자막 일치성 검증
- **Visual-Text**: 영상 내용 vs. 텍스트 일관성
- **Temporal**: 프레임 간 시간적 텍스트 일관성
- SequenceMatcher 유사도 분석

---

## Red Team — ADAG 적대적 테스트 (4개 모듈)

| ADAG 모듈 | 대상 탐지 에이전트 | 기능 |
|-----------|-------------------|------|
| BiologicalSignalInjector | rPPG Agent | rPPG 심박/눈 깜빡임 신호 주입 |
| GANFingerprintDisruptor | Visual Forensics | FFT 마스킹, Camera ISP 시뮬레이션, JPEG 자연화 |
| TemporalConsistencyManipulator | Temporal Agent | 마이크로 모션, 모션 블러, 조명 동기화 |
| TextHumanizer | Document Agent | 통계적 노이즈, 오타 주입, 스타일 변형 |

- **DER** (Detection Evasion Rate): 탐지 우회율 측정
- **QDI** (Quality Degradation Index): SSIM/PSNR 기반 품질 저하 평가
- DER 매트릭스: 여러 강도(0.01~0.05)에서 자동 반복 테스트

---

## 인프라 모듈

### 콘텐츠 출처 추적 (C2PAAnalyzer)
- C2PA 표준 메타데이터 검증 (Adobe/Microsoft/BBC)
- 원본 출처, 편집 이력, 생성자 정보 추출

### 포렌식 추적 (ForensicTracker)
- EXIF 메타데이터 분석, 장치 핑거프린팅
- 해시 기반 파일 추적, 네트워크 정보 분석
- 유포자 추적 리포트 생성

### XAI 설명 생성 (EvidenceChain)
- **AI 기본법 제15조** 준수: 판단 근거 설명 의무
- 증거 체인 구성 (CRITICAL / HIGH / MEDIUM / LOW)
- SHA256 해시 기반 법적 증거 무결성 보장
- KoreanReporter (Qwen2.5) 연동 한국어 리포트

### 감사 로거 (AuditLogger)
- 불변 감사 기록, SHA256 위변조 방지
- 모든 탐지 판정에 대한 완전한 추적성 보장

### 실시간 스트림 탐지 (StreamDetector)
- 슬라이딩 윈도우 방식 (기본 90프레임 / 3초 @30fps)
- 실시간 통계 추적

### 엣지 최적화 (EdgeDetector)
- ONNX Runtime 기반 경량 추론
- INT8 양자화 지원

### 퓨샷 학습 (FewShotLearner)
- Prototypical Networks 기반
- 최소 샘플로 새로운 딥페이크 기법 적응

### 앙상블 모델 (EnsembleModels)
- 다중 탐지기 예측 결합, 가중 투표

---

## 지원 미디어 형식
- **비디오**: MP4, AVI, MOV, MKV, WebM, FLV
- **이미지**: JPG, PNG, BMP, GIF, WebP
- **오디오**: MP3, WAV, FLAC, AAC, OGG
- **URL**: YouTube, Twitter/X, Facebook, Instagram, TikTok, Vimeo 등 1000+ 플랫폼 (yt-dlp)

## 사용 방법
1. **단일 분석**: 파일 업로드 또는 URL 입력 → '분석 시작'
2. **배치 분석**: 여러 파일/URL 일괄 분석
3. **ADAG 미디어 테스트**: 이미지/비디오에 적대적 교란 적용 + DER 매트릭스
4. **ADAG 텍스트 테스트**: AI 텍스트 인간화 + Before/After 비교
5. 결과: 판정(REAL/FAKE/UNCERTAIN), 증거 체인, 추적 리포트, JSON 원본 확인

## 주의사항
- 대용량 비디오는 처리 시간이 오래 걸릴 수 있습니다
- 최상의 결과를 위해 고화질 미디어를 사용하세요
- 이 시스템은 참고용이며, 최종 판단은 전문가와 함께 하시기 바랍니다
"""
