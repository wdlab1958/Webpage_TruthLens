"""
ui_gradio.py - TruthLens 딥페이크 탐지 Gradio UI (Sidebar Layout)

좌측 사이드바 네비게이션 기반 UI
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
import numpy as np

from main import TruthLensDeepfakeDetector
from media_downloader import get_media_downloader, is_url
from ui_utils import (
    create_confidence_html,
    create_analysis_scores_html,
    generate_evidence_html,
    create_details_dataframe,
    create_batch_results_dataframe,
    format_timestamp,
    create_system_info_markdown
)
from adag_manager import ADAGManager, ADAGConfig


# 전역 detector 인스턴스
detector = None
adag_manager = None


def convert_numpy_types(obj: Any) -> Any:
    """numpy 타입을 Python 기본 타입으로 변환"""
    if obj is None:
        return None
    if isinstance(obj, np.generic):
        if isinstance(obj, (np.integer, np.intc, np.intp, np.int8,
                            np.int16, np.int32, np.int64, np.uint8, np.uint16,
                            np.uint32, np.uint64)):
            return int(obj)
        elif isinstance(obj, (np.floating, np.float16, np.float32, np.float64)):
            return float(obj)
        elif isinstance(obj, np.bool8):
            return bool(obj)
        elif isinstance(obj, np.complexfloating):
            return complex(obj)
        else:
            try:
                return obj.item()
            except (AttributeError, ValueError):
                try:
                    return float(obj) if np.isreal(obj) else str(obj)
                except (TypeError, ValueError):
                    return str(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, dict):
        return {str(key) if not isinstance(key, (str, int, float, bool)) else key:
                convert_numpy_types(value) for key, value in obj.items()}
    elif isinstance(obj, (list, tuple)):
        converted = [convert_numpy_types(item) for item in obj]
        return tuple(converted) if isinstance(obj, tuple) else converted
    elif isinstance(obj, set):
        return {convert_numpy_types(item) for item in obj}
    elif isinstance(obj, (str, int, float, bool)):
        return obj
    else:
        try:
            if hasattr(obj, 'dtype') and hasattr(obj, 'item'):
                return obj.item()
            return obj
        except (AttributeError, ValueError, TypeError):
            return str(obj)


def get_detector() -> TruthLensDeepfakeDetector:
    """Detector 싱글톤 인스턴스 반환"""
    global detector
    if detector is None:
        logger.info("Initializing TruthLensDeepfakeDetector...")
        detector = TruthLensDeepfakeDetector()
    return detector


def get_adag_manager(config: ADAGConfig = None) -> ADAGManager:
    """ADAG Manager 싱글톤 인스턴스 반환"""
    global adag_manager
    if adag_manager is None or config is not None:
        logger.info("Initializing ADAG Manager...")
        adag_manager = ADAGManager(config)
    return adag_manager


def run_adag_analysis(
    file_path: Optional[str],
    text_input: Optional[str],
    module_bio: bool,
    module_gan: bool,
    module_temporal: bool,
    module_text: bool,
    intensity: float,
    heart_rate: float,
    text_language: str,
    progress=gr.Progress()
) -> Tuple[str, str, str]:
    """ADAG 적대적 테스트 실행"""
    if not file_path and not text_input:
        error_html = "<div style='padding: 20px; color: #ef4444;'>파일을 업로드하거나 텍스트를 입력해주세요.</div>"
        return (error_html, "", "{}")

    try:
        progress(0, desc="ADAG 모듈 초기화 중...")

        config = ADAGConfig(
            enable_biological=module_bio,
            enable_gan_fingerprint=module_gan,
            enable_temporal=module_temporal,
            enable_text_humanizer=module_text,
            global_intensity=intensity,
            gan_disruption_intensity=intensity,
            temporal_intensity=intensity,
            heart_rate_bpm=heart_rate,
            skin_tone_amplitude=0.003 + intensity * 0.01,
            text_intensity=intensity * 0.1,
            text_language=text_language,
        )

        manager = get_adag_manager(config)
        progress(0.2, desc="ADAG 처리 시작...")

        # 텍스트 처리
        if text_input and text_input.strip():
            result = manager.process_text(text_input.strip())
        elif file_path:
            media_type = manager._detect_media_type(file_path)
            if media_type == "video":
                def prog_cb(val, desc):
                    progress(0.2 + val * 0.7, desc=desc)
                result = manager.process_video(
                    file_path,
                    progress_callback=prog_cb,
                    max_frames=150,
                )
            elif media_type == "image":
                progress(0.5, desc="이미지 처리 중...")
                result = manager.process_image(file_path)
            else:
                error_html = "<div style='padding: 20px; color: #ef4444;'>지원하지 않는 미디어 형식입니다.</div>"
                return (error_html, "", "{}")
        else:
            error_html = "<div style='padding: 20px; color: #ef4444;'>입력이 없습니다.</div>"
            return (error_html, "", "{}")

        progress(0.9, desc="리포트 생성 중...")

        result_html = manager.generate_report_html(result)
        report_md = manager.generate_report(result)

        result_data = {
            "module": result.module,
            "media_type": result.media_type,
            "processing_time": result.processing_time,
            "success": result.success,
            "quality_metrics": convert_numpy_types(result.quality_metrics),
            "evaluation": convert_numpy_types(result.evaluation),
            "output_path": result.output_path,
            "error": result.error,
        }
        json_data = json.dumps(result_data, indent=2, ensure_ascii=False, default=str)

        progress(1.0, desc="완료!")
        return (result_html, report_md, json_data)

    except Exception as e:
        logger.error(f"ADAG analysis failed: {e}")
        error_html = f"""
        <div style="padding: 20px; background: #fee2e2; border: 1px solid #ef4444;
             border-radius: 12px; color: #991b1b;">
            <h3 style="margin: 0 0 10px 0;">ADAG 분석 오류</h3>
            <p>{str(e)}</p>
        </div>
        """
        return (error_html, "", "{}")


def run_adag_media_analysis(
    file_path: Optional[str],
    module_bio: bool,
    module_gan: bool,
    module_temporal: bool,
    intensity: float,
    heart_rate: float,
    progress=gr.Progress()
) -> Tuple[str, str, str]:
    """ADAG 미디어 전용 핸들러 (이미지/비디오)"""
    return run_adag_analysis(
        file_path=file_path,
        text_input=None,
        module_bio=module_bio,
        module_gan=module_gan,
        module_temporal=module_temporal,
        module_text=False,
        intensity=intensity,
        heart_rate=heart_rate,
        text_language="ko",
        progress=progress,
    )


def run_adag_text_analysis(
    text_input: Optional[str],
    intensity: float,
    text_language: str,
    progress=gr.Progress()
) -> Tuple[str, str, str, str]:
    """ADAG 텍스트 전용 핸들러 (humanized text 반환 포함)"""
    if not text_input or not text_input.strip():
        error_html = "<div style='padding: 20px; color: #ef4444;'>텍스트를 입력해주세요.</div>"
        return (error_html, "", "{}", "")

    try:
        progress(0, desc="ADAG TextHumanizer 초기화 중...")

        config = ADAGConfig(
            enable_biological=False,
            enable_gan_fingerprint=False,
            enable_temporal=False,
            enable_text_humanizer=True,
            text_intensity=intensity * 0.1,
            text_language=text_language,
        )

        manager = get_adag_manager(config)
        progress(0.3, desc="텍스트 인간화 처리 중...")

        result = manager.process_text(text_input.strip())

        progress(0.9, desc="리포트 생성 중...")

        result_html = manager.generate_report_html(result)
        report_md = manager.generate_report(result)

        result_data = {
            "module": result.module,
            "media_type": result.media_type,
            "processing_time": result.processing_time,
            "success": result.success,
            "quality_metrics": convert_numpy_types(result.quality_metrics),
            "evaluation": convert_numpy_types(result.evaluation),
            "error": result.error,
        }
        json_data = json.dumps(result_data, indent=2, ensure_ascii=False, default=str)

        # humanized text 추출
        humanized_text = ""
        if result.success and result.evaluation:
            humanized_text = result.evaluation.get("humanized_text", "")

        progress(1.0, desc="완료!")
        return (result_html, report_md, json_data, humanized_text)

    except Exception as e:
        logger.error(f"ADAG text analysis failed: {e}")
        error_html = f"""
        <div style="padding: 20px; background: #fee2e2; border: 1px solid #ef4444;
             border-radius: 12px; color: #991b1b;">
            <h3 style="margin: 0 0 10px 0;">ADAG 텍스트 분석 오류</h3>
            <p>{str(e)}</p>
        </div>
        """
        return (error_html, "", "{}", "")


def run_adag_der_evaluation(
    file_path: Optional[str],
    progress=gr.Progress()
) -> Tuple[str, str]:
    """DER 매트릭스 평가 - 여러 강도에서 반복 테스트"""
    if not file_path:
        error_html = "<div style='padding: 20px; color: #ef4444;'>DER 평가를 위해 파일을 업로드해주세요.</div>"
        return (error_html, "{}")

    try:
        progress(0, desc="DER 매트릭스 평가 시작...")
        config = ADAGConfig()
        manager = get_adag_manager(config)

        intensities = [0.01, 0.02, 0.03, 0.05]
        progress(0.1, desc="강도별 테스트 진행 중...")

        der_result = manager.generate_der_matrix(
            file_path,
            media_type="auto",
            intensities=intensities,
        )

        progress(0.9, desc="결과 정리 중...")

        # HTML 테이블 생성
        html = """
        <div style="font-family: 'Inter', sans-serif;">
            <h4 style="color: #1e293b; margin-bottom: 12px;">DER 매트릭스 결과</h4>
            <table style="width: 100%; border-collapse: collapse; margin-bottom: 16px;">
                <thead>
                    <tr style="background: #f1f5f9;">
                        <th style="padding: 10px 14px; text-align: center; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">강도</th>
                        <th style="padding: 10px 14px; text-align: center; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">상태</th>
                        <th style="padding: 10px 14px; text-align: center; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">처리 시간</th>
                        <th style="padding: 10px 14px; text-align: center; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">평가</th>
                    </tr>
                </thead>
                <tbody>
        """
        for r in der_result.get("results", []):
            status = "성공" if r.get("success") else "실패"
            status_color = "#10b981" if r.get("success") else "#ef4444"
            eval_summary = ""
            ev = r.get("evaluation", {})
            if ev:
                parts = []
                if "avg_ssim" in ev:
                    parts.append(f"SSIM: {ev['avg_ssim']:.4f}")
                if "avg_psnr" in ev:
                    parts.append(f"PSNR: {ev['avg_psnr']:.1f}")
                if "overall_qdi" in ev:
                    parts.append(f"QDI: {ev['overall_qdi']:.4f}")
                eval_summary = ", ".join(parts)

            html += f"""
                <tr>
                    <td style="padding: 8px 14px; font-size: 13px; text-align: center;
                        border-bottom: 1px solid #f1f5f9; font-weight: 600;">{r.get('intensity', 'N/A')}</td>
                    <td style="padding: 8px 14px; font-size: 13px; text-align: center;
                        border-bottom: 1px solid #f1f5f9; color: {status_color}; font-weight: 600;">{status}</td>
                    <td style="padding: 8px 14px; font-size: 13px; text-align: center;
                        border-bottom: 1px solid #f1f5f9;">{r.get('processing_time', 0):.2f}초</td>
                    <td style="padding: 8px 14px; font-size: 13px; text-align: center;
                        border-bottom: 1px solid #f1f5f9;">{eval_summary or 'N/A'}</td>
                </tr>
            """
        html += "</tbody></table></div>"

        json_data = json.dumps(convert_numpy_types(der_result), indent=2, ensure_ascii=False, default=str)

        progress(1.0, desc="DER 평가 완료!")
        return (html, json_data)

    except Exception as e:
        logger.error(f"DER evaluation failed: {e}")
        error_html = f"""
        <div style="padding: 20px; background: #fee2e2; border: 1px solid #ef4444;
             border-radius: 12px; color: #991b1b;">
            <h3 style="margin: 0 0 10px 0;">DER 평가 오류</h3>
            <p>{str(e)}</p>
        </div>
        """
        return (error_html, "{}")


def get_adag_dashboard_html() -> str:
    """ADAG 대시보드 페이지 HTML 생성"""
    return """
    <div style="margin-bottom: 32px; font-family: 'Inter', sans-serif;">

        <!-- Red Team Banner -->
        <div style="background: linear-gradient(135deg, rgba(239, 68, 68, 0.06), rgba(245, 158, 11, 0.06));
             border: 1px solid rgba(239, 68, 68, 0.2); border-radius: 12px; padding: 24px; margin-bottom: 24px;">
            <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 12px;">
                <span style="font-size: 28px;">&#x1F6E1;</span>
                <div>
                    <h3 style="margin: 0; font-size: 20px; color: #dc2626;">ADAG Red Team</h3>
                    <p style="margin: 4px 0 0 0; font-size: 13px; color: #64748b;">
                        Anti-Detection Adversarial Generator - 탐지 시스템 견고성 평가 도구
                    </p>
                </div>
            </div>
            <p style="font-size: 13px; color: #475569; margin: 0; line-height: 1.7;">
                ADAG는 딥페이크 탐지 시스템의 취약점을 발견하고 강화하기 위한 내부 Red Team 도구입니다.
                AI 생성물에 적대적 교란을 적용하여 탐지 우회율(DER)을 측정하고,
                이를 기반으로 탐지 모듈을 지속적으로 개선합니다.
            </p>
        </div>

        <!-- Module Status Cards -->
        <h3 style="font-size: 16px; font-weight: 700; color: #1e293b; margin: 0 0 12px 0;">모듈 현황</h3>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; margin-bottom: 24px;">
            <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.06);">
                <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
                    <span style="font-weight: 600; font-size: 14px; color: #1e293b;">BiologicalSignal</span>
                    <span style="font-size: 11px; background: rgba(16,185,129,0.1); color: #10b981;
                          padding: 2px 8px; border-radius: 10px;">Ready</span>
                </div>
                <p style="font-size: 12px; color: #64748b; margin: 0;">rPPG 심박/눈 깜빡임 신호 주입</p>
                <p style="font-size: 11px; color: #94a3b8; margin: 4px 0 0 0;">대상: rPPG Agent</p>
            </div>
            <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.06);">
                <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
                    <span style="font-weight: 600; font-size: 14px; color: #1e293b;">GANFingerprint</span>
                    <span style="font-size: 11px; background: rgba(16,185,129,0.1); color: #10b981;
                          padding: 2px 8px; border-radius: 10px;">Ready</span>
                </div>
                <p style="font-size: 12px; color: #64748b; margin: 0;">GAN 주파수 패턴 교란</p>
                <p style="font-size: 11px; color: #94a3b8; margin: 4px 0 0 0;">대상: Visual Forensics Agent</p>
            </div>
            <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.06);">
                <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
                    <span style="font-weight: 600; font-size: 14px; color: #1e293b;">Temporal</span>
                    <span style="font-size: 11px; background: rgba(16,185,129,0.1); color: #10b981;
                          padding: 2px 8px; border-radius: 10px;">Ready</span>
                </div>
                <p style="font-size: 12px; color: #64748b; margin: 0;">시간적 일관성 조작</p>
                <p style="font-size: 11px; color: #94a3b8; margin: 4px 0 0 0;">대상: Temporal Agent</p>
            </div>
            <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.06);">
                <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
                    <span style="font-weight: 600; font-size: 14px; color: #1e293b;">TextHumanizer</span>
                    <span style="font-size: 11px; background: rgba(16,185,129,0.1); color: #10b981;
                          padding: 2px 8px; border-radius: 10px;">Ready</span>
                </div>
                <p style="font-size: 12px; color: #64748b; margin: 0;">AI 텍스트 인간화</p>
                <p style="font-size: 11px; color: #94a3b8; margin: 4px 0 0 0;">대상: Document Agent</p>
            </div>
        </div>

        <!-- Evaluation Metrics -->
        <h3 style="font-size: 16px; font-weight: 700; color: #1e293b; margin: 0 0 12px 0;">평가 지표</h3>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; margin-bottom: 24px;">
            <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.06);">
                <div style="font-weight: 700; font-size: 15px; color: #dc2626; margin-bottom: 6px;">DER (Detection Evasion Rate)</div>
                <p style="font-size: 13px; color: #475569; margin: 0; line-height: 1.6;">
                    탐지 우회율 - ADAG 처리 후 TruthLens가 REAL로 판정하는 비율.<br>
                    높을수록 탐지 취약점이 존재함을 의미합니다.
                </p>
            </div>
            <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.06);">
                <div style="font-weight: 700; font-size: 15px; color: #f59e0b; margin-bottom: 6px;">QDI (Quality Degradation Index)</div>
                <p style="font-size: 13px; color: #475569; margin: 0; line-height: 1.6;">
                    품질 저하 지수 - 교란 적용 후 미디어 품질 변화.<br>
                    SSIM, PSNR 기반 종합 점수 (0-1, 높을수록 양호).
                </p>
            </div>
        </div>

        <!-- Architecture Diagram -->
        <h3 style="font-size: 16px; font-weight: 700; color: #1e293b; margin: 0 0 12px 0;">Red Team - Blue Team 아키텍처</h3>
        <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); margin-bottom: 24px;">
            <pre style="font-family: 'JetBrains Mono', 'Courier New', monospace; font-size: 13px;
                 color: #475569; margin: 0; line-height: 1.8; overflow-x: auto;">
 [AI 생성물] ──────> [ADAG Pipeline] ──────> [Humanized Output]
   (원본)         BiologicalSignal             (교란된 출력)
                  GANFingerprint                    │
                  Temporal                          ▼
                  TextHumanizer            [TruthLens Detection]
                                                    │
                                                    ▼
 [강화된 Detection] ◀── [취약점 분석] ◀── [Detection 결과]
            </pre>
        </div>

        <!-- Module Mapping Table -->
        <div style="background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); margin-bottom: 24px;">
            <table style="width: 100%; border-collapse: collapse;">
                <thead>
                    <tr style="background: #f8fafc;">
                        <th style="padding: 10px 14px; text-align: left; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">ADAG 모듈</th>
                        <th style="padding: 10px 14px; text-align: left; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">대상 TruthLens 에이전트</th>
                        <th style="padding: 10px 14px; text-align: center; font-size: 13px; color: #64748b;
                            border-bottom: 1px solid #e2e8f0;">DER 기여도</th>
                    </tr>
                </thead>
                <tbody>
                    <tr><td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">BiologicalSignalInjector</td>
                        <td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">rPPG Agent</td>
                        <td style="padding: 8px 14px; font-size: 13px; text-align: center; font-weight: 600; color: #dc2626; border-bottom: 1px solid #f1f5f9;">+25%</td></tr>
                    <tr><td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">GANFingerprintDisruptor</td>
                        <td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">Visual Forensics Agent</td>
                        <td style="padding: 8px 14px; font-size: 13px; text-align: center; font-weight: 600; color: #dc2626; border-bottom: 1px solid #f1f5f9;">+18%</td></tr>
                    <tr><td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">TemporalConsistencyManipulator</td>
                        <td style="padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #f1f5f9;">Temporal Agent</td>
                        <td style="padding: 8px 14px; font-size: 13px; text-align: center; font-weight: 600; color: #dc2626; border-bottom: 1px solid #f1f5f9;">+12%</td></tr>
                    <tr><td style="padding: 8px 14px; font-size: 13px;">TextHumanizer</td>
                        <td style="padding: 8px 14px; font-size: 13px;">Document Agent</td>
                        <td style="padding: 8px 14px; font-size: 13px; text-align: center; font-weight: 600; color: #dc2626;">+15%</td></tr>
                </tbody>
            </table>
        </div>

        <!-- Quick Actions -->
        <h3 style="font-size: 16px; font-weight: 700; color: #1e293b; margin: 0 0 12px 0;">바로가기</h3>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px;">
            <div style="background: #fff; border: 1px solid rgba(239,68,68,0.2); border-radius: 12px;
                 padding: 20px; text-align: center; cursor: pointer; box-shadow: 0 1px 3px rgba(0,0,0,0.06);
                 transition: all 0.2s ease;"
                 onclick="document.querySelector('#nav-adag-media button').click()">
                <div style="font-size: 28px; margin-bottom: 8px;">&#x1f3ac;</div>
                <div style="font-size: 14px; font-weight: 600; color: #1e293b; margin-bottom: 4px;">미디어 테스트</div>
                <div style="font-size: 12px; color: #94a3b8;">이미지/비디오 교란 테스트</div>
            </div>
            <div style="background: #fff; border: 1px solid rgba(239,68,68,0.2); border-radius: 12px;
                 padding: 20px; text-align: center; cursor: pointer; box-shadow: 0 1px 3px rgba(0,0,0,0.06);
                 transition: all 0.2s ease;"
                 onclick="document.querySelector('#nav-adag-text button').click()">
                <div style="font-size: 28px; margin-bottom: 8px;">&#x1f4dd;</div>
                <div style="font-size: 14px; font-weight: 600; color: #1e293b; margin-bottom: 4px;">텍스트 테스트</div>
                <div style="font-size: 12px; color: #94a3b8;">AI 텍스트 인간화 테스트</div>
            </div>
        </div>
    </div>
    """


async def analyze_single_file(
    file_path: Optional[str],
    url_input: Optional[str],
    progress=gr.Progress()
) -> Tuple[str, str, str, pd.DataFrame, str, str]:
    """단일 파일/URL 분석 함수"""
    if not file_path and not url_input:
        return (
            "<div style='padding: 20px; color: #ef4444;'>파일을 업로드하거나 URL을 입력해주세요.</div>",
            "", "", pd.DataFrame(), "입력 없음", "{}"
        )

    if file_path and url_input:
        return (
            "<div style='padding: 20px; color: #ef4444;'>파일 업로드와 URL 입력 중 하나만 선택해주세요.</div>",
            "", "", pd.DataFrame(), "입력 오류", "{}"
        )

    try:
        download_meta = None
        if url_input and url_input.strip():
            progress(0, desc="URL에서 미디어 다운로드 중...")
            logger.info(f"Downloading from URL: {url_input}")

            if not is_url(url_input):
                return (
                    "<div style='padding: 20px; color: #ef4444;'>유효하지 않은 URL입니다.</div>",
                    "", "", pd.DataFrame(), "유효하지 않은 URL", "{}"
                )

            downloader = get_media_downloader()

            try:
                downloaded_path, download_meta = downloader.download_video(url_input, quality="720p")
                file_path = downloaded_path
                logger.info(f"Downloaded: {file_path}")
                progress(0.3, desc="다운로드 완료, 분석 시작...")
            except Exception as e:
                logger.error(f"Download failed: {e}")
                error_msg = str(e)
                error_lower = error_msg.lower()

                is_rate_limited = (
                    'rate limit' in error_lower or
                    'rate-limited' in error_lower or
                    'session has been rate-limited' in error_lower
                )

                if is_rate_limited:
                    error_html = """
                    <div style='padding: 20px; background: #fef3c7; border: 1px solid #f59e0b; border-radius: 12px; color: #92400e;'>
                        <h3 style='margin: 0 0 10px 0;'>YouTube 다운로드 제한</h3>
                        <p>현재 세션이 YouTube에 의해 rate-limited 상태입니다.</p>
                        <p>1시간 후 재시도하거나 파일을 직접 업로드해주세요.</p>
                    </div>
                    """
                else:
                    error_html = f"""
                    <div style='padding: 20px; background: #fee2e2; border: 1px solid #ef4444; border-radius: 12px; color: #991b1b;'>
                        <h3 style='margin: 0 0 10px 0;'>다운로드 실패</h3>
                        <p>{error_msg}</p>
                    </div>
                    """

                return (error_html, "", "", pd.DataFrame(), "다운로드 실패", "{}")
        else:
            progress(0, desc="파일 로딩 중...")

        logger.info(f"Analyzing file: {file_path}")
        detector_instance = get_detector()
        progress(0.4, desc="전처리 중...")

        result = await detector_instance.detect(file_path, media_type="auto", download_metadata=download_meta)
        progress(0.9, desc="결과 생성 중...")

        result = convert_numpy_types(result)

        verdict = str(result.get("verdict", "UNCERTAIN"))
        confidence = float(result.get("confidence", 0.0))
        fusion_scores = convert_numpy_types(result.get("fusion_scores", {}))
        evidence = convert_numpy_types(result.get("evidence", []))
        explanation = str(result.get("explanation", ""))
        details = convert_numpy_types(result.get("details", {}))

        fusion_scores_clean = {}
        for key, value in fusion_scores.items():
            if isinstance(value, (int, float)):
                fusion_scores_clean[key] = float(value)
            else:
                fusion_scores_clean[key] = float(convert_numpy_types(value))

        confidence_html = create_confidence_html(verdict, confidence)
        scores_html = create_analysis_scores_html(fusion_scores_clean)
        evidence_html = generate_evidence_html(evidence, explanation)

        details_clean = convert_numpy_types(details)
        details_df = create_details_dataframe(details_clean)

        if not details_df.empty:
            details_df_converted = details_df.copy()
            for col in details_df_converted.columns:
                details_df_converted[col] = details_df_converted[col].apply(
                    lambda x: convert_numpy_types(x) if not isinstance(x, str) else str(x)
                )
                try:
                    if details_df_converted[col].dtype.name.startswith('float'):
                        details_df_converted[col] = details_df_converted[col].astype('float64')
                    elif details_df_converted[col].dtype.name.startswith('int'):
                        details_df_converted[col] = details_df_converted[col].astype('int64')
                except Exception:
                    pass
            details_df = details_df_converted

        try:
            json_data = json.dumps(result, indent=2, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            result_final = convert_numpy_types(result)
            json_data = json.dumps(result_final, indent=2, ensure_ascii=False, default=str)

        progress(1.0, desc="완료!")
        logger.info(f"Analysis complete: {verdict} ({confidence:.2f})")

        tracking_report = str(result.get("tracking_report", "추적 리포트를 생성할 수 없습니다."))

        return (
            str(confidence_html),
            str(scores_html),
            str(evidence_html),
            details_df,
            str(tracking_report),
            str(json_data)
        )

    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        error_html = f"""
        <div style="padding: 20px; background: #fee2e2; border: 1px solid #ef4444; border-radius: 12px; color: #991b1b;">
            <h3 style="margin: 0 0 10px 0;">분석 오류</h3>
            <p>{str(e)}</p>
        </div>
        """
        return (error_html, "", "", pd.DataFrame(), "오류 발생", "{}")


async def analyze_batch_files(
    files: Optional[List[str]],
    urls_text: Optional[str],
    progress=gr.Progress()
) -> Tuple[pd.DataFrame, str]:
    """배치 파일/URL 분석 함수"""
    items_to_process = []

    if files:
        items_to_process.extend([("file", f) for f in files])

    if urls_text and urls_text.strip():
        urls = [u.strip() for u in urls_text.strip().split('\n') if u.strip()]
        for url in urls:
            if is_url(url):
                items_to_process.append(("url", url))

    if not items_to_process:
        return (pd.DataFrame(), "[]")

    try:
        detector_instance = get_detector()
        downloader = get_media_downloader()
        batch_results = []
        total_items = len(items_to_process)

        for idx, (item_type, item_path) in enumerate(items_to_process):
            progress((idx / total_items), desc=f"처리 중: {idx+1}/{total_items}")
            start_time = time.time()
            file_path = None
            display_name = ""

            try:
                if item_type == "url":
                    display_name = item_path
                    file_path, metadata = downloader.download_video(item_path, quality="480p")
                else:
                    file_path = item_path
                    display_name = Path(file_path).name

                result = await detector_instance.detect(file_path, media_type="auto")
                processing_time = time.time() - start_time
                result = convert_numpy_types(result)

                batch_results.append({
                    "source": display_name,
                    "type": item_type,
                    "verdict": result.get("verdict", "UNCERTAIN"),
                    "confidence": float(result.get("confidence", 0.0)),
                    "processing_time": f"{processing_time:.1f}초",
                    "success": True,
                    "full_result": result
                })
            except Exception as e:
                logger.error(f"Failed to analyze {display_name}: {e}")
                batch_results.append({
                    "source": display_name,
                    "type": item_type,
                    "verdict": "ERROR",
                    "confidence": 0.0,
                    "processing_time": "N/A",
                    "success": False,
                    "error": str(e)
                })

        progress(1.0, desc="배치 처리 완료!")
        results_df = create_batch_results_dataframe(batch_results)
        batch_results_serializable = convert_numpy_types(batch_results)
        json_data = json.dumps(batch_results_serializable, indent=2, ensure_ascii=False)
        return (results_df, json_data)

    except Exception as e:
        logger.error(f"Batch analysis failed: {e}")
        return (pd.DataFrame(), json.dumps({"error": str(e)}))


def load_custom_css() -> str:
    """Load custom CSS from external file"""
    css_path = Path(__file__).parent / "gradio_custom.css"
    try:
        if css_path.exists():
            with open(css_path, 'r', encoding='utf-8') as f:
                return f.read()
        else:
            logger.warning(f"Custom CSS file not found: {css_path}")
            return ""
    except Exception as e:
        logger.error(f"Failed to load custom CSS: {e}")
        return ""


# ============================================================
# Dashboard Page HTML
# ============================================================
def get_dashboard_html() -> str:
    """대시보드 페이지 HTML 생성"""
    return """
    <div style="margin-bottom: 32px;">
        <!-- Stats Cards -->
        <div class="dashboard-stats">
            <div class="stat-card">
                <div>
                    <div class="stat-value">4+1</div>
                    <div class="stat-label">탐지 + ADAG 모듈</div>
                </div>
                <div class="stat-icon blue">&#x1f9e0;</div>
            </div>
            <div class="stat-card">
                <div>
                    <div class="stat-value">15+</div>
                    <div class="stat-label">지원 미디어 형식</div>
                </div>
                <div class="stat-icon green">&#x1f4c1;</div>
            </div>
            <div class="stat-card">
                <div>
                    <div class="stat-value">1000+</div>
                    <div class="stat-label">지원 URL 플랫폼</div>
                </div>
                <div class="stat-icon purple">&#x1f310;</div>
            </div>
            <div class="stat-card">
                <div>
                    <div class="stat-value" style="color: #10b981;">Ready</div>
                    <div class="stat-label">시스템 상태</div>
                </div>
                <div class="stat-icon amber">&#x2699;&#xfe0f;</div>
            </div>
        </div>

        <!-- Module Status -->
        <h3 class="section-header">탐지 모듈 현황</h3>
        <div class="module-grid">
            <div class="module-card">
                <div class="module-card-header">
                    <div class="module-card-title">
                        <div class="module-dot" style="background: #4f91ff;"></div>
                        <span>시각적 분석</span>
                    </div>
                    <div class="module-status active">&#x2714; 정상</div>
                </div>
                <div class="module-card-body">
                    얼굴 조작 탐지, 주파수 아티팩트 분석,<br>
                    압축 흔적 검출, GAN fingerprint 감지
                </div>
            </div>
            <div class="module-card">
                <div class="module-card-header">
                    <div class="module-card-title">
                        <div class="module-dot" style="background: #8b5cf6;"></div>
                        <span>오디오 분석</span>
                    </div>
                    <div class="module-status active">&#x2714; 정상</div>
                </div>
                <div class="module-card-body">
                    음성 복제 탐지, TTS 감지,<br>
                    A/V 동기화 검증, 화자 일관성 분석
                </div>
            </div>
            <div class="module-card">
                <div class="module-card-header">
                    <div class="module-card-title">
                        <div class="module-dot" style="background: #10b981;"></div>
                        <span>생체신호 분석</span>
                    </div>
                    <div class="module-status active">&#x2714; 정상</div>
                </div>
                <div class="module-card-body">
                    rPPG 심박 추출 (42-180 BPM),<br>
                    눈 깜빡임 패턴 분석 (15-20회/분)
                </div>
            </div>
            <div class="module-card">
                <div class="module-card-header">
                    <div class="module-card-title">
                        <div class="module-dot" style="background: #f59e0b;"></div>
                        <span>멀티모달 융합</span>
                    </div>
                    <div class="module-status active">&#x2714; 정상</div>
                </div>
                <div class="module-card-body">
                    가중 평균 융합, 교차 검증,<br>
                    XAI 기반 설명 생성, 증거 체인 구성
                </div>
            </div>
            <div class="module-card" style="border-color: rgba(239,68,68,0.3);">
                <div class="module-card-header">
                    <div class="module-card-title">
                        <div class="module-dot" style="background: #ef4444;"></div>
                        <span>ADAG Red Team</span>
                    </div>
                    <div class="module-status active">&#x2714; 정상</div>
                </div>
                <div class="module-card-body">
                    BiologicalSignal, GANFingerprint,<br>
                    Temporal, TextHumanizer 4개 모듈
                </div>
            </div>
        </div>

        <!-- Quick Actions -->
        <h3 class="section-header">바로가기</h3>
        <div class="quick-actions">
            <div class="quick-action-card" onclick="document.querySelector('#nav-single button').click()">
                <div class="quick-action-icon">&#x1f50d;</div>
                <div class="quick-action-title">단일 분석</div>
                <div class="quick-action-desc">파일 또는 URL로 분석</div>
            </div>
            <div class="quick-action-card" onclick="document.querySelector('#nav-batch button').click()">
                <div class="quick-action-icon">&#x1f4cb;</div>
                <div class="quick-action-title">배치 분석</div>
                <div class="quick-action-desc">여러 파일 일괄 분석</div>
            </div>
            <div class="quick-action-card" onclick="document.querySelector('#nav-system button').click()">
                <div class="quick-action-icon">&#x2139;&#xfe0f;</div>
                <div class="quick-action-title">시스템 정보</div>
                <div class="quick-action-desc">기술 아키텍처 보기</div>
            </div>
            <div class="quick-action-card" onclick="document.querySelector('#nav-adag-dash button').click()" style="border-color: rgba(239,68,68,0.3);">
                <div class="quick-action-icon">&#x1F6E1;</div>
                <div class="quick-action-title">ADAG Red Team</div>
                <div class="quick-action-desc">적대적 테스트 대시보드</div>
            </div>
        </div>
    </div>
    """


# ============================================================
# UI Creation
# ============================================================
def create_ui() -> gr.Blocks:
    """Gradio UI 전체 레이아웃 - 좌측 사이드바 네비게이션"""

    custom_css = load_custom_css()

    with gr.Blocks(
        title="TruthLens - DeepFake Detection",
    ) as demo:

        with gr.Row(elem_id="app-layout"):

            # ==========================================
            # LEFT SIDEBAR
            # ==========================================
            with gr.Column(elem_id="sidebar", scale=0, min_width=260):

                # Brand
                gr.HTML("""
                <div class="sidebar-brand-inner">
                    <div class="brand-icon">TL</div>
                    <div class="brand-text">
                        <h3>TruthLens</h3>
                        <div class="brand-subtitle">DeepFake Detection</div>
                    </div>
                </div>
                """, elem_id="sidebar-brand")

                # User Info
                gr.HTML("""
                <div class="sidebar-user-inner">
                    <div class="user-avatar">S</div>
                    <div>
                        <div class="user-name">System Admin</div>
                        <div class="user-role">AI Detection Engine</div>
                    </div>
                </div>
                """, elem_id="sidebar-user")

                # Navigation
                with gr.Column(elem_id="sidebar-nav-section", scale=0, min_width=0):
                    gr.HTML('<div class="nav-section-label">MENU</div>', elem_classes=["sidebar-nav-label"])

                    nav_dashboard = gr.Button(
                        "  \U0001F4CA  \u00A0 대시보드",
                        elem_id="nav-dashboard",
                        elem_classes=["sidebar-nav-btn", "active"],
                        variant="secondary",
                        size="sm"
                    )
                    nav_single = gr.Button(
                        "  \U0001F50D  \u00A0 단일 분석",
                        elem_id="nav-single",
                        elem_classes=["sidebar-nav-btn"],
                        variant="secondary",
                        size="sm"
                    )
                    nav_batch = gr.Button(
                        "  \U0001F4CB  \u00A0 배치 분석",
                        elem_id="nav-batch",
                        elem_classes=["sidebar-nav-btn"],
                        variant="secondary",
                        size="sm"
                    )
                    nav_system = gr.Button(
                        "  \u2699\uFE0F  \u00A0 시스템 정보",
                        elem_id="nav-system",
                        elem_classes=["sidebar-nav-btn"],
                        variant="secondary",
                        size="sm"
                    )

                    gr.HTML('<div class="nav-section-label">RED TEAM</div>', elem_classes=["sidebar-nav-label"])

                    nav_adag_dash = gr.Button(
                        "  \U0001F6E1  \u00A0 ADAG 대시보드",
                        elem_id="nav-adag-dash",
                        elem_classes=["sidebar-nav-btn"],
                        variant="secondary",
                        size="sm"
                    )
                    nav_adag_media = gr.Button(
                        "  \U0001F3AC  \u00A0 미디어 테스트",
                        elem_id="nav-adag-media",
                        elem_classes=["sidebar-nav-btn"],
                        variant="secondary",
                        size="sm"
                    )
                    nav_adag_text = gr.Button(
                        "  \U0001F4DD  \u00A0 텍스트 테스트",
                        elem_id="nav-adag-text",
                        elem_classes=["sidebar-nav-btn"],
                        variant="secondary",
                        size="sm"
                    )

                # Sidebar Footer
                gr.HTML("""
                <div class="sidebar-footer-inner">
                    <div class="sidebar-version">TruthLens v1.0.0</div>
                    <div class="sidebar-copyright">LangGraph + CrewAI + Ollama</div>
                </div>
                """, elem_id="sidebar-footer")

            # ==========================================
            # MAIN CONTENT
            # ==========================================
            with gr.Column(elem_id="main-content", scale=4):

                # ---- PAGE: Dashboard ----
                with gr.Column(visible=True) as page_dashboard:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>대시보드</h2>
                        <p>TruthLens 딥페이크 탐지 시스템 종합 현황</p>
                    </div>
                    """, elem_classes=["page-header"])

                    gr.HTML(get_dashboard_html())

                # ---- PAGE: Single Analysis ----
                with gr.Column(visible=False) as page_single:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>단일 파일 분석</h2>
                        <p>비디오, 이미지, 또는 오디오 파일을 업로드하거나 URL을 입력하여 딥페이크 여부를 분석합니다.</p>
                    </div>
                    """, elem_classes=["page-header"])

                    with gr.Row():
                        with gr.Column(scale=1):
                            with gr.Tabs():
                                with gr.Tab("파일 업로드"):
                                    file_input = gr.File(
                                        label="파일 업로드 (비디오/이미지/오디오)",
                                        file_types=["video", "image", "audio"],
                                        type="filepath"
                                    )
                                with gr.Tab("URL 입력"):
                                    url_input = gr.Textbox(
                                        label="미디어 URL",
                                        placeholder="https://www.youtube.com/watch?v=...",
                                        lines=3
                                    )
                                    gr.Markdown("""
                                    **지원:** YouTube, Twitter/X, Facebook, Instagram, TikTok, Vimeo 등 1000+ 사이트
                                    """)

                            analyze_btn = gr.Button("분석 시작", variant="primary", size="lg")

                            gr.Markdown("""
                            **지원 형식:** MP4, AVI, MOV, MKV, WebM, JPG, PNG, MP3, WAV, FLAC 등

                            **참고:** 고화질 미디어가 더 정확한 결과를 제공합니다.
                            """)

                        with gr.Column(scale=2):
                            result_html = gr.HTML(label="판정 결과")
                            scores_html = gr.HTML(label="분석 점수")
                            evidence_html = gr.HTML(label="증거 및 설명")

                    with gr.Tabs():
                        with gr.Tab("상세 분석"):
                            details_table = gr.Dataframe(
                                label="분석 메트릭",
                                headers=["분석 모듈", "메트릭", "값", "상태"]
                            )
                        with gr.Tab("유포자 추적"):
                            tracking_report_md = gr.Markdown(
                                value="분석을 실행하면 추적 리포트가 표시됩니다."
                            )
                        with gr.Tab("원본 데이터 (JSON)"):
                            json_output = gr.Code(
                                label="전체 결과 (JSON)",
                                language="json",
                                lines=20
                            )

                    # Single analysis event
                    analyze_btn.click(
                        fn=analyze_single_file,
                        inputs=[file_input, url_input],
                        outputs=[result_html, scores_html, evidence_html,
                                 details_table, tracking_report_md, json_output]
                    )

                # ---- PAGE: Batch Analysis ----
                with gr.Column(visible=False) as page_batch:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>배치 분석</h2>
                        <p>여러 파일을 한 번에 업로드하거나 여러 URL을 입력하여 일괄 분석합니다.</p>
                    </div>
                    """, elem_classes=["page-header"])

                    with gr.Row():
                        with gr.Column():
                            with gr.Tabs():
                                with gr.Tab("여러 파일"):
                                    files_input = gr.File(
                                        label="여러 파일 선택",
                                        file_count="multiple",
                                        file_types=["video", "image", "audio"],
                                        type="filepath"
                                    )
                                with gr.Tab("여러 URL"):
                                    urls_input = gr.Textbox(
                                        label="URL 목록 (줄바꿈으로 구분)",
                                        placeholder="https://www.youtube.com/watch?v=...\nhttps://twitter.com/...",
                                        lines=8
                                    )
                                    gr.Markdown("각 줄에 하나씩 URL을 입력하세요. 파일과 URL 혼합 가능.")

                            batch_analyze_btn = gr.Button("배치 분석 시작", variant="primary", size="lg")

                    with gr.Row():
                        results_table = gr.Dataframe(
                            label="분석 결과",
                            headers=["소스", "유형", "판정", "신뢰도", "처리시간", "상태"]
                        )

                    with gr.Accordion("상세 결과 (JSON)", open=False):
                        batch_json_output = gr.Code(
                            label="전체 배치 결과",
                            language="json",
                            lines=15
                        )

                    # Batch analysis event
                    batch_analyze_btn.click(
                        fn=analyze_batch_files,
                        inputs=[files_input, urls_input],
                        outputs=[results_table, batch_json_output]
                    )

                # ---- PAGE: System Info ----
                with gr.Column(visible=False) as page_system:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>시스템 정보</h2>
                        <p>TruthLens 딥페이크 탐지 시스템 기술 정보 및 아키텍처</p>
                    </div>
                    """, elem_classes=["page-header"])

                    gr.Markdown(create_system_info_markdown())

                    with gr.Accordion("Blue Team 탐지 파이프라인", open=False):
                        gr.Markdown("""
## LangGraph 멀티에이전트 워크플로우

```
[입력 파일/URL]
     │
[미디어 다운로드] ─── yt-dlp (YouTube, SNS 1000+ 플랫폼)
     │
[전처리] ─── 프레임 추출, 오디오 분리, 메타데이터 파싱
     │
[병렬 에이전트 분석] ──────────────────────────────────────────
     ├── [시각적 포렌식]  ─── VLM (llava-next), GAN fingerprint, 압축 아티팩트
     ├── [오디오/AV 동기화] ─── 립싱크, 화자 일관성 (Resemblyzer), 음성 복제
     ├── [생체신호 분석]  ─── rPPG 심박 (FFT), 눈 깜빡임, HRV, 시선 추적
     ├── [SynthID 탐지]   ─── DCT 주파수, 스테가노그래피, AI 워터마크
     ├── [OCR 문서 분석]  ─── PaddleOCR, 자막 변조, 문서 위조
     ├── [텍스트 포렌식]  ─── AI 생성 텍스트 탐지, 문법/문맥 이상
     └── [교차 모달 검증] ─── Audio-Text, Visual-Text, Temporal 일관성
            │
[멀티모달 융합] ─── 가중 평균, 앙상블 투표, 교차 일관성 검증
     │
[C2PA / 포렌식 추적] ─── 콘텐츠 출처, EXIF, 장치 핑거프린팅
     │
[XAI 설명 생성] ─── 증거 체인 구성, KoreanReporter (Qwen2.5)
     │                 AI 기본법 제15조 준수, SHA256 무결성
     │
[최종 판정] ─── REAL / FAKE / UNCERTAIN + 감사 로그
```
                        """)

                    with gr.Accordion("Red Team-Blue Team 피드백 루프", open=False):
                        gr.Markdown("""
## ADAG Red Team ↔ TruthLens Blue Team

```
 [AI 생성물] ──────> [ADAG Pipeline] ──────> [교란된 출력]
   (원본)         BiologicalSignal             │
                  GANFingerprint               │
                  Temporal                     v
                  TextHumanizer        [TruthLens Detection]
                                               │
                                               v
 [강화된 Detection] <── [취약점 분석] <── [Detection 결과]
     (Blue Team)        DER/QDI 평가        (탐지 성공/실패)
```

## 평가 지표
- **DER** (Detection Evasion Rate): ADAG 처리 후 탐지 우회율
- **QDI** (Quality Degradation Index): SSIM/PSNR 기반 품질 저하 (0-1)
- **DER 매트릭스**: 강도 0.01 ~ 0.05 자동 반복 평가
                        """)

                    with gr.Accordion("기술 스택", open=False):
                        gr.Markdown("""
## AI / 에이전트 프레임워크
- **LangGraph 0.2.x**: 멀티에이전트 워크플로우 오케스트레이션
- **CrewAI 0.80+**: 에이전트 협업 프레임워크
- **Ollama**: 로컬 LLM/VLM 서빙 (llama3.3:70b, qwen2.5, llava-next)
- **PyAutoGen 0.4+**: Agentic AI

## 딥러닝 / ML
- **PyTorch 2.5+**: 딥러닝 백엔드
- **Transformers 4.47+**: AI 텍스트 탐지, NLP 파이프라인
- **Prototypical Networks**: 퓨샷 학습 (새 딥페이크 기법 적응)
- **ONNX Runtime**: 엣지 최적화 + INT8 양자화

## 컴퓨터 비전
- **OpenCV 4.10**: 영상 처리, 프레임 추출
- **MediaPipe 0.10**: 얼굴 랜드마크 468포인트, Face Mesh
- **InsightFace 0.7+**: 얼굴 인식/검출
- **Dlib 19.24+**: 보조 얼굴 분석

## 오디오 / 음성
- **Librosa 0.10**: 오디오 특징 추출 (MFCC, ZCR, Spectral)
- **OpenAI Whisper**: 음성 전사 (교차 모달 검증)
- **SpeechBrain 1.0+**: 음성 처리
- **Resemblyzer 0.1+**: 화자 임베딩, 화자 일관성

## 생체신호
- **HeartPy 1.2+**: rPPG 심박 분석
- **NeuroKit2 0.2+**: 생리 신호 처리
- **BiospPy 2.2+**: 생체 신호 처리

## OCR / 문서
- **PaddleOCR 2.7+**: 텍스트 추출 + 위치 검출
- **PaddlePaddle 2.6+**: OCR 딥러닝 백엔드
- **Pytesseract 0.3+**: 폴백 OCR

## 콘텐츠 출처 / 포렌식
- **C2PA-Python 0.27+**: 콘텐츠 출처 인증 (Adobe/Microsoft/BBC 표준)
- **yt-dlp**: 1000+ 플랫폼 미디어 다운로드

## API / 웹
- **Gradio 6.x**: 웹 UI (사이드바 레이아웃)
- **FastAPI 0.115+**: REST API (OpenAPI/Swagger)
- **Uvicorn 0.32+**: ASGI 서버

## 모니터링 / 로깅
- **MLflow 2.18+**: 실험 추적
- **Loguru 0.7+**: 구조화 로깅
- **ChromaDB 0.5+**: 벡터 DB / 유사도 검색
                        """)

                # ---- PAGE: ADAG Dashboard ----
                with gr.Column(visible=False) as page_adag_dashboard:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>ADAG 대시보드</h2>
                        <p>Anti-Detection Adversarial Generator - Red Team 모듈 현황 및 아키텍처</p>
                    </div>
                    """, elem_classes=["page-header"])

                    gr.HTML(get_adag_dashboard_html())

                # ---- PAGE: ADAG Media Test ----
                with gr.Column(visible=False) as page_adag_media:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>미디어 테스트</h2>
                        <p>이미지/비디오에 적대적 교란을 적용하여 탐지 우회율을 측정합니다.</p>
                    </div>
                    """, elem_classes=["page-header"])

                    with gr.Row():
                        with gr.Column(scale=1):
                            adag_media_file = gr.File(
                                label="미디어 파일 (비디오/이미지)",
                                file_types=["video", "image"],
                                type="filepath"
                            )

                            gr.Markdown("### 적용 모듈")
                            with gr.Row():
                                adag_m_bio = gr.Checkbox(
                                    label="BiologicalSignal", value=True,
                                    info="rPPG/Blink 주입"
                                )
                                adag_m_gan = gr.Checkbox(
                                    label="GANFingerprint", value=True,
                                    info="주파수 패턴 교란"
                                )
                            with gr.Row():
                                adag_m_temporal = gr.Checkbox(
                                    label="Temporal", value=True,
                                    info="시간적 일관성 조작"
                                )

                            gr.Markdown("### 파라미터")
                            adag_m_intensity = gr.Slider(
                                minimum=0.01, maximum=0.5, value=0.03, step=0.01,
                                label="교란 강도 (Intensity)",
                                info="높을수록 탐지 우회 효과 증가, 품질 저하"
                            )
                            adag_m_heart_rate = gr.Slider(
                                minimum=60, maximum=100, value=72, step=1,
                                label="주입 심박수 (BPM)",
                                info="BiologicalSignal 모듈 파라미터"
                            )

                            adag_media_run_btn = gr.Button(
                                "미디어 테스트 실행", variant="primary", size="lg"
                            )

                        with gr.Column(scale=2):
                            adag_media_result_html = gr.HTML(label="테스트 결과")

                    with gr.Tabs():
                        with gr.Tab("상세 리포트"):
                            adag_media_report_md = gr.Markdown(
                                value="미디어 테스트를 실행하면 리포트가 표시됩니다."
                            )
                        with gr.Tab("원본 데이터 (JSON)"):
                            adag_media_json = gr.Code(
                                label="전체 결과 (JSON)",
                                language="json",
                                lines=15
                            )
                        with gr.Tab("DER 매트릭스"):
                            gr.Markdown("""
**DER 매트릭스** - 여러 교란 강도(0.01, 0.02, 0.03, 0.05)에서 자동 반복 테스트하여 탐지 우회율 변화를 측정합니다.
                            """)
                            adag_der_file = gr.File(
                                label="DER 평가용 파일 업로드",
                                file_types=["video", "image"],
                                type="filepath"
                            )
                            adag_der_run_btn = gr.Button(
                                "DER 매트릭스 평가 실행", variant="primary", size="lg"
                            )
                            adag_der_result_html = gr.HTML(label="DER 매트릭스 결과")
                            with gr.Accordion("DER 원본 데이터 (JSON)", open=False):
                                adag_der_json = gr.Code(
                                    label="DER 결과 (JSON)",
                                    language="json",
                                    lines=15
                                )

                    # Media test event handlers
                    adag_media_run_btn.click(
                        fn=run_adag_media_analysis,
                        inputs=[
                            adag_media_file,
                            adag_m_bio, adag_m_gan, adag_m_temporal,
                            adag_m_intensity, adag_m_heart_rate,
                        ],
                        outputs=[adag_media_result_html, adag_media_report_md, adag_media_json]
                    )
                    adag_der_run_btn.click(
                        fn=run_adag_der_evaluation,
                        inputs=[adag_der_file],
                        outputs=[adag_der_result_html, adag_der_json]
                    )

                # ---- PAGE: ADAG Text Test ----
                with gr.Column(visible=False) as page_adag_text:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>텍스트 테스트</h2>
                        <p>AI 생성 텍스트에 인간화 교란을 적용하여 Before/After 비교 분석합니다.</p>
                    </div>
                    """, elem_classes=["page-header"])

                    with gr.Row():
                        with gr.Column(scale=1):
                            adag_text_input = gr.Textbox(
                                label="AI 생성 텍스트",
                                placeholder="AI가 생성한 텍스트를 입력하세요...",
                                lines=8
                            )

                            gr.Markdown("### 파라미터")
                            adag_t_intensity = gr.Slider(
                                minimum=0.01, maximum=0.5, value=0.03, step=0.01,
                                label="교란 강도 (Intensity)",
                                info="높을수록 인간화 효과 증가"
                            )
                            adag_t_lang = gr.Radio(
                                choices=["ko", "en"], value="ko",
                                label="텍스트 언어"
                            )

                            adag_text_run_btn = gr.Button(
                                "텍스트 테스트 실행", variant="primary", size="lg"
                            )

                        with gr.Column(scale=2):
                            adag_text_result_html = gr.HTML(label="테스트 결과")

                    with gr.Tabs():
                        with gr.Tab("Before / After 비교"):
                            adag_text_before_after = gr.Markdown(
                                value="텍스트 테스트를 실행하면 Before/After 비교가 표시됩니다."
                            )
                        with gr.Tab("상세 리포트"):
                            adag_text_report_md = gr.Markdown(
                                value="텍스트 테스트를 실행하면 리포트가 표시됩니다."
                            )
                        with gr.Tab("원본 데이터 (JSON)"):
                            adag_text_json = gr.Code(
                                label="전체 결과 (JSON)",
                                language="json",
                                lines=15
                            )

                    # Text test event handler - wrapper to format Before/After
                    def _run_text_and_format(text_input, intensity, lang):
                        result_html, report_md, json_data, humanized = run_adag_text_analysis(
                            text_input, intensity, lang
                        )
                        if humanized:
                            before_after_md = f"### Before (원본)\n\n{text_input}\n\n---\n\n### After (인간화)\n\n{humanized}"
                        else:
                            before_after_md = "텍스트 테스트를 실행하면 Before/After 비교가 표시됩니다."
                        return result_html, before_after_md, report_md, json_data

                    adag_text_run_btn.click(
                        fn=_run_text_and_format,
                        inputs=[adag_text_input, adag_t_intensity, adag_t_lang],
                        outputs=[adag_text_result_html, adag_text_before_after,
                                 adag_text_report_md, adag_text_json]
                    )

        # ==========================================
        # Navigation Event Handlers
        # ==========================================
        pages = [page_dashboard, page_single, page_batch, page_system,
                 page_adag_dashboard, page_adag_media, page_adag_text]

        def show_page(idx):
            return [gr.update(visible=(i == idx)) for i in range(7)]

        nav_dashboard.click(fn=lambda: show_page(0), outputs=pages)
        nav_single.click(fn=lambda: show_page(1), outputs=pages)
        nav_batch.click(fn=lambda: show_page(2), outputs=pages)
        nav_system.click(fn=lambda: show_page(3), outputs=pages)
        nav_adag_dash.click(fn=lambda: show_page(4), outputs=pages)
        nav_adag_media.click(fn=lambda: show_page(5), outputs=pages)
        nav_adag_text.click(fn=lambda: show_page(6), outputs=pages)

    return demo


def main():
    """메인 Gradio 애플리케이션 실행"""
    logger.info("Launching TruthLens Gradio UI (Sidebar Layout)...")

    custom_css = load_custom_css()
    demo = create_ui()

    nav_js = """
    () => {
        // Sidebar navigation active state
        document.addEventListener('click', function(e) {
            var btn = e.target.closest('.sidebar-nav-btn');
            if (btn) {
                document.querySelectorAll('.sidebar-nav-btn').forEach(function(el) {
                    el.classList.remove('active');
                });
                btn.classList.add('active');
            }
        });
    }
    """

    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
        theme=gr.themes.Soft(),
        css=custom_css,
        js=nav_js
    )


if __name__ == "__main__":
    main()
