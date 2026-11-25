"""
ui_gradio.py - TruthLens 딥페이크 탐지 Gradio UI

사용자 친화적인 웹 인터페이스 제공
"""
import asyncio
import os
import time
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any
import gradio as gr
from loguru import logger
import pandas as pd
import json

from main import TruthLensDeepfakeDetector
from ui_utils import (
    create_confidence_html,
    create_analysis_scores_html,
    generate_evidence_html,
    create_details_dataframe,
    create_batch_results_dataframe,
    format_timestamp,
    create_system_info_markdown
)


# 전역 detector 인스턴스
detector = None


def get_detector() -> TruthLensDeepfakeDetector:
    """Detector 싱글톤 인스턴스 반환"""
    global detector
    if detector is None:
        logger.info("Initializing TruthLensDeepfakeDetector...")
        detector = TruthLensDeepfakeDetector()
    return detector


async def analyze_single_file(
    file_path: Optional[str],
    progress=gr.Progress()
) -> Tuple[str, str, str, pd.DataFrame, str]:
    """
    단일 파일 분석 함수

    Args:
        file_path: 업로드된 파일 경로
        progress: Gradio Progress 객체

    Returns:
        (판정 HTML, 점수 HTML, 증거 HTML, 상세 DataFrame, JSON 데이터)
    """
    if file_path is None:
        return (
            "<div style='padding: 20px; color: #ef4444;'>파일을 업로드해주세요.</div>",
            "",
            "",
            pd.DataFrame(),
            "{}"
        )

    try:
        progress(0, desc="파일 로딩 중...")
        logger.info(f"Analyzing file: {file_path}")

        # Detector 인스턴스 가져오기
        detector_instance = get_detector()

        progress(0.2, desc="전처리 중...")

        # 분석 실행
        result = await detector_instance.detect(file_path, media_type="auto")

        progress(0.9, desc="결과 생성 중...")

        # UI 컴포넌트 생성
        verdict = result.get("verdict", "UNCERTAIN")
        confidence = result.get("confidence", 0.0)
        fusion_scores = result.get("fusion_scores", {})
        evidence = result.get("evidence", [])
        explanation = result.get("explanation", "")
        details = result.get("details", {})

        # HTML 생성
        confidence_html = create_confidence_html(verdict, confidence)
        scores_html = create_analysis_scores_html(fusion_scores)
        evidence_html = generate_evidence_html(evidence, explanation)

        # DataFrame 생성
        details_df = create_details_dataframe(details)

        # JSON 데이터 (다운로드용)
        json_data = json.dumps(result, indent=2, ensure_ascii=False)

        progress(1.0, desc="완료!")

        logger.info(f"Analysis complete: {verdict} ({confidence:.2f})")

        return (
            confidence_html,
            scores_html,
            evidence_html,
            details_df,
            json_data
        )

    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        error_html = f"""
        <div style="padding: 20px; background: #fee2e2; border: 2px solid #ef4444; border-radius: 10px; color: #991b1b;">
            <h3 style="margin: 0 0 10px 0;">분석 오류</h3>
            <p>{str(e)}</p>
        </div>
        """
        return (error_html, "", "", pd.DataFrame(), "{}")


async def analyze_batch_files(
    files: List[str],
    progress=gr.Progress()
) -> Tuple[pd.DataFrame, str]:
    """
    배치 파일 분석 함수

    Args:
        files: 업로드된 파일 경로 리스트
        progress: Gradio Progress 객체

    Returns:
        (결과 DataFrame, 상세 JSON)
    """
    if not files:
        return (pd.DataFrame(), "[]")

    try:
        detector_instance = get_detector()
        batch_results = []

        total_files = len(files)

        for idx, file_path in enumerate(files):
            progress((idx / total_files), desc=f"처리 중: {idx+1}/{total_files}")

            filename = Path(file_path).name
            start_time = time.time()

            try:
                result = await detector_instance.detect(file_path, media_type="auto")

                processing_time = time.time() - start_time

                batch_results.append({
                    "filename": filename,
                    "verdict": result.get("verdict", "UNCERTAIN"),
                    "confidence": result.get("confidence", 0.0),
                    "processing_time": f"{processing_time:.1f}초",
                    "success": True,
                    "full_result": result
                })

            except Exception as e:
                logger.error(f"Failed to analyze {filename}: {e}")
                batch_results.append({
                    "filename": filename,
                    "verdict": "ERROR",
                    "confidence": 0.0,
                    "processing_time": "N/A",
                    "success": False,
                    "error": str(e)
                })

        progress(1.0, desc="배치 처리 완료!")

        # DataFrame 생성
        results_df = create_batch_results_dataframe(batch_results)

        # JSON 데이터
        json_data = json.dumps(batch_results, indent=2, ensure_ascii=False)

        return (results_df, json_data)

    except Exception as e:
        logger.error(f"Batch analysis failed: {e}")
        return (pd.DataFrame(), json.dumps({"error": str(e)}))


def create_single_file_interface() -> gr.Blocks:
    """단일 파일 분석 인터페이스 생성"""

    with gr.Blocks() as interface:
        gr.Markdown("""
        # 단일 파일 분석
        비디오, 이미지, 또는 오디오 파일을 업로드하여 딥페이크 여부를 분석합니다.
        """)

        with gr.Row():
            with gr.Column(scale=1):
                file_input = gr.File(
                    label="파일 업로드 (비디오/이미지/오디오)",
                    file_types=["video", "image", "audio"],
                    type="filepath"
                )

                analyze_btn = gr.Button(
                    "분석 시작",
                    variant="primary",
                    size="lg"
                )

                gr.Markdown("""
                ### 지원 형식
                - **비디오**: MP4, AVI, MOV, MKV, WebM
                - **이미지**: JPG, PNG, BMP, GIF, WebP
                - **오디오**: MP3, WAV, FLAC, AAC, OGG

                ### 참고사항
                - 파일 크기: 최대 500MB 권장
                - 고화질 미디어가 더 정확한 결과를 제공합니다
                """)

            with gr.Column(scale=2):
                # 결과 표시 영역
                result_html = gr.HTML(label="판정 결과")
                scores_html = gr.HTML(label="분석 점수")
                evidence_html = gr.HTML(label="증거 및 설명")

        # 상세 정보 탭
        with gr.Tabs():
            with gr.Tab("상세 분석"):
                details_table = gr.Dataframe(
                    label="분석 메트릭",
                    headers=["분석 모듈", "메트릭", "값", "상태"]
                )

            with gr.Tab("원본 데이터 (JSON)"):
                json_output = gr.Code(
                    label="전체 결과 (JSON)",
                    language="json",
                    lines=20
                )

        # 이벤트 핸들러
        analyze_btn.click(
            fn=analyze_single_file,
            inputs=[file_input],
            outputs=[result_html, scores_html, evidence_html, details_table, json_output]
        )

    return interface


def create_batch_interface() -> gr.Blocks:
    """배치 처리 인터페이스 생성"""

    with gr.Blocks() as interface:
        gr.Markdown("""
        # 배치 처리
        여러 파일을 한 번에 업로드하여 일괄 분석합니다.
        """)

        with gr.Row():
            with gr.Column():
                files_input = gr.File(
                    label="여러 파일 선택",
                    file_count="multiple",
                    file_types=["video", "image", "audio"],
                    type="filepath"
                )

                batch_analyze_btn = gr.Button(
                    "배치 분석 시작",
                    variant="primary",
                    size="lg"
                )

        # 결과 테이블
        with gr.Row():
            results_table = gr.Dataframe(
                label="분석 결과",
                headers=["파일명", "판정", "신뢰도", "처리시간", "상태"]
            )

        # 상세 결과
        with gr.Accordion("상세 결과 (JSON)", open=False):
            batch_json_output = gr.Code(
                label="전체 배치 결과",
                language="json",
                lines=15
            )

        # 다운로드 버튼
        with gr.Row():
            download_csv_btn = gr.Button("결과 다운로드 (CSV)")
            download_json_btn = gr.Button("결과 다운로드 (JSON)")

        # 이벤트 핸들러
        batch_analyze_btn.click(
            fn=analyze_batch_files,
            inputs=[files_input],
            outputs=[results_table, batch_json_output]
        )

    return interface


def create_about_interface() -> gr.Blocks:
    """시스템 정보 인터페이스 생성"""

    with gr.Blocks() as interface:
        gr.Markdown(create_system_info_markdown())

        with gr.Accordion("기술 아키텍처", open=False):
            gr.Markdown("""
            ## LangGraph 워크플로우

            ```
            [입력 파일]
                 ↓
            [전처리] → 프레임 추출, 오디오 분리
                 ↓
            [병렬 분석]
                 ├─ [시각적 분석] → VLM, 아티팩트 탐지
                 ├─ [오디오 분석] → 음성 복제 탐지
                 └─ [생체신호 분석] → rPPG, 눈 깜빡임
                 ↓
            [멀티모달 융합] → 가중 평균, 일관성 검증
                 ↓
            [XAI 설명 생성] → LLM 기반 해석
                 ↓
            [최종 판정] → REAL / FAKE / UNCERTAIN
            ```

            ## 주요 라이브러리
            - **LangGraph 0.2.x**: 워크플로우 오케스트레이션
            - **OpenCV 4.10**: 컴퓨터 비전 처리
            - **MediaPipe 0.10**: 얼굴 랜드마크 검출
            - **Librosa 0.10**: 오디오 신호 처리
            - **HeartPy 1.2**: rPPG 심박 분석
            """)

    return interface


def main():
    """메인 Gradio 애플리케이션"""

    # 커스텀 CSS
    custom_css = """
    .gradio-container {
        font-family: 'Inter', sans-serif;
    }
    .primary-btn {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border: none;
    }
    """

    # 탭 인터페이스 생성
    with gr.Blocks(
        theme=gr.themes.Soft(
            primary_hue="purple",
            secondary_hue="blue"
        ),
        css=custom_css,
        title="TruthLens DeepFake Detection"
    ) as demo:

        # 콘솔 경고 필터링 스크립트 (가장 먼저 실행)
        # React DevTools 관련 무해한 경고를 필터링합니다
        console_filter_html = """
        <script>
        (function() {
            'use strict';
            // 즉시 실행하여 가능한 한 빨리 필터링 시작
            function shouldFilterError(args) {
                // 모든 인자를 문자열로 변환하여 검사
                const fullMessage = args.map(arg => {
                    if (typeof arg === 'string') return arg;
                    if (arg && typeof arg === 'object') {
                        if (arg.stack) return arg.stack;
                        if (arg.message) return arg.message;
                        if (arg.toString) return arg.toString();
                    }
                    return String(arg);
                }).join(' ');
                
                // installHook.js 관련 모든 경고 필터링
                return fullMessage.includes('installHook.js') || 
                       fullMessage.includes('Method not implemented') ||
                       fullMessage.includes('overrideMethod');
            }
            
            // 원본 함수 저장
            const originalError = console.error;
            const originalWarn = console.warn;
            const originalLog = console.log;
            
            // Error 필터링
            console.error = function(...args) {
                if (!shouldFilterError(args)) {
                    originalError.apply(console, args);
                }
            };
            
            // Warn 필터링
            console.warn = function(...args) {
                if (!shouldFilterError(args)) {
                    originalWarn.apply(console, args);
                }
            };
            
            // Log도 필터링 (일부 경우에 사용될 수 있음)
            console.log = function(...args) {
                if (!shouldFilterError(args)) {
                    originalLog.apply(console, args);
                }
            };
            
            // Error 이벤트 리스너도 필터링 (capture phase에서)
            window.addEventListener('error', function(event) {
                const errorInfo = [
                    event.message || '',
                    event.filename || '',
                    event.error?.stack || '',
                    event.error?.message || ''
                ];
                if (shouldFilterError(errorInfo)) {
                    event.preventDefault();
                    event.stopPropagation();
                    event.stopImmediatePropagation();
                    return false;
                }
            }, true);
            
            // Unhandled promise rejection도 필터링
            window.addEventListener('unhandledrejection', function(event) {
                const errorInfo = [
                    event.reason?.message || '',
                    event.reason?.stack || '',
                    String(event.reason || '')
                ];
                if (shouldFilterError(errorInfo)) {
                    event.preventDefault();
                    event.stopPropagation();
                    event.stopImmediatePropagation();
                    return false;
                }
            }, true);
        })();
        </script>
        """
        gr.HTML(console_filter_html, visible=False)

        # 헤더
        gr.Markdown("""
        # TruthLens DeepFake Detection System
        ### 멀티에이전트 딥페이크 탐지 시스템
        **LangGraph** + **CrewAI** + **Ollama** 기반 AI 포렌식 플랫폼
        """)

        # 탭 구성
        with gr.Tabs():
            with gr.Tab("📁 단일 분석"):
                create_single_file_interface()

            with gr.Tab("📊 배치 처리"):
                create_batch_interface()

            with gr.Tab("ℹ️ About"):
                create_about_interface()

        # 푸터
        gr.Markdown("""
        ---
        **주의**: 이 시스템은 딥페이크 탐지를 위한 참고 도구입니다. 최종 판단은 전문가와 함께 하시기 바랍니다.

        WDLAB Commercial Software License — Copyright © 2026 WDLAB
        """)

    # 앱 실행
    logger.info("Launching Gradio UI...")
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True
    )


if __name__ == "__main__":
    # asyncio 이벤트 루프 설정
    main()
