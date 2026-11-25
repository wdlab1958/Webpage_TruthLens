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
import yaml

from main import TruthLensDeepfakeDetector
from media_downloader import get_media_downloader, is_url
from ui_utils import (
    create_confidence_html,
    create_analysis_scores_html,
    generate_evidence_html,
    create_details_dataframe,
    create_batch_results_dataframe,
    format_timestamp,
    create_system_info_markdown,
    create_system_overview_html
)
from adag_manager import ADAGManager, ADAGConfig
from ollama_client import get_ollama_manager, reset_ollama_manager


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
    """ADAG 대시보드 페이지 HTML 생성 (dark-mode compatible inline styles)"""
    S = "box-shadow:0 1px 3px rgba(0,0,0,0.3)"
    C = "background:rgba(255,255,255,0.06); border:1px solid rgba(148,163,184,0.15); border-radius:12px"
    H = "font-size:17px; font-weight:700; color:#e2e8f0; margin:0 0 16px; letter-spacing:-0.2px;"
    return f"""
    <div style="margin-bottom:32px; font-family:'Inter',-apple-system,sans-serif;">

        <!-- Stats Cards -->
        <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:32px;">
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#94a3b8; font-weight:500; margin-bottom:10px;">ADAG Modules</div>
                    <div style="font-size:32px; font-weight:800; color:#f1f5f9; line-height:1; letter-spacing:-0.5px;">4</div>
                    <div style="font-size:12px; color:#64748b; margin-top:4px;">Red Team Active</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#ef4444; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
                </div>
            </div>
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#94a3b8; font-weight:500; margin-bottom:10px;">Blue Team Targets</div>
                    <div style="font-size:32px; font-weight:800; color:#f1f5f9; line-height:1; letter-spacing:-0.5px;">7</div>
                    <div style="font-size:12px; color:#64748b; margin-top:4px;">Detection Agents</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#3b82f6; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
                </div>
            </div>
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#94a3b8; font-weight:500; margin-bottom:10px;">Evaluation Metrics</div>
                    <div style="font-size:32px; font-weight:800; color:#f1f5f9; line-height:1; letter-spacing:-0.5px;">2</div>
                    <div style="font-size:12px; color:#64748b; margin-top:4px;">DER + QDI</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#f59e0b; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><polyline points="22,12 18,12 15,21 9,3 6,12 2,12"/></svg>
                </div>
            </div>
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#94a3b8; font-weight:500; margin-bottom:10px;">System Status</div>
                    <div style="font-size:32px; font-weight:800; color:#10b981; line-height:1;">Ready</div>
                    <div style="font-size:12px; color:#10b981; margin-top:4px;">All modules operational</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#10b981; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
                </div>
            </div>
        </div>

        <!-- Module Status -->
        <h3 style="{H}">ADAG Module Status</h3>
        <div style="display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:16px; margin-bottom:32px;">
            <div style="{C}; padding:20px 22px; {S}; border-left:3px solid #ef4444;">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#ef4444;"></div>
                        <span style="font-weight:700; font-size:15px; color:#f1f5f9;">BiologicalSignal</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.15); color:#34d399;">&#x25CF; ready</span>
                </div>
                <div style="font-size:13px; color:#94a3b8; line-height:1.6;">rPPG heart rate injection, blink signal manipulation</div>
                <div style="font-size:12px; color:#64748b; margin-top:4px;">Target: rPPG Agent</div>
            </div>
            <div style="{C}; padding:20px 22px; {S}; border-left:3px solid #f59e0b;">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#f59e0b;"></div>
                        <span style="font-weight:700; font-size:15px; color:#f1f5f9;">GANFingerprint</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.15); color:#34d399;">&#x25CF; ready</span>
                </div>
                <div style="font-size:13px; color:#94a3b8; line-height:1.6;">FFT masking, Camera ISP simulation, JPEG naturalization</div>
                <div style="font-size:12px; color:#64748b; margin-top:4px;">Target: Visual Forensics Agent</div>
            </div>
            <div style="{C}; padding:20px 22px; {S}; border-left:3px solid #8b5cf6;">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#8b5cf6;"></div>
                        <span style="font-weight:700; font-size:15px; color:#f1f5f9;">Temporal</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.15); color:#34d399;">&#x25CF; ready</span>
                </div>
                <div style="font-size:13px; color:#94a3b8; line-height:1.6;">Micro-motion, motion blur, lighting synchronization</div>
                <div style="font-size:12px; color:#64748b; margin-top:4px;">Target: Temporal Agent</div>
            </div>
            <div style="{C}; padding:20px 22px; {S}; border-left:3px solid #3b82f6;">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#3b82f6;"></div>
                        <span style="font-weight:700; font-size:15px; color:#f1f5f9;">TextHumanizer</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.15); color:#34d399;">&#x25CF; ready</span>
                </div>
                <div style="font-size:13px; color:#94a3b8; line-height:1.6;">Statistical noise, typo injection, style transformation</div>
                <div style="font-size:12px; color:#64748b; margin-top:4px;">Target: Document Agent</div>
            </div>
        </div>

        <!-- Evaluation Metrics -->
        <h3 style="{H}">Evaluation Metrics</h3>
        <div style="display:grid; grid-template-columns:repeat(2,1fr); gap:16px; margin-bottom:32px;">
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S}; border-left:3px solid #ef4444;">
                <div>
                    <div style="font-size:14px; font-weight:700; color:#f1f5f9; margin-bottom:6px;">DER (Detection Evasion Rate)</div>
                    <div style="font-size:13px; color:#94a3b8; line-height:1.6;">
                        Rate at which ADAG-processed content evades TruthLens detection.
                        Higher values indicate detection vulnerabilities.
                    </div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:rgba(239,68,68,0.15); display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="20" height="20" fill="none" stroke="#ef4444" stroke-width="2" viewBox="0 0 24 24"><path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
                </div>
            </div>
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S}; border-left:3px solid #f59e0b;">
                <div>
                    <div style="font-size:14px; font-weight:700; color:#f1f5f9; margin-bottom:6px;">QDI (Quality Degradation Index)</div>
                    <div style="font-size:13px; color:#94a3b8; line-height:1.6;">
                        Quality change after perturbation applied.
                        SSIM/PSNR-based composite score (0-1, higher is better).
                    </div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:rgba(245,158,11,0.15); display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="20" height="20" fill="none" stroke="#f59e0b" stroke-width="2" viewBox="0 0 24 24"><polyline points="22,12 18,12 15,21 9,3 6,12 2,12"/></svg>
                </div>
            </div>
        </div>

        <!-- Architecture Diagram -->
        <h3 style="{H}">Red Team - Blue Team Architecture</h3>
        <div style="{C}; padding:24px; {S}; margin-bottom:32px;">
            <pre style="font-family:'JetBrains Mono','Courier New',monospace; font-size:13px;
                 color:#cbd5e1; margin:0; line-height:1.8; overflow-x:auto;">
 [AI Content] ──────> [ADAG Pipeline] ──────> [Humanized Output]
   (Original)       BiologicalSignal             (Perturbed)
                    GANFingerprint                    │
                    Temporal                          ▼
                    TextHumanizer          [TruthLens Detection]
                                                      │
                                                      ▼
 [Hardened Detection] ◀── [Vulnerability Analysis] ◀── [Detection Result]</pre>
        </div>

        <!-- Module Mapping Table -->
        <h3 style="{H}">Module Mapping</h3>
        <div style="{C}; padding:0; {S}; margin-bottom:32px; overflow:hidden;">
            <table style="width:100%; border-collapse:collapse;">
                <thead>
                    <tr style="background:rgba(148,163,184,0.08);">
                        <th style="padding:12px 18px; text-align:left; font-size:13px; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">ADAG Module</th>
                        <th style="padding:12px 18px; text-align:left; font-size:13px; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">Target TruthLens Agent</th>
                        <th style="padding:12px 18px; text-align:center; font-size:13px; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">DER Contribution</th>
                    </tr>
                </thead>
                <tbody>
                    <tr><td style="padding:10px 18px; font-size:13px; border-bottom:1px solid rgba(148,163,184,0.08); font-weight:600; color:#e2e8f0;">BiologicalSignalInjector</td>
                        <td style="padding:10px 18px; font-size:13px; border-bottom:1px solid rgba(148,163,184,0.08); color:#cbd5e1;">rPPG Agent</td>
                        <td style="padding:10px 18px; font-size:13px; text-align:center; font-weight:700; color:#ef4444; border-bottom:1px solid rgba(148,163,184,0.08);">+25%</td></tr>
                    <tr><td style="padding:10px 18px; font-size:13px; border-bottom:1px solid rgba(148,163,184,0.08); font-weight:600; color:#e2e8f0;">GANFingerprintDisruptor</td>
                        <td style="padding:10px 18px; font-size:13px; border-bottom:1px solid rgba(148,163,184,0.08); color:#cbd5e1;">Visual Forensics Agent</td>
                        <td style="padding:10px 18px; font-size:13px; text-align:center; font-weight:700; color:#ef4444; border-bottom:1px solid rgba(148,163,184,0.08);">+18%</td></tr>
                    <tr><td style="padding:10px 18px; font-size:13px; border-bottom:1px solid rgba(148,163,184,0.08); font-weight:600; color:#e2e8f0;">TemporalManipulator</td>
                        <td style="padding:10px 18px; font-size:13px; border-bottom:1px solid rgba(148,163,184,0.08); color:#cbd5e1;">Temporal Agent</td>
                        <td style="padding:10px 18px; font-size:13px; text-align:center; font-weight:700; color:#ef4444; border-bottom:1px solid rgba(148,163,184,0.08);">+12%</td></tr>
                    <tr><td style="padding:10px 18px; font-size:13px; font-weight:600; color:#e2e8f0;">TextHumanizer</td>
                        <td style="padding:10px 18px; font-size:13px; color:#cbd5e1;">Document Agent</td>
                        <td style="padding:10px 18px; font-size:13px; text-align:center; font-weight:700; color:#ef4444;">+15%</td></tr>
                </tbody>
            </table>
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
    """대시보드 페이지 HTML 생성 (fully inline styled)"""
    S = "box-shadow:0 1px 2px rgba(0,0,0,0.05)"
    C = "background:#fff; border:1px solid #e2e8f0; border-radius:12px"
    return f"""
    <div style="margin-bottom:32px; font-family:'Inter',-apple-system,sans-serif;">

        <!-- Stats Cards -->
        <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:32px;">
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#475569; font-weight:500; margin-bottom:10px;">Detection Modules</div>
                    <div style="font-size:32px; font-weight:800; color:#0f172a; line-height:1; letter-spacing:-0.5px;">4+1</div>
                    <div style="font-size:12px; color:#94a3b8; margin-top:4px;">Blue Team + Red Team</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#3b82f6; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
                </div>
            </div>
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#475569; font-weight:500; margin-bottom:10px;">Supported Formats</div>
                    <div style="font-size:32px; font-weight:800; color:#0f172a; line-height:1; letter-spacing:-0.5px;">15+</div>
                    <div style="font-size:12px; color:#94a3b8; margin-top:4px;">Video, Image, Audio</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#10b981; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14,2 14,8 20,8"/></svg>
                </div>
            </div>
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#475569; font-weight:500; margin-bottom:10px;">URL Platforms</div>
                    <div style="font-size:32px; font-weight:800; color:#0f172a; line-height:1; letter-spacing:-0.5px;">1,000+</div>
                    <div style="font-size:12px; color:#94a3b8; margin-top:4px;">YouTube, SNS, etc.</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#8b5cf6; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 014 10 15.3 15.3 0 01-4 10 15.3 15.3 0 01-4-10 15.3 15.3 0 014-10z"/></svg>
                </div>
            </div>
            <div style="{C}; padding:22px 24px; display:flex; align-items:flex-start; justify-content:space-between; {S};">
                <div>
                    <div style="font-size:13px; color:#475569; font-weight:500; margin-bottom:10px;">System Status</div>
                    <div style="font-size:32px; font-weight:800; color:#10b981; line-height:1;">Ready</div>
                    <div style="font-size:12px; color:#10b981; margin-top:4px;">All modules operational</div>
                </div>
                <div style="width:46px; height:46px; border-radius:8px; background:#f59e0b; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
                    <svg width="22" height="22" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24"><polyline points="22,12 18,12 15,21 9,3 6,12 2,12"/></svg>
                </div>
            </div>
        </div>

        <!-- Detection Module Status -->
        <h3 style="font-size:17px; font-weight:700; color:#0f172a; margin:0 0 16px; letter-spacing:-0.2px;">Detection Module Status</h3>
        <div style="display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:16px; margin-bottom:32px;">
            <div style="{C}; padding:20px 22px; {S};">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#3b82f6;"></div>
                        <span style="font-weight:700; font-size:15px; color:#0f172a;">Visual Analysis</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
                </div>
                <div style="font-size:13px; color:#475569; line-height:1.6;">Face manipulation, frequency artifacts, compression traces, GAN fingerprint</div>
                <div style="font-size:12px; color:#94a3b8; margin-top:4px;">Agent: VLM + OpenCV Pipeline</div>
            </div>
            <div style="{C}; padding:20px 22px; {S};">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#8b5cf6;"></div>
                        <span style="font-weight:700; font-size:15px; color:#0f172a;">Audio Analysis</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
                </div>
                <div style="font-size:13px; color:#475569; line-height:1.6;">Voice cloning, TTS detection, A/V sync, speaker consistency</div>
                <div style="font-size:12px; color:#94a3b8; margin-top:4px;">Agent: Librosa + Whisper</div>
            </div>
            <div style="{C}; padding:20px 22px; {S};">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#10b981;"></div>
                        <span style="font-weight:700; font-size:15px; color:#0f172a;">Biological Signal</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
                </div>
                <div style="font-size:13px; color:#475569; line-height:1.6;">rPPG heart rate (42-180 BPM), blink pattern (15-20/min)</div>
                <div style="font-size:12px; color:#94a3b8; margin-top:4px;">Agent: HeartPy + MediaPipe</div>
            </div>
            <div style="{C}; padding:20px 22px; {S};">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#f59e0b;"></div>
                        <span style="font-weight:700; font-size:15px; color:#0f172a;">Multimodal Fusion</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
                </div>
                <div style="font-size:13px; color:#475569; line-height:1.6;">Weighted fusion, cross-validation, XAI explanation, evidence chain</div>
                <div style="font-size:12px; color:#94a3b8; margin-top:4px;">Agent: Ensemble + LangGraph</div>
            </div>
            <div style="{C}; padding:20px 22px; {S}; border-left:3px solid #ef4444;">
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:8px;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <div style="width:9px; height:9px; border-radius:50%; background:#ef4444;"></div>
                        <span style="font-weight:700; font-size:15px; color:#0f172a;">ADAG Red Team</span>
                    </div>
                    <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
                </div>
                <div style="font-size:13px; color:#475569; line-height:1.6;">BiologicalSignal, GANFingerprint, Temporal, TextHumanizer</div>
                <div style="font-size:12px; color:#94a3b8; margin-top:4px;">4 adversarial modules active</div>
            </div>
        </div>

        <!-- Services Health -->
        <h3 style="font-size:17px; font-weight:700; color:#0f172a; margin:0 0 16px; letter-spacing:-0.2px;">Services Health</h3>
        <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-bottom:32px;">
            <div style="{C}; padding:18px 22px; display:flex; align-items:center; justify-content:space-between; {S};">
                <div style="display:flex; align-items:center; gap:12px;">
                    <div style="width:36px; height:36px; border-radius:8px; background:#f1f5f9; display:flex; align-items:center; justify-content:center;">
                        <svg width="18" height="18" fill="none" stroke="#475569" stroke-width="2" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>
                    </div>
                    <div>
                        <div style="font-size:14px; font-weight:600; color:#0f172a;">FastAPI Server</div>
                        <div style="font-size:12px; color:#94a3b8;">Port: 8888</div>
                    </div>
                </div>
                <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
            </div>
            <div style="{C}; padding:18px 22px; display:flex; align-items:center; justify-content:space-between; {S};">
                <div style="display:flex; align-items:center; gap:12px;">
                    <div style="width:36px; height:36px; border-radius:8px; background:#f1f5f9; display:flex; align-items:center; justify-content:center;">
                        <svg width="18" height="18" fill="none" stroke="#475569" stroke-width="2" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09"/></svg>
                    </div>
                    <div>
                        <div style="font-size:14px; font-weight:600; color:#0f172a;">Gradio UI</div>
                        <div style="font-size:12px; color:#94a3b8;">Port: 8888 (mounted)</div>
                    </div>
                </div>
                <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
            </div>
            <div style="{C}; padding:18px 22px; display:flex; align-items:center; justify-content:space-between; {S};">
                <div style="display:flex; align-items:center; gap:12px;">
                    <div style="width:36px; height:36px; border-radius:8px; background:#f1f5f9; display:flex; align-items:center; justify-content:center;">
                        <svg width="18" height="18" fill="none" stroke="#475569" stroke-width="2" viewBox="0 0 24 24"><path d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z"/></svg>
                    </div>
                    <div>
                        <div style="font-size:14px; font-weight:600; color:#0f172a;">Ollama LLM</div>
                        <div style="font-size:12px; color:#94a3b8;">Port: 11434</div>
                    </div>
                </div>
                <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
            </div>
            <div style="{C}; padding:18px 22px; display:flex; align-items:center; justify-content:space-between; {S};">
                <div style="display:flex; align-items:center; gap:12px;">
                    <div style="width:36px; height:36px; border-radius:8px; background:#f1f5f9; display:flex; align-items:center; justify-content:center;">
                        <svg width="18" height="18" fill="none" stroke="#475569" stroke-width="2" viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 013 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
                    </div>
                    <div>
                        <div style="font-size:14px; font-weight:600; color:#0f172a;">Landing Page</div>
                        <div style="font-size:12px; color:#94a3b8;">Port: 8889</div>
                    </div>
                </div>
                <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
            </div>
            <div style="{C}; padding:18px 22px; display:flex; align-items:center; justify-content:space-between; {S};">
                <div style="display:flex; align-items:center; gap:12px;">
                    <div style="width:36px; height:36px; border-radius:8px; background:#f1f5f9; display:flex; align-items:center; justify-content:center;">
                        <svg width="18" height="18" fill="none" stroke="#475569" stroke-width="2" viewBox="0 0 24 24"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
                    </div>
                    <div>
                        <div style="font-size:14px; font-weight:600; color:#0f172a;">Task Queue</div>
                        <div style="font-size:12px; color:#94a3b8;">4 Workers Active</div>
                    </div>
                </div>
                <span style="font-size:12px; padding:4px 12px; border-radius:20px; font-weight:600; background:rgba(16,185,129,0.1); color:#10b981;">&#x25CF; healthy</span>
            </div>
        </div>

        <!-- Quick Links -->
        <h3 style="font-size:17px; font-weight:700; color:#0f172a; margin:0 0 16px; letter-spacing:-0.2px;">Quick Links</h3>
        <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:16px;">
            <div style="{C}; padding:22px 24px; cursor:pointer; {S};" onclick="document.querySelector('#nav-single button').click()">
                <div style="width:40px; height:40px; border-radius:8px; background:rgba(59,130,246,0.1); display:inline-flex; align-items:center; justify-content:center; margin-bottom:12px;">
                    <svg width="20" height="20" fill="none" stroke="#3b82f6" stroke-width="2" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                </div>
                <div style="font-size:14px; font-weight:700; color:#3b82f6; margin-bottom:4px; text-decoration:underline; text-underline-offset:2px;">Single Analysis</div>
                <div style="font-size:12.5px; color:#94a3b8;">Analyze file or URL for deepfakes</div>
            </div>
            <div style="{C}; padding:22px 24px; cursor:pointer; {S};" onclick="document.querySelector('#nav-batch button').click()">
                <div style="width:40px; height:40px; border-radius:8px; background:rgba(16,185,129,0.1); display:inline-flex; align-items:center; justify-content:center; margin-bottom:12px;">
                    <svg width="20" height="20" fill="none" stroke="#10b981" stroke-width="2" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg>
                </div>
                <div style="font-size:14px; font-weight:700; color:#10b981; margin-bottom:4px; text-decoration:underline; text-underline-offset:2px;">Batch Analysis</div>
                <div style="font-size:12.5px; color:#94a3b8;">Process multiple files at once</div>
            </div>
            <div style="{C}; padding:22px 24px; cursor:pointer; {S};" onclick="document.querySelector('#nav-system button').click()">
                <div style="width:40px; height:40px; border-radius:8px; background:rgba(139,92,246,0.1); display:inline-flex; align-items:center; justify-content:center; margin-bottom:12px;">
                    <svg width="20" height="20" fill="none" stroke="#8b5cf6" stroke-width="2" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
                </div>
                <div style="font-size:14px; font-weight:700; color:#8b5cf6; margin-bottom:4px; text-decoration:underline; text-underline-offset:2px;">System Info</div>
                <div style="font-size:12.5px; color:#94a3b8;">View technical architecture</div>
            </div>
            <div style="{C}; padding:22px 24px; cursor:pointer; {S};" onclick="document.querySelector('#nav-adag-dash button').click()">
                <div style="width:40px; height:40px; border-radius:8px; background:rgba(239,68,68,0.1); display:inline-flex; align-items:center; justify-content:center; margin-bottom:12px;">
                    <svg width="20" height="20" fill="none" stroke="#ef4444" stroke-width="2" viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
                </div>
                <div style="font-size:14px; font-weight:700; color:#ef4444; margin-bottom:4px; text-decoration:underline; text-underline-offset:2px;">ADAG Red Team</div>
                <div style="font-size:12.5px; color:#94a3b8;">Adversarial testing dashboard</div>
            </div>
        </div>
    </div>
    """


# ============================================================
# Settings Page Backend Handlers
# ============================================================
def check_ollama_status() -> str:
    """Check Ollama server connection status and return HTML."""
    try:
        manager = get_ollama_manager()
        status = manager.check_server_status()

        if status.get("connected"):
            return f"""
            <div style="padding:16px; background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.3);
                 border-radius:10px; display:flex; align-items:center; gap:12px;">
                <div style="width:12px; height:12px; border-radius:50%; background:#10b981; flex-shrink:0;"></div>
                <div>
                    <div style="font-weight:700; color:#065f46; font-size:14px;">Connected</div>
                    <div style="font-size:12px; color:#047857;">
                        Server: {status.get('host', 'N/A')} | Version: {status.get('version', 'N/A')}
                    </div>
                </div>
            </div>
            """
        else:
            return f"""
            <div style="padding:16px; background:rgba(239,68,68,0.08); border:1px solid rgba(239,68,68,0.3);
                 border-radius:10px; display:flex; align-items:center; gap:12px;">
                <div style="width:12px; height:12px; border-radius:50%; background:#ef4444; flex-shrink:0;"></div>
                <div>
                    <div style="font-weight:700; color:#991b1b; font-size:14px;">Disconnected</div>
                    <div style="font-size:12px; color:#b91c1c;">
                        {status.get('host', 'N/A')} | Error: {status.get('error', 'Unknown')}
                    </div>
                </div>
            </div>
            """
    except Exception as e:
        return f"""
        <div style="padding:16px; background:#fee2e2; border:1px solid #ef4444; border-radius:10px; color:#991b1b;">
            Error checking status: {str(e)}
        </div>
        """


def load_installed_models():
    """Load installed models and return HTML table + dropdown updates."""
    try:
        manager = get_ollama_manager()
        models = manager.list_installed_models()

        if not models:
            html = '<div style="padding:16px; color:#64748b;">No models found or server unavailable.</div>'
            model_names = []
        else:
            html = """
            <div style="overflow:hidden; border-radius:10px; border:1px solid rgba(148,163,184,0.2);">
            <table style="width:100%; border-collapse:collapse; font-size:13px; color:inherit;">
                <thead>
                    <tr style="background:rgba(148,163,184,0.1);">
                        <th style="padding:10px 14px; text-align:left; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.2);">Model</th>
                        <th style="padding:10px 14px; text-align:center; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.2);">Size</th>
                        <th style="padding:10px 14px; text-align:center; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.2);">Parameters</th>
                        <th style="padding:10px 14px; text-align:center; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.2);">Quantization</th>
                    </tr>
                </thead>
                <tbody>
            """
            for m in models:
                html += f"""
                    <tr>
                        <td style="padding:8px 14px; font-weight:600; color:#e2e8f0; border-bottom:1px solid rgba(148,163,184,0.1);">{m['name']}</td>
                        <td style="padding:8px 14px; text-align:center; color:#cbd5e1; border-bottom:1px solid rgba(148,163,184,0.1);">{m['size']}</td>
                        <td style="padding:8px 14px; text-align:center; color:#cbd5e1; border-bottom:1px solid rgba(148,163,184,0.1);">{m['parameter_size']}</td>
                        <td style="padding:8px 14px; text-align:center; color:#cbd5e1; border-bottom:1px solid rgba(148,163,184,0.1);">{m['quantization']}</td>
                    </tr>
                """
            html += "</tbody></table></div>"
            model_names = [m['name'] for m in models]

        # Return: html, primary_dd, korean_dd, fast_dd, vlm_dd, crewai_dd, autogen_dd
        return (
            html,
            gr.update(choices=model_names),
            gr.update(choices=model_names),
            gr.update(choices=model_names),
            gr.update(choices=model_names),
            gr.update(choices=model_names),
            gr.update(choices=model_names),
        )
    except Exception as e:
        error_html = f'<div style="padding:16px; color:#ef4444;">Error loading models: {str(e)}</div>'
        return (error_html, gr.update(), gr.update(), gr.update(), gr.update(), gr.update(), gr.update())


def load_current_settings():
    """Load current settings from config files and return as tuple (33 values)."""
    try:
        manager = get_ollama_manager()
        config = manager.config

        llm = config.get('llm', {})
        vlm = config.get('vlm', {})
        ollama = config.get('ollama', {})

        # Load agents config
        agents_config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
        agents_config = {}
        if agents_config_path.exists():
            with open(agents_config_path, 'r', encoding='utf-8') as f:
                agents_config = yaml.safe_load(f) or {}

        langgraph_cfg = agents_config.get('langgraph', {})
        crewai_cfg = agents_config.get('crewai', {})
        autogen_cfg = agents_config.get('autogen', {})

        return (
            # LLM models (1-9)
            llm.get('primary', {}).get('model', 'llama3.2:3b'),
            llm.get('primary', {}).get('temperature', 0.1),
            llm.get('primary', {}).get('context_length', 8192),
            llm.get('korean', {}).get('model', 'qwen2.5:7b'),
            llm.get('korean', {}).get('temperature', 0.1),
            llm.get('korean', {}).get('context_length', 8192),
            llm.get('fast', {}).get('model', 'llama3.2:3b'),
            llm.get('fast', {}).get('temperature', 0.1),
            llm.get('fast', {}).get('context_length', 4096),
            # VLM (10-12)
            vlm.get('primary', {}).get('model', 'llama3.2-vision:latest'),
            vlm.get('primary', {}).get('temperature', 0.1),
            vlm.get('primary', {}).get('context_length', 4096),
            # Ollama server (13-15)
            ollama.get('host', 'http://localhost:11434'),
            ollama.get('timeout', 300),
            ollama.get('retry_count', 3),
            # Agent frameworks enable (16-18)
            True,  # LangGraph always enabled
            crewai_cfg.get('enabled', False),
            autogen_cfg.get('enabled', False),
            # CrewAI verbose (19)
            crewai_cfg.get('verbose', False),
            # AutoGen max_rounds (20)
            autogen_cfg.get('max_rounds', 3),
            # LangGraph extended (21-23)
            langgraph_cfg.get('enable_checkpoint', False),
            langgraph_cfg.get('human_review', False),
            langgraph_cfg.get('human_review_threshold', 0.4),
            # CrewAI extended (24-27)
            crewai_cfg.get('model_name', 'ollama/llama3.2:3b'),
            crewai_cfg.get('process_mode', 'sequential'),
            crewai_cfg.get('enable_memory', False),
            crewai_cfg.get('max_iter', 3),
            # AutoGen extended (28-32)
            autogen_cfg.get('model_name', 'llama3.2:3b'),
            autogen_cfg.get('debate_mode', '1v1'),
            autogen_cfg.get('debate_threshold_low', 0.35),
            autogen_cfg.get('debate_threshold_high', 0.65),
            autogen_cfg.get('always_debate', False),
            # Distributed (33)
            ollama.get('load_balancing', 'round_robin'),
        )
    except Exception as e:
        logger.error(f"Failed to load settings: {e}")
        return (
            'llama3.2:3b', 0.1, 8192,
            'qwen2.5:7b', 0.1, 8192,
            'llama3.2:3b', 0.1, 4096,
            'llama3.2-vision:latest', 0.1, 4096,
            'http://localhost:11434', 300, 3,
            True, False, False, False, 3,
            # LangGraph extended
            False, False, 0.4,
            # CrewAI extended
            'ollama/llama3.2:3b', 'sequential', False, 3,
            # AutoGen extended
            'llama3.2:3b', '1v1', 0.35, 0.65, False,
            # Distributed
            'round_robin',
        )


def save_model_settings(
    primary_model, primary_temp, primary_ctx,
    korean_model, korean_temp, korean_ctx,
    fast_model, fast_temp, fast_ctx,
    vlm_model, vlm_temp, vlm_ctx,
    server_url, timeout, retry_count,
    langgraph_enabled, crewai_enabled, autogen_enabled,
    crewai_verbose, autogen_max_rounds,
    # LangGraph extended
    lg_checkpoint, lg_human_review, lg_hitl_threshold,
    # CrewAI extended
    crewai_model, crewai_process, crewai_memory, crewai_max_iter,
    # AutoGen extended
    autogen_model, autogen_debate_mode, autogen_threshold_low, autogen_threshold_high, autogen_always_debate,
    # Distributed
    load_balancing,
) -> str:
    """Save model and framework settings to config files (33 params)."""
    try:
        manager = get_ollama_manager()

        new_config = {
            'llm': {
                'primary': {
                    'model': primary_model or 'llama3.2:3b',
                    'context_length': int(primary_ctx),
                    'temperature': float(primary_temp),
                },
                'korean': {
                    'model': korean_model or 'qwen2.5:7b',
                    'context_length': int(korean_ctx),
                    'temperature': float(korean_temp),
                },
                'fast': {
                    'model': fast_model or 'llama3.2:3b',
                    'context_length': int(fast_ctx),
                    'temperature': float(fast_temp),
                },
            },
            'vlm': {
                'primary': {
                    'model': vlm_model or 'llama3.2-vision:latest',
                    'context_length': int(vlm_ctx),
                    'temperature': float(vlm_temp),
                },
                'high_precision': manager.config.get('vlm', {}).get('high_precision', {}),
                'fast': manager.config.get('vlm', {}).get('fast', {}),
            },
            'embedding': manager.config.get('embedding', {}),
            'model_profiles': manager.config.get('model_profiles', {}),
            'ollama': {
                'host': server_url or 'http://localhost:11434',
                'timeout': int(timeout),
                'retry_count': int(retry_count),
                'servers': manager.config.get('ollama', {}).get('servers', []),
                'load_balancing': load_balancing or 'round_robin',
            },
        }

        if manager.save_config(new_config):
            # Also update agents_config.yaml
            agents_config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
            if agents_config_path.exists():
                with open(agents_config_path, 'r', encoding='utf-8') as f:
                    agents_config = yaml.safe_load(f) or {}

                # LangGraph settings
                if 'langgraph' not in agents_config:
                    agents_config['langgraph'] = {}
                agents_config['langgraph']['enable_checkpoint'] = bool(lg_checkpoint)
                agents_config['langgraph']['human_review'] = bool(lg_human_review)
                agents_config['langgraph']['human_review_threshold'] = float(lg_hitl_threshold)

                # CrewAI settings
                if 'crewai' not in agents_config:
                    agents_config['crewai'] = {}
                agents_config['crewai']['enabled'] = bool(crewai_enabled)
                agents_config['crewai']['verbose'] = bool(crewai_verbose)
                agents_config['crewai']['model_name'] = crewai_model or 'ollama/llama3.2:3b'
                agents_config['crewai']['process_mode'] = crewai_process or 'sequential'
                agents_config['crewai']['enable_memory'] = bool(crewai_memory)
                agents_config['crewai']['max_iter'] = int(crewai_max_iter)

                # AutoGen settings
                if 'autogen' not in agents_config:
                    agents_config['autogen'] = {}
                agents_config['autogen']['enabled'] = bool(autogen_enabled)
                agents_config['autogen']['max_rounds'] = int(autogen_max_rounds)
                agents_config['autogen']['model_name'] = autogen_model or 'llama3.2:3b'
                agents_config['autogen']['debate_mode'] = autogen_debate_mode or '1v1'
                agents_config['autogen']['debate_threshold_low'] = float(autogen_threshold_low)
                agents_config['autogen']['debate_threshold_high'] = float(autogen_threshold_high)
                agents_config['autogen']['always_debate'] = bool(autogen_always_debate)

                with open(agents_config_path, 'w', encoding='utf-8') as f:
                    yaml.dump(agents_config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

            return """
            <div style="padding:14px; background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.3);
                 border-radius:10px; color:#065f46; font-weight:600; font-size:14px;">
                Settings saved successfully
            </div>
            """
        else:
            return """
            <div style="padding:14px; background:#fee2e2; border:1px solid #ef4444;
                 border-radius:10px; color:#991b1b; font-weight:600; font-size:14px;">
                Failed to save settings
            </div>
            """
    except Exception as e:
        return f"""
        <div style="padding:14px; background:#fee2e2; border:1px solid #ef4444;
             border-radius:10px; color:#991b1b; font-size:14px;">
            Error: {str(e)}
        </div>
        """


def apply_model_changes() -> str:
    """Apply model changes by resetting the Ollama manager singleton."""
    try:
        reset_ollama_manager()
        # Re-initialize to validate
        manager = get_ollama_manager()
        status = manager.check_server_status()

        if status.get("connected"):
            return """
            <div style="padding:14px; background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.3);
                 border-radius:10px; color:#065f46; font-weight:600; font-size:14px;">
                Changes applied - Model cache reloaded, server connected
            </div>
            """
        else:
            return f"""
            <div style="padding:14px; background:rgba(245,158,11,0.08); border:1px solid rgba(245,158,11,0.3);
                 border-radius:10px; color:#92400e; font-weight:600; font-size:14px;">
                Changes applied - Warning: Server not reachable ({status.get('error', '')})
            </div>
            """
    except Exception as e:
        return f"""
        <div style="padding:14px; background:#fee2e2; border:1px solid #ef4444;
             border-radius:10px; color:#991b1b; font-size:14px;">
            Error applying changes: {str(e)}
        </div>
        """


def apply_profile_preset(profile_name: str):
    """Apply a model profile preset and return updated dropdown values + status HTML."""
    try:
        manager = get_ollama_manager()
        profiles = manager.config.get('model_profiles', {})
        profile = profiles.get(profile_name, {})

        if not profile:
            status = '<div style="padding:14px; color:#ef4444;">Unknown profile selected.</div>'
            return gr.update(), gr.update(), gr.update(), gr.update(), status

        primary = profile.get('llm_primary', 'llama3.2:3b')
        korean = profile.get('llm_korean', 'qwen2.5:7b')
        vlm_model = profile.get('vlm', 'llama3.2-vision:latest')
        fast = primary  # fast uses same as primary for profiles

        desc = profile.get('description', '')
        status = f"""
        <div style="padding:14px; background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.3);
             border-radius:10px; color:#065f46; font-weight:600; font-size:14px;">
            Profile '{profile_name}' applied: {desc}
        </div>
        """
        return gr.update(value=primary), gr.update(value=korean), gr.update(value=fast), gr.update(value=vlm_model), status
    except Exception as e:
        status = f'<div style="padding:14px; color:#ef4444;">Error: {str(e)}</div>'
        return gr.update(), gr.update(), gr.update(), gr.update(), status


def check_distributed_servers() -> str:
    """Check status of all distributed Ollama servers and return HTML table."""
    try:
        manager = get_ollama_manager()
        servers = manager.config.get('ollama', {}).get('servers', [])

        if not servers:
            return '<div style="padding:14px; color:#64748b;">No distributed servers configured.</div>'

        html = """
        <div style="overflow:hidden; border-radius:10px; border:1px solid #e2e8f0;">
        <table style="width:100%; border-collapse:collapse; font-size:13px;">
            <thead>
                <tr style="background:#f8fafc;">
                    <th style="padding:10px 14px; text-align:left; color:#64748b; font-weight:600; border-bottom:1px solid #e2e8f0;">Host</th>
                    <th style="padding:10px 14px; text-align:center; color:#64748b; font-weight:600; border-bottom:1px solid #e2e8f0;">Role</th>
                    <th style="padding:10px 14px; text-align:center; color:#64748b; font-weight:600; border-bottom:1px solid #e2e8f0;">Models</th>
                    <th style="padding:10px 14px; text-align:center; color:#64748b; font-weight:600; border-bottom:1px solid #e2e8f0;">Status</th>
                </tr>
            </thead>
            <tbody>
        """

        import requests
        for srv in servers:
            host = srv.get('host', 'N/A')
            role = srv.get('role', 'N/A')
            models = ', '.join(srv.get('models', []))
            try:
                resp = requests.get(f"{host}/api/tags", timeout=5)
                if resp.status_code == 200:
                    status_html = '<span style="color:#10b981; font-weight:600;">Connected</span>'
                else:
                    status_html = f'<span style="color:#ef4444; font-weight:600;">Error ({resp.status_code})</span>'
            except Exception:
                status_html = '<span style="color:#ef4444; font-weight:600;">Disconnected</span>'

            html += f"""
                <tr>
                    <td style="padding:8px 14px; font-weight:600; color:#0f172a; border-bottom:1px solid #f1f5f9;">{host}</td>
                    <td style="padding:8px 14px; text-align:center; color:#475569; border-bottom:1px solid #f1f5f9;">{role}</td>
                    <td style="padding:8px 14px; text-align:center; color:#475569; border-bottom:1px solid #f1f5f9;">{models}</td>
                    <td style="padding:8px 14px; text-align:center; border-bottom:1px solid #f1f5f9;">{status_html}</td>
                </tr>
            """
        html += "</tbody></table></div>"
        return html
    except Exception as e:
        return f'<div style="padding:14px; color:#ef4444;">Error checking servers: {str(e)}</div>'


def check_package_status() -> str:
    """Check installation status of optional packages and return HTML table."""
    import importlib

    packages = [
        ("mediapipe", "mediapipe", "얼굴 랜드마크, rPPG 신호 추출", "BiologicalSignalDetector, AVSyncAnalyzer"),
        ("crewai", "crewai", "6-Agent 전문가 합의 판정", "CrewAIVerdictSystem"),
        ("autogen", "autogen,pyautogen", "적대적 토론 (1v1/GroupChat)", "AutoGenDebateSystem"),
        ("c2pa", "c2pa", "C2PA 콘텐츠 출처 검증", "C2PAAnalyzer"),
        ("paddleocr", "paddleocr", "이미지 내 텍스트 OCR", "OCRAnalyzer"),
        ("resemblyzer", "resemblyzer", "화자 일관성 분석", "AVSyncAnalyzer"),
        ("chromadb", "chromadb", "벡터 DB 유사 사례 검색", "RAGCaseSearch"),
        ("whisper", "whisper", "오디오 → 텍스트 전사", "CrossModalVerifier"),
    ]

    html = """
    <div style="overflow:hidden; border-radius:10px; border:1px solid rgba(148,163,184,0.2);">
    <table style="width:100%; border-collapse:collapse; font-size:13px;">
        <thead>
            <tr style="background:rgba(248,250,252,0.08);">
                <th style="padding:10px 14px; text-align:left; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">패키지</th>
                <th style="padding:10px 14px; text-align:center; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">상태</th>
                <th style="padding:10px 14px; text-align:center; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">버전</th>
                <th style="padding:10px 14px; text-align:left; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">기능</th>
                <th style="padding:10px 14px; text-align:left; color:#94a3b8; font-weight:600; border-bottom:1px solid rgba(148,163,184,0.15);">사용 모듈</th>
            </tr>
        </thead>
        <tbody>
    """

    installed_count = 0
    for display_name, import_names, description, used_by in packages:
        version = None
        for name in import_names.split(","):
            name = name.strip()
            try:
                mod = importlib.import_module(name)
                version = getattr(mod, "__version__", getattr(mod, "VERSION", "installed"))
                break
            except ImportError:
                continue
            except Exception:
                # Package installed but has init issues (e.g. PaddleOCR RuntimeError)
                try:
                    import importlib.metadata
                    version = importlib.metadata.version(name)
                except Exception:
                    version = "installed (init error)"
                break

        if version:
            installed_count += 1
            status_html = '<span style="color:#10b981; font-weight:600;">Installed</span>'
            version_html = f'<span style="color:#e2e8f0;">{version}</span>'
        else:
            status_html = '<span style="color:#ef4444; font-weight:600;">Missing</span>'
            version_html = '<span style="color:#64748b;">-</span>'

        html += f"""
            <tr>
                <td style="padding:8px 14px; font-weight:600; color:#e2e8f0; border-bottom:1px solid rgba(148,163,184,0.1);">{display_name}</td>
                <td style="padding:8px 14px; text-align:center; border-bottom:1px solid rgba(148,163,184,0.1);">{status_html}</td>
                <td style="padding:8px 14px; text-align:center; border-bottom:1px solid rgba(148,163,184,0.1);">{version_html}</td>
                <td style="padding:8px 14px; color:#cbd5e1; border-bottom:1px solid rgba(148,163,184,0.1);">{description}</td>
                <td style="padding:8px 14px; color:#94a3b8; border-bottom:1px solid rgba(148,163,184,0.1);">{used_by}</td>
            </tr>
        """

    html += "</tbody></table></div>"

    summary = f"""
    <div style="margin-top:10px; padding:12px 16px; background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.2); border-radius:8px; font-size:13px; color:#e2e8f0;">
        <strong>{installed_count}/{len(packages)}</strong> 선택적 패키지 설치됨
        {'  — 모든 패키지가 설치되었습니다.' if installed_count == len(packages) else f'  — {len(packages) - installed_count}개 패키지 미설치 (기능 제한 모드 동작)'}
    </div>
    """

    return html + summary


def get_profile_description(profile_name: str) -> str:
    """Return HTML description for the selected model profile."""
    try:
        manager = get_ollama_manager()
        profiles = manager.config.get('model_profiles', {})
        profile = profiles.get(profile_name, {})

        if not profile:
            return '<div style="padding:10px; color:#64748b;">Select a profile to see details.</div>'

        desc = profile.get('description', 'No description')
        primary = profile.get('llm_primary', 'N/A')
        korean = profile.get('llm_korean', 'N/A')
        vlm_model = profile.get('vlm', 'N/A')

        return f"""
        <div style="padding:14px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; font-size:13px;">
            <div style="font-weight:700; color:#0f172a; margin-bottom:8px;">{profile_name.upper()}</div>
            <div style="color:#475569; margin-bottom:8px;">{desc}</div>
            <div style="display:grid; grid-template-columns:auto 1fr; gap:4px 12px; color:#64748b;">
                <span style="font-weight:600;">Primary LLM:</span><span>{primary}</span>
                <span style="font-weight:600;">Korean LLM:</span><span>{korean}</span>
                <span style="font-weight:600;">VLM:</span><span>{vlm_model}</span>
            </div>
        </div>
        """
    except Exception:
        return '<div style="padding:10px; color:#64748b;">Unable to load profile info.</div>'


# ============================================================
# UI Creation
# ============================================================
def create_ui() -> gr.Blocks:
    """Gradio UI 전체 레이아웃 - 좌측 사이드바 네비게이션"""

    custom_css = load_custom_css()

    nav_js = """
    () => {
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

    with gr.Blocks(
        title="TruthLens - DeepFake Detection",
        css=custom_css,
        js=nav_js,
        theme=gr.themes.Soft(),
    ) as demo:

        with gr.Row(elem_id="app-layout"):

            # ==========================================
            # LEFT SIDEBAR
            # ==========================================
            with gr.Column(elem_id="sidebar", scale=0, min_width=260):

                # Brand (includes injected <style> for sidebar dark theme)
                gr.HTML("""
                <style>
                    #sidebar { background: #1e293b !important; }
                    #sidebar * { border-color: rgba(255,255,255,0.08) !important; }
                    #sidebar-brand, #sidebar-brand>div, #sidebar-user, #sidebar-user>div,
                    #sidebar-footer, #sidebar-footer>div,
                    #sidebar-nav-section, #sidebar-nav-section>div {
                        background: transparent !important; border: none !important;
                        box-shadow: none !important; padding: 0 !important; min-height: auto !important;
                    }
                    .sidebar-nav-label, .sidebar-nav-label>div { background: transparent !important; border: none !important; box-shadow:none !important; padding:0 !important; }
                    #sidebar-nav-section { padding: 8px 12px !important; flex:1 !important; gap:2px !important; }
                    .sidebar-nav-btn, button.sidebar-nav-btn {
                        width:100% !important; text-align:left !important; justify-content:flex-start !important;
                        padding:9px 14px !important; border-radius:6px !important; background:transparent !important;
                        color:#cbd5e1 !important; font-size:13.5px !important; font-weight:500 !important;
                        border:none !important; box-shadow:none !important; min-height:auto !important;
                        line-height:1.4 !important; margin:1px 0 !important; transition:all 0.15s ease !important;
                    }
                    .sidebar-nav-btn:hover, button.sidebar-nav-btn:hover { background:rgba(255,255,255,0.06) !important; color:#f1f5f9 !important; }
                    .sidebar-nav-btn.active, button.sidebar-nav-btn.active { background:#3b82f6 !important; color:#fff !important; font-weight:600 !important; }
                    #nav-adag-dash.sidebar-nav-btn, button#nav-adag-dash.sidebar-nav-btn,
                    #nav-adag-media.sidebar-nav-btn, button#nav-adag-media.sidebar-nav-btn,
                    #nav-adag-text.sidebar-nav-btn, button#nav-adag-text.sidebar-nav-btn { color:#fca5a5 !important; }
                    #nav-adag-dash.sidebar-nav-btn:hover, button#nav-adag-dash.sidebar-nav-btn:hover,
                    #nav-adag-media.sidebar-nav-btn:hover, button#nav-adag-media.sidebar-nav-btn:hover,
                    #nav-adag-text.sidebar-nav-btn:hover, button#nav-adag-text.sidebar-nav-btn:hover { background:rgba(239,68,68,0.12) !important; }
                    #nav-adag-dash.sidebar-nav-btn.active, button#nav-adag-dash.sidebar-nav-btn.active,
                    #nav-adag-media.sidebar-nav-btn.active, button#nav-adag-media.sidebar-nav-btn.active,
                    #nav-adag-text.sidebar-nav-btn.active, button#nav-adag-text.sidebar-nav-btn.active { background:#ef4444 !important; color:#fff !important; }
                    #sidebar-footer { margin-top:auto !important; }
                </style>
                <div style="display:flex; align-items:center; gap:12px; padding:24px 20px 20px; border-bottom:1px solid rgba(255,255,255,0.08);">
                    <div style="width:40px; height:40px; border-radius:10px; background:linear-gradient(135deg,#3b82f6,#8b5cf6);
                         display:flex; align-items:center; justify-content:center; color:#fff; font-weight:800; font-size:16px; flex-shrink:0;">TL</div>
                    <div>
                        <div style="font-size:17px; font-weight:700; color:#ffffff; line-height:1.2;">TruthLens</div>
                        <div style="font-size:11px; color:#64748b; margin-top:2px;">Control Center</div>
                    </div>
                </div>
                """, elem_id="sidebar-brand")

                # User Info
                gr.HTML("""
                <div style="display:flex; align-items:center; gap:10px; padding:16px 20px; border-bottom:1px solid rgba(255,255,255,0.08);">
                    <div style="width:34px; height:34px; border-radius:50%; background:#10b981;
                         display:flex; align-items:center; justify-content:center; color:#fff; font-size:13px; font-weight:700; flex-shrink:0;">S</div>
                    <div>
                        <div style="font-size:13px; font-weight:600; color:#f1f5f9;">System Administrator</div>
                        <div style="font-size:11px; color:#64748b;">superadmin</div>
                    </div>
                </div>
                """, elem_id="sidebar-user")

                # Navigation
                with gr.Column(elem_id="sidebar-nav-section", scale=0, min_width=0):
                    gr.HTML('<div style="font-size:10px; font-weight:700; color:#64748b; text-transform:uppercase; letter-spacing:0.08em; padding:14px 14px 6px;">MENU</div>', elem_classes=["sidebar-nav-label"])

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

                    gr.HTML('<div style="font-size:10px; font-weight:700; color:#64748b; text-transform:uppercase; letter-spacing:0.08em; padding:14px 14px 6px;">RED TEAM</div>', elem_classes=["sidebar-nav-label"])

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

                    gr.HTML('<div style="font-size:10px; font-weight:700; color:#64748b; text-transform:uppercase; letter-spacing:0.08em; padding:14px 14px 6px;">SETTINGS</div>', elem_classes=["sidebar-nav-label"])

                    nav_settings = gr.Button(
                        "  \u2699\uFE0F  \u00A0 시스템 설정",
                        elem_id="nav-settings",
                        elem_classes=["sidebar-nav-btn"],
                        variant="secondary",
                        size="sm"
                    )

                # Sidebar Footer
                gr.HTML("""
                <div style="padding:16px 20px; border-top:1px solid rgba(255,255,255,0.08);">
                    <div style="font-size:11px; color:#64748b; font-weight:500;">TruthLens v2.6.0</div>
                    <div style="font-size:10px; color:#64748b; margin-top:2px; opacity:0.7;">7 Detection Modules Active</div>
                    <div style="margin-top:4px;">
                        <span style="display:inline-block; width:7px; height:7px; border-radius:50%; background:#10b981; margin-right:5px; vertical-align:middle;"></span>
                        <span style="font-size:10px; color:#64748b;">All Systems Operational</span>
                    </div>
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
                        <h2>TruthLens Control Center</h2>
                        <p>Unified monitoring for deepfake detection system</p>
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
                        <p>TruthLens 딥페이크 탐지 시스템 기술 아키텍처 및 모듈 상세</p>
                    </div>
                    """, elem_classes=["page-header"])

                    # Overview HTML Card
                    gr.HTML(create_system_overview_html())

                    # Tabbed Detail Sections
                    with gr.Tabs():

                        # ── Tab 1: Pipeline Architecture ──
                        with gr.TabItem("파이프라인 아키텍처"):
                            gr.Markdown("""
### LangGraph 멀티에이전트 워크플로우

전체 탐지 과정은 LangGraph StateGraph가 오케스트레이션하며, `Send()` API를 통해 독립 분석 에이전트를 동시에 디스패치합니다.
애매한 케이스는 AutoGen 토론을 거치고, CrewAI 전문가 패널이 최종 판정을 합의합니다.

---

#### Stage 1 — 입력 및 전처리

| 단계 | 처리 내용 | 기술 |
|------|-----------|------|
| **입력** | 파일 업로드 또는 URL 입력 | 로컬 파일 / HTTP URL |
| **미디어 다운로드** | URL에서 미디어 자동 다운로드 | yt-dlp (YouTube, SNS 1000+ 플랫폼) |
| **전처리** | 프레임 추출, 오디오 분리, 메타데이터 파싱 | OpenCV, FFmpeg, EXIF 파서 |

---

#### Stage 2 — LangGraph Send() 병렬 에이전트 분석

> 7개 에이전트가 `Send()` API를 통해 **동시 디스패치**되어 독립 분석을 병렬 수행합니다.

| # | 에이전트 | 분석 영역 | 핵심 기술 |
|---|----------|-----------|-----------|
| 1 | **시각적 포렌식** | 얼굴 조작, GAN 지문, 압축 이상 | VLM (llama3.2-vision), OpenCV |
| 2 | **오디오/AV 동기화** | 립싱크, 화자 일관성, 음성 복제 | Librosa, Resemblyzer, MediaPipe |
| 3 | **생체신호 분석** | rPPG 심박, 눈 깜빡임, HRV | FFT, MediaPipe 468 랜드마크 |
| 4 | **SynthID 탐지** | AI 워터마크, 스테가노그래피 | DCT 주파수 분석, 엔트로피 |
| 5 | **OCR 문서 분석** | 자막 변조, 문서 위조, 텍스트 추출 | PaddleOCR, 시간적 일관성 |
| 6 | **텍스트 포렌식** | AI 생성 텍스트, 문법/문맥 이상 | Transformers pipeline |
| 7 | **교차 모달 검증** | Audio-Text, Visual-Text, Temporal | Whisper, SequenceMatcher |

---

#### Stage 3 — 융합 및 판정

| 단계 | 처리 내용 | 상세 |
|------|-----------|------|
| **멀티모달 융합** | 7개 에이전트 점수 통합 | 동적 가중 평균 + 앙상블 투표 + 교차 일관성 검증 (ADAG 피드백 루프 기반 가중치 자동 조정) |
| **AutoGen 적대적 토론** | 애매 구간 보정 | fusion score 0.35~0.65 시 자동 발동, 1v1 (Prosecutor vs. Defense → Judge) 또는 GroupChat (도메인별 6에이전트) |
| **XAI 설명 생성** | 판단 근거 생성 | 증거 체인 구성, KoreanReporter (Qwen2.5), AI 기본법 §15 준수, SHA256 무결성 |
| **CrewAI 6인 전문가 판정** | 다중 전문가 합의 | Visual → Audio → Biometric → OCR → AV Sync → Chief Analyst (Sequential / Hierarchical) |
| **C2PA / 포렌식 추적** | 콘텐츠 출처 검증 | C2PA 메타데이터, EXIF, 장치 핑거프린팅, 유포 추적 |
| **최종 판정** | REAL / FAKE / UNCERTAIN | 감사 로그 (SHA256), 증거 체인, 추적 리포트 출력 |

---

### Red Team ↔ Blue Team 피드백 루프

ADAG Red Team이 탐지 시스템의 취약점을 자동으로 탐색하고, 결과를 Blue Team에 피드백하여 탐지 성능을 강화합니다.

#### 사이클 흐름

| 단계 | 주체 | 동작 | 상세 |
|------|------|------|------|
| **Step 1** | Red Team | AI 생성물에 적대적 교란 적용 | BiologicalSignalInjector, GANFingerprintDisruptor, TemporalManipulator, TextHumanizer |
| **Step 2** | Blue Team | 교란된 미디어를 탐지 파이프라인으로 분석 | 7개 탐지 에이전트 + 멀티모달 융합 판정 |
| **Step 3** | Feedback | DER (탐지 우회율) 계산 | ADAG 처리 후 탐지를 회피한 비율 측정 |
| **Step 4** | Feedback | QDI (품질 저하) 평가 | SSIM / PSNR 기반, 교란으로 인한 품질 저하도 |
| **Step 5** | Blue Team | 취약 모듈 가중치 자동 조정 | DER이 높은 모듈의 탐지 민감도 부스트, 융합 가중치 재조정 |
| **반복** | 전체 | 다음 사이클 → Step 1로 회귀 | 최대 5사이클 반복, DER 수렴 시 조기 종료 |
""")

                        # ── Tab 2: Blue Team Detection Modules ──
                        with gr.TabItem("Blue Team 탐지 모듈"):
                            gr.Markdown("""
### 7개 탐지 에이전트 상세

각 에이전트는 LangGraph `Send()`를 통해 **병렬 실행**되며, 독립적인 deepfake 가능성 점수를 산출합니다.

---

#### 1. 생체신호 분석 — `BiologicalSignalDetector`
| 기능 | 기술 | 임계값 / 기준 |
|------|------|---------------|
| rPPG 심박 추출 | 얼굴 영상 FFT 분석 | 정상 42-180 BPM, SNR: 진짜 -1.97dB / 딥페이크 -3.35dB |
| 눈 깜빡임 분석 | MediaPipe 468 랜드마크 | 빈도 15-20회/분, 간격 2-10초, 지속시간 100-400ms |
| HRV 분석 | 심박 변이도 | 정상 20-100ms |
| 시선 추적 | 홍채 랜드마크 | 비정상적 고정/이동 패턴 탐지 |

---

#### 2. 시각적 포렌식 — `VLMAnalyzer`
| 기능 | 기술 | 비고 |
|------|------|------|
| VLM 아티팩트 탐지 | llama3.2-vision (llava-next) | primary / high_precision / fast 모드 |
| 얼굴 조작 탐지 | GAN fingerprint, 압축 아티팩트 | Face Swap, Face2Face 식별 |
| 라플라시안 분산 | OpenCV 통계 | 의심스러운 블러/선명도 이상 |
| 폴백 | OpenCVFallbackAnalyzer | VLM 불가 시 자동 전환 |

---

#### 3. 오디오 / A-V 동기화 — `AVSyncAnalyzer`
| 기능 | 기술 | 비고 |
|------|------|------|
| 립싱크 검증 | MediaPipe Face Mesh + Librosa 에너지 | 입술 움직임-음성 상관 분석 |
| 화자 일관성 | Resemblyzer 음성 임베딩 | 구간별 화자 동일성 검증 |
| 음성 복제 탐지 | MFCC, ZCR, Spectral 분석 | TTS / 보이스클론 식별 |

---

#### 4. SynthID / AI 워터마크 — `SynthIDDetector`
| 기능 | 기술 | 비고 |
|------|------|------|
| DCT 주파수 분석 | 이산 코사인 변환 | AI 모델 고유 주파수 패턴 |
| 스테가노그래피 | LSB 분석 | 숨겨진 워터마크 검출 |
| 모델 식별 | Stable Diffusion, Midjourney, DALL-E, SynthID | 엔트로피 기반 |

---

#### 5. OCR / 문서 분석 — `OCRAnalyzer`
| 기능 | 기술 | 비고 |
|------|------|------|
| 텍스트 추출 | PaddleOCR 2.7 | 다국어 지원, 위치 검출 |
| 자막 변조 | 프레임 간 텍스트 비교 | 시간적 일관성 검증 |
| 문서 위조 | 폰트 일관성, 인코딩 이상 | hidden character 탐지 |

---

#### 6. 텍스트 포렌식 — `TextForensics`
| 기능 | 기술 | 비고 |
|------|------|------|
| AI 텍스트 탐지 | Transformers pipeline | ChatGPT, LLM 출력 식별 |
| 문법/문맥 이상 | 통계 분석 | 비자연스러운 패턴 탐지 |
| 폰트 일관성 | 시각적 텍스트 분석 | 조작된 텍스트 오버레이 |

---

#### 7. 교차 모달 검증 — `CrossModalVerifier`
| 기능 | 기술 | 비고 |
|------|------|------|
| Audio-Text | Whisper 전사 vs. 자막 | SequenceMatcher 유사도 |
| Visual-Text | 영상 내용 vs. 텍스트 | 의미적 일관성 |
| Temporal | 프레임 간 텍스트 | 시간적 연속성 검증 |
""")

                        # ── Tab 3: Multi-Agent Frameworks ──
                        with gr.TabItem("멀티에이전트 프레임워크"):
                            gr.Markdown("""
### LangGraph — 핵심 파이프라인 오케스트레이션

| 기능 | 상세 |
|------|------|
| **StateGraph** | 비동기 워크플로우 그래프, 조건부 라우팅으로 미디어 타입별 에이전트 선택 |
| **Send() 병렬 실행** | 독립 분석 에이전트 7개를 동시 디스패치하여 처리 속도 극대화 |
| **MemorySaver Checkpoint** | 워크플로우 상태를 저장/복원, 장애 시 재개 가능 |
| **Human-in-the-Loop** | 신뢰도가 임계값 미만일 경우 사람 검토 인터럽트 발동 |
| **노드 체인** | preprocess → Send([agents]) → fusion → debate → xai → verdict → tracking |

---

### CrewAI — 다중 전문가 합의 판정

**6명의 전문가 에이전트**가 탐지 증거를 심의하여 최종 판정을 합의합니다.

| 에이전트 | 역할 | 분석 영역 |
|----------|------|-----------|
| **Visual Forensics Expert** | 시각 포렌식 전문가 | GAN 지문, 얼굴 아티팩트, 압축 이상 |
| **Audio Forensics Expert** | 오디오 포렌식 전문가 | 음성 복제, TTS, A/V 동기화 |
| **Biometric Analyst** | 생체신호 분석가 | rPPG 심박, 눈 깜빡임, HRV |
| **OCR/Document Expert** | 문서 포렌식 전문가 | 텍스트 오버레이, 자막 진위, 폰트 |
| **A/V Sync Expert** | 음영상 동기화 전문가 | 립싱크, 화자 일관성, 교차 모달 |
| **Chief Analyst** | 수석 분석관 | 전 전문가 의견 종합 → VERDICT 결정 |

- **프로세스 모드**: Sequential (순차 심의) / Hierarchical (계층 심의)
- **LLM**: Ollama 로컬 모델 (llama3.2:3b), 클라우드 API 불필요
- **폴백**: 비활성화 시 기존 임계값 기반 판정으로 자동 전환

---

### AutoGen — 적대적 토론 시스템

**애매한 케이스** (fusion score 0.35~0.65)에서 자동 발동되어 찬반 토론으로 판정을 보정합니다.

#### 1v1 모드 — 3인 에이전트 토론
| 에이전트 | 역할 |
|----------|------|
| **Prosecutor** | FAKE 주장 — 탐지 증거 기반 조작 논증 |
| **Defense Attorney** | REAL 주장 — 반론, 대안적 설명 제시 |
| **Judge** | 양측 청취 후 보정된 VERDICT + CONFIDENCE 렌더링 |

#### GroupChat 모드 — 6인 도메인 전문 에이전트 다자간 토론
| Prosecution | Defense |
|-------------|---------|
| Visual Prosecutor | Visual Defense |
| Audio Prosecutor | Audio Defense |
| Bio Prosecutor | Bio Defense |

→ **Judge**가 모든 도메인 주장을 종합하여 최종 판정

- **동적 임계값**: `debate_threshold_low` / `debate_threshold_high` — 과거 정확도 기반 자동 조정
- **출력**: 토론 전사록(transcript) + 구조화 판정(verdict, confidence, reasoning)
- **LLM**: Ollama OpenAI-compatible endpoint (`/v1`)

---

### 동적 융합 가중치 (Dynamic Fusion Weights)

| 기능 | 상세 |
|------|------|
| 모듈별 가중치 | 각 탐지 에이전트의 신뢰도에 따라 가중치 자동 조정 |
| ADAG 피드백 반영 | Red Team 결과로 취약 모듈 가중치 하향 조정 |
| 교차 모달 보정 | 모달 간 일관성 검증을 통한 가중치 미세 조정 |

### 모델 프로파일 (Model Profiles)

| 프로파일 | LLM Primary | LLM Korean | VLM | 특성 |
|----------|-------------|------------|-----|------|
| **lightweight** | llama3.2:3b | qwen2.5:7b | llama3.2-vision | 최소 리소스, 빠른 추론 |
| **balanced** | llama3.2:8b | qwen2.5:14b | llama3.2-vision | 속도-정확도 균형 |
| **high_accuracy** | llama3.3:70b | qwen2.5:32b | llama3.2-vision | 최고 정확도, 대규모 모델 |

### 분산 Ollama 서버

| 기능 | 상세 |
|------|------|
| 다중 서버 | 여러 GPU 서버에 모델 분산 배치 |
| 로드 밸런싱 | Round Robin / Least Loaded 지원 |
| 역할 구분 | primary / vlm / heavy 서버 |
""")

                        # ── Tab 4: Red Team ADAG ──
                        with gr.TabItem("Red Team ADAG"):
                            gr.Markdown("""
### ADAG 적대적 테스트 모듈 (4개)

Anti-Detection Adversarial Generator — 탐지 시스템의 취약점을 자동으로 탐색하고 강화하는 Red Team 모듈입니다.

| 모듈 | 클래스 | 대상 Blue Team 에이전트 | 공격 기법 |
|------|--------|------------------------|-----------|
| **생체신호 주입** | `BiologicalSignalInjector` | BiologicalSignalDetector | rPPG 심박 신호 주입, 눈 깜빡임 패턴 주입, HRV 시뮬레이션 |
| **GAN 지문 교란** | `GANFingerprintDisruptor` | VLMAnalyzer | FFT 마스킹, Camera ISP 시뮬레이션, JPEG 자연화, 노이즈 주입 |
| **시간적 조작** | `TemporalConsistencyManipulator` | CrossModalVerifier | 마이크로 모션, 모션 블러, 조명 동기화, 프레임 간 일관성 |
| **텍스트 인간화** | `TextHumanizer` | TextForensics | 통계적 노이즈, 오타 주입, 문체 변형, 동의어 치환 |

---

### 평가 지표

| 지표 | 설명 | 산출 방법 |
|------|------|-----------|
| **DER** | Detection Evasion Rate (탐지 우회율) | ADAG 처리 후 탐지 회피 비율 |
| **QDI** | Quality Degradation Index (품질 저하) | SSIM / PSNR 기반, 0(변화없음) ~ 1(완전 저하) |
| **DER 매트릭스** | 다중 강도 자동 평가 | 강도 0.01 ~ 0.05에서 5단계 반복 테스트 |

---

### ADAGFeedbackLoop — 자동 피드백 루프

| 단계 | 동작 |
|------|------|
| 1. Red Team 공격 | ADAG 모듈이 AI 생성물에 교란 적용 |
| 2. Blue Team 탐지 | TruthLens 탐지 파이프라인으로 분석 |
| 3. DER/QDI 계산 | 탐지 우회율과 품질 저하 평가 |
| 4. 가중치 조정 | 취약 모듈의 융합 가중치 자동 조정 |
| 5. 사이클 반복 | 최대 5회 반복, DER 수렴 시 종료 |

- **자동 민감도 부스트**: DER이 높은 모듈에 탐지 임계값 하향 조정
- **결과 기록**: 모든 사이클 결과를 JSON으로 저장 → 추적성 보장
- **히스토리 통계**: 평균/최소/최대 DER 트렌드 제공
""")

                        # ── Tab 5: Infrastructure ──
                        with gr.TabItem("인프라 모듈"):
                            gr.Markdown("""
### 핵심 인프라 모듈

| 모듈 | 클래스 | 기능 |
|------|--------|------|
| **콘텐츠 출처 추적** | `C2PAAnalyzer` | C2PA 표준 메타데이터 검증 (Adobe/Microsoft/BBC), 원본 출처, 편집 이력, 생성자 정보 추출 |
| **포렌식 추적** | `ForensicTracker` | EXIF 메타데이터, 장치 핑거프린팅, 해시 기반 파일 추적, 네트워크 분석, 유포자 추적 리포트 |
| **XAI 설명 생성** | `EvidenceChain` | AI 기본법 §15 준수, 증거 체인(CRITICAL/HIGH/MEDIUM/LOW), SHA256 무결성, KoreanReporter(Qwen2.5) |
| **감사 로거** | `AuditLogger` | 불변 감사 기록, SHA256 위변조 방지, 모든 판정에 대한 완전한 추적성 보장 |

---

### 실시간 / 검색 / 적응 모듈

| 모듈 | 클래스 | 기능 | 상세 |
|------|--------|------|------|
| **실시간 스트림 탐지** | `StreamingDetector` | 라이브 비디오 스트림 분석 | 슬라이딩 윈도우(30프레임, 50% 오버랩), 비동기 파이프라인, 실시간 통계 |
| **RAG 유사 사례 검색** | `RAGCaseSearch` | 과거 사례 기반 판정 강화 | ChromaDB + nomic-embed-text 벡터 검색, 유사 패턴 매칭, 참고 사례 제공 |
| **ADAG 피드백 루프** | `ADAGFeedbackLoop` | Red↔Blue 자동 강화 | DER 기반 취약 모듈 식별, 융합 가중치 자동 조정, 최대 5사이클 반복 |

---

### 최적화 / 학습 모듈

| 모듈 | 클래스 | 기능 | 상세 |
|------|--------|------|------|
| **엣지 최적화** | `EdgeDetector` | 경량 디바이스 추론 | ONNX Runtime 기반, INT8 양자화 지원 |
| **퓨샷 학습** | `FewShotLearner` | 새 딥페이크 기법 적응 | Prototypical Networks 기반, 최소 샘플로 학습 |
| **앙상블 모델** | `EnsembleModels` | 다중 탐지기 결합 | 가중 투표(Weighted Voting) 방식 예측 결합 |

---

### 지원 미디어 형식

| 유형 | 지원 포맷 |
|------|-----------|
| **비디오** | MP4, AVI, MOV, MKV, WebM, FLV |
| **이미지** | JPG, PNG, BMP, GIF, WebP |
| **오디오** | MP3, WAV, FLAC, AAC, OGG |
| **URL** | YouTube, Twitter/X, Facebook, Instagram, TikTok, Vimeo 등 1000+ 플랫폼 (yt-dlp) |

---

### 사용 방법

| 메뉴 | 설명 |
|------|------|
| **단일 분석** | 파일 업로드 또는 URL 입력 → '분석 시작' → 판정 + 증거 체인 + 추적 리포트 |
| **배치 분석** | 여러 파일/URL 일괄 업로드 → 순차 분석 → 결과 테이블 |
| **시스템 설정** | Ollama 서버, 모델 프로파일, LangGraph/CrewAI/AutoGen 프레임워크 설정 관리 |
| **ADAG 미디어 테스트** | 이미지/비디오에 적대적 교란 적용 → DER 매트릭스 + 리포트 |
| **ADAG 텍스트 테스트** | AI 텍스트 인간화 → Before/After 비교 + 리포트 |
""")

                        # ── Tab 6: Tech Stack ──
                        with gr.TabItem("기술 스택"):
                            gr.Markdown("""
### AI / 에이전트 프레임워크

| 기술 | 버전 | 용도 |
|------|------|------|
| **LangGraph** | 0.2.x | 핵심 파이프라인 오케스트레이션 (StateGraph + Send() 병렬 + MemorySaver + HITL) |
| **CrewAI** | 0.80+ | 다중 전문가 합의 판정 (6 Agent Sequential/Hierarchical Crew) |
| **PyAutoGen** | 0.4+ | 적대적 토론 시스템 (1v1 + GroupChat 모드) |
| **Ollama** | latest | 로컬 LLM/VLM 서빙 (llama3.2, qwen2.5, llama3.2-vision) |

---

### 딥러닝 / ML

| 기술 | 버전 | 용도 |
|------|------|------|
| **PyTorch** | 2.5+ | 딥러닝 백엔드 |
| **Transformers** | 4.47+ | AI 텍스트 탐지, NLP 파이프라인 |
| **Prototypical Networks** | — | 퓨샷 학습 (새 딥페이크 기법 적응) |
| **ONNX Runtime** | — | 엣지 최적화 + INT8 양자화 |

---

### 컴퓨터 비전

| 기술 | 버전 | 용도 |
|------|------|------|
| **OpenCV** | 4.10 | 영상 처리, 프레임 추출, 라플라시안 분석 |
| **MediaPipe** | 0.10 | 얼굴 랜드마크 468포인트, Face Mesh, 홍채 추적 |
| **InsightFace** | 0.7+ | 얼굴 인식/검출 |
| **Dlib** | 19.24+ | 보조 얼굴 분석 |

---

### 오디오 / 음성

| 기술 | 버전 | 용도 |
|------|------|------|
| **Librosa** | 0.10 | 오디오 특징 추출 (MFCC, ZCR, Spectral) |
| **OpenAI Whisper** | — | 음성 전사 (교차 모달 검증) |
| **SpeechBrain** | 1.0+ | 음성 처리 |
| **Resemblyzer** | 0.1+ | 화자 임베딩, 화자 일관성 검증 |

---

### 생체신호

| 기술 | 버전 | 용도 |
|------|------|------|
| **HeartPy** | 1.2+ | rPPG 심박 분석 |
| **NeuroKit2** | 0.2+ | 생리 신호 처리 |
| **BiospPy** | 2.2+ | 생체 신호 처리 |

---

### OCR / 문서

| 기술 | 버전 | 용도 |
|------|------|------|
| **PaddleOCR** | 2.7+ | 텍스트 추출 + 위치 검출 (다국어) |
| **PaddlePaddle** | 2.6+ | OCR 딥러닝 백엔드 |
| **Pytesseract** | 0.3+ | 폴백 OCR |

---

### 콘텐츠 출처 / 포렌식

| 기술 | 버전 | 용도 |
|------|------|------|
| **C2PA-Python** | 0.27+ | 콘텐츠 출처 인증 (Adobe/Microsoft/BBC 표준) |
| **yt-dlp** | latest | 1000+ 플랫폼 미디어 다운로드 |

---

### API / 웹 / 모니터링

| 기술 | 버전 | 용도 |
|------|------|------|
| **Gradio** | 6.x | 웹 UI (사이드바 레이아웃) |
| **FastAPI** | 0.115+ | REST API (OpenAPI/Swagger) |
| **Uvicorn** | 0.32+ | ASGI 서버 |
| **MLflow** | 2.18+ | 실험 추적, 모델 레지스트리 |
| **Loguru** | 0.7+ | 구조화 로깅 |
| **ChromaDB** | 0.5+ | 벡터 DB / RAG 유사도 검색 |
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

                    # Quick Actions - Gradio native buttons for reliable navigation
                    gr.HTML('<h3 style="font-size:17px; font-weight:700; color:#e2e8f0; margin:0 0 16px; letter-spacing:-0.2px;">Quick Actions</h3>')
                    with gr.Row():
                        adag_quick_media = gr.Button(
                            value="🎬  Media Test — Image/video adversarial perturbation test",
                            variant="secondary",
                            size="lg",
                            elem_id="adag-quick-media",
                        )
                        adag_quick_text = gr.Button(
                            value="📝  Text Test — AI text humanization test",
                            variant="secondary",
                            size="lg",
                            elem_id="adag-quick-text",
                        )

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

                # ---- PAGE: System Settings (시스템 설정) ----
                with gr.Column(visible=False) as page_settings:
                    gr.HTML("""
                    <div class="page-header-inner">
                        <h2>시스템 설정</h2>
                        <p>Ollama 서버, LLM/VLM 모델, AI 에이전트 프레임워크 설정을 관리합니다.</p>
                    </div>
                    """, elem_classes=["page-header"])

                    # Section 1: Ollama Server Status (기존)
                    with gr.Accordion("Ollama 서버 상태", open=True):
                        ollama_status_html = gr.HTML(
                            value='<div style="padding:14px; color:#64748b;">연결 상태 확인 버튼을 클릭하세요.</div>'
                        )
                        with gr.Row():
                            check_status_btn = gr.Button("연결 상태 확인", variant="secondary", size="sm")
                            refresh_models_btn = gr.Button("설치된 모델 새로고침", variant="secondary", size="sm")
                        models_table_html = gr.HTML(
                            value='<div style="padding:14px; color:#64748b;">모델 목록을 새로고침해주세요.</div>'
                        )

                    # Section 2: Package Status *** 신규 ***
                    with gr.Accordion("선택적 패키지 상태", open=False):
                        package_status_html = gr.HTML(
                            value='<div style="padding:14px; color:#64748b;">상태 확인 버튼을 클릭하세요.</div>'
                        )
                        check_packages_btn = gr.Button("패키지 상태 확인", variant="secondary", size="sm")

                    # Section 3: Model Profile (Quick Preset)
                    with gr.Accordion("모델 프로파일 (Quick Preset)", open=False):
                        settings_profile_selector = gr.Radio(
                            choices=["lightweight", "balanced", "high_accuracy"],
                            value="lightweight",
                            label="프로파일 선택",
                            info="원클릭으로 모든 모델을 프로파일에 맞게 변경"
                        )
                        profile_info_html = gr.HTML(
                            value='<div style="padding:10px; color:#64748b;">프로파일을 선택하면 상세 정보가 표시됩니다.</div>'
                        )
                        apply_profile_btn = gr.Button("프로파일 적용", variant="primary", size="sm")

                    # Section 3: LLM/VLM Model Selection (기존)
                    with gr.Accordion("LLM / VLM 모델 설정", open=True):
                        with gr.Tabs():
                            with gr.Tab("Primary LLM"):
                                settings_primary_model = gr.Dropdown(
                                    label="Primary 모델",
                                    value="llama3.2:3b",
                                    allow_custom_value=True,
                                )
                                settings_primary_temp = gr.Slider(
                                    minimum=0.0, maximum=1.0, value=0.1, step=0.05,
                                    label="Temperature"
                                )
                                settings_primary_ctx = gr.Slider(
                                    minimum=1024, maximum=32768, value=8192, step=1024,
                                    label="Context Length"
                                )
                            with gr.Tab("Korean LLM"):
                                settings_korean_model = gr.Dropdown(
                                    label="Korean 모델",
                                    value="qwen2.5:7b",
                                    allow_custom_value=True,
                                )
                                settings_korean_temp = gr.Slider(
                                    minimum=0.0, maximum=1.0, value=0.1, step=0.05,
                                    label="Temperature"
                                )
                                settings_korean_ctx = gr.Slider(
                                    minimum=1024, maximum=32768, value=8192, step=1024,
                                    label="Context Length"
                                )
                            with gr.Tab("Fast LLM"):
                                settings_fast_model = gr.Dropdown(
                                    label="Fast 모델",
                                    value="llama3.2:3b",
                                    allow_custom_value=True,
                                )
                                settings_fast_temp = gr.Slider(
                                    minimum=0.0, maximum=1.0, value=0.1, step=0.05,
                                    label="Temperature"
                                )
                                settings_fast_ctx = gr.Slider(
                                    minimum=1024, maximum=32768, value=4096, step=1024,
                                    label="Context Length"
                                )
                            with gr.Tab("VLM"):
                                settings_vlm_model = gr.Dropdown(
                                    label="VLM 모델",
                                    value="llama3.2-vision:latest",
                                    allow_custom_value=True,
                                )
                                settings_vlm_temp = gr.Slider(
                                    minimum=0.0, maximum=1.0, value=0.1, step=0.05,
                                    label="Temperature"
                                )
                                settings_vlm_ctx = gr.Slider(
                                    minimum=1024, maximum=32768, value=4096, step=1024,
                                    label="Context Length"
                                )

                        with gr.Row():
                            settings_server_url = gr.Textbox(
                                label="Ollama Server URL",
                                value="http://localhost:11434"
                            )
                            settings_timeout = gr.Number(
                                label="Timeout (초)",
                                value=300, precision=0
                            )
                            settings_retry = gr.Number(
                                label="Retry Count",
                                value=3, precision=0
                            )

                    # Section 4: Distributed Server Settings *** 신규 ***
                    with gr.Accordion("분산 서버 설정", open=False):
                        settings_load_balancing = gr.Radio(
                            choices=["round_robin", "least_loaded"],
                            value="round_robin",
                            label="로드 밸런싱 전략",
                            info="다중 Ollama 서버 간 요청 분산 방식"
                        )
                        gr.Markdown("""
**분산 서버 구성**: `config/ollama_models.yaml`의 `ollama.servers` 항목에서 서버를 추가/수정할 수 있습니다.
각 서버는 host, role (primary/vlm/heavy), models 속성을 가집니다.
                        """)
                        check_distributed_btn = gr.Button("분산 서버 상태 확인", variant="secondary", size="sm")
                        distributed_status_html = gr.HTML(
                            value='<div style="padding:14px; color:#64748b;">상태 확인 버튼을 클릭하세요.</div>'
                        )

                    # Section 5: AI/Agent Framework Settings (확장)
                    with gr.Accordion("AI / 에이전트 프레임워크 설정", open=True):
                        gr.Markdown("### 프레임워크 활성화")
                        with gr.Row():
                            settings_langgraph = gr.Checkbox(
                                label="LangGraph (Core Pipeline)",
                                value=True, interactive=False,
                                info="핵심 파이프라인 - 항상 활성"
                            )
                            settings_crewai = gr.Checkbox(
                                label="CrewAI (Multi-Expert Verdict)",
                                value=False,
                                info="6명 전문가 합의 기반 판정"
                            )
                            settings_autogen = gr.Checkbox(
                                label="AutoGen (Adversarial Debate)",
                                value=False,
                                info="적대적 토론 기반 검증 (1v1/GroupChat)"
                            )

                        gr.Markdown("### 프레임워크 상세 설정")
                        with gr.Tabs():
                            with gr.Tab("LangGraph 설정"):
                                settings_lg_checkpoint = gr.Checkbox(
                                    label="MemorySaver Checkpoint",
                                    value=False,
                                    info="워크플로우 상태 저장/복원 활성화"
                                )
                                settings_lg_human_review = gr.Checkbox(
                                    label="Human-in-the-Loop (HITL)",
                                    value=False,
                                    info="신뢰도 임계값 미만 시 사람 검토 인터럽트"
                                )
                                settings_lg_hitl_threshold = gr.Slider(
                                    minimum=0.1, maximum=0.9, value=0.4, step=0.05,
                                    label="HITL 신뢰도 임계값",
                                    info="이 값 미만일 때 사람 검토 요청"
                                )
                            with gr.Tab("CrewAI 설정"):
                                settings_crewai_model = gr.Dropdown(
                                    label="CrewAI 모델",
                                    value="ollama/llama3.2:3b",
                                    allow_custom_value=True,
                                    info="CrewAI 에이전트가 사용할 LLM"
                                )
                                settings_crewai_process = gr.Radio(
                                    choices=["sequential", "hierarchical"],
                                    value="sequential",
                                    label="Process 모드",
                                    info="Sequential: 순차 심의 / Hierarchical: 계층적 위임"
                                )
                                settings_crewai_memory = gr.Checkbox(
                                    label="장기 기억 (Memory)",
                                    value=False,
                                    info="CrewAI 장기 기억 활성화"
                                )
                                settings_crewai_max_iter = gr.Slider(
                                    minimum=1, maximum=10, value=3, step=1,
                                    label="최대 반복 횟수 (Max Iter)"
                                )
                                settings_crewai_verbose = gr.Checkbox(
                                    label="Verbose Mode",
                                    value=False,
                                    info="상세 로그 출력"
                                )
                            with gr.Tab("AutoGen 설정"):
                                settings_autogen_model = gr.Dropdown(
                                    label="AutoGen 모델",
                                    value="llama3.2:3b",
                                    allow_custom_value=True,
                                    info="AutoGen 에이전트가 사용할 LLM"
                                )
                                settings_autogen_debate_mode = gr.Radio(
                                    choices=["1v1", "groupchat"],
                                    value="1v1",
                                    label="토론 모드",
                                    info="1v1: Prosecutor/Defense/Judge | GroupChat: 도메인별 6에이전트"
                                )
                                with gr.Row():
                                    settings_autogen_threshold_low = gr.Slider(
                                        minimum=0.1, maximum=0.5, value=0.35, step=0.05,
                                        label="토론 하한 임계값"
                                    )
                                    settings_autogen_threshold_high = gr.Slider(
                                        minimum=0.5, maximum=0.9, value=0.65, step=0.05,
                                        label="토론 상한 임계값"
                                    )
                                settings_autogen_rounds = gr.Slider(
                                    minimum=1, maximum=10, value=3, step=1,
                                    label="토론 라운드 수"
                                )
                                settings_autogen_always_debate = gr.Checkbox(
                                    label="항상 토론 (Always Debate)",
                                    value=False,
                                    info="임계값 무시하고 모든 케이스에서 토론 실행"
                                )

                    # Action Buttons
                    with gr.Row():
                        load_settings_btn = gr.Button("현재 설정 불러오기", variant="secondary", size="lg")
                        save_settings_btn = gr.Button("설정 저장", variant="primary", size="lg")
                        apply_settings_btn = gr.Button("변경 사항 적용", variant="primary", size="lg")

                    settings_status_html = gr.HTML(value="")

                    # Settings page event handlers
                    check_status_btn.click(
                        fn=check_ollama_status,
                        outputs=[ollama_status_html]
                    )

                    refresh_models_btn.click(
                        fn=load_installed_models,
                        outputs=[models_table_html, settings_primary_model,
                                 settings_korean_model, settings_fast_model, settings_vlm_model,
                                 settings_crewai_model, settings_autogen_model]
                    )

                    # Package status handler
                    check_packages_btn.click(
                        fn=check_package_status,
                        outputs=[package_status_html]
                    )

                    # Profile preset handlers
                    settings_profile_selector.change(
                        fn=get_profile_description,
                        inputs=[settings_profile_selector],
                        outputs=[profile_info_html]
                    )
                    apply_profile_btn.click(
                        fn=apply_profile_preset,
                        inputs=[settings_profile_selector],
                        outputs=[settings_primary_model, settings_korean_model,
                                 settings_fast_model, settings_vlm_model, settings_status_html]
                    )

                    # Distributed server check
                    check_distributed_btn.click(
                        fn=check_distributed_servers,
                        outputs=[distributed_status_html]
                    )

                    all_settings_inputs = [
                        settings_primary_model, settings_primary_temp, settings_primary_ctx,
                        settings_korean_model, settings_korean_temp, settings_korean_ctx,
                        settings_fast_model, settings_fast_temp, settings_fast_ctx,
                        settings_vlm_model, settings_vlm_temp, settings_vlm_ctx,
                        settings_server_url, settings_timeout, settings_retry,
                        settings_langgraph, settings_crewai, settings_autogen,
                        settings_crewai_verbose, settings_autogen_rounds,
                        # LangGraph extended
                        settings_lg_checkpoint, settings_lg_human_review, settings_lg_hitl_threshold,
                        # CrewAI extended
                        settings_crewai_model, settings_crewai_process, settings_crewai_memory, settings_crewai_max_iter,
                        # AutoGen extended
                        settings_autogen_model, settings_autogen_debate_mode,
                        settings_autogen_threshold_low, settings_autogen_threshold_high, settings_autogen_always_debate,
                        # Distributed
                        settings_load_balancing,
                    ]

                    all_settings_outputs = [
                        settings_primary_model, settings_primary_temp, settings_primary_ctx,
                        settings_korean_model, settings_korean_temp, settings_korean_ctx,
                        settings_fast_model, settings_fast_temp, settings_fast_ctx,
                        settings_vlm_model, settings_vlm_temp, settings_vlm_ctx,
                        settings_server_url, settings_timeout, settings_retry,
                        settings_langgraph, settings_crewai, settings_autogen,
                        settings_crewai_verbose, settings_autogen_rounds,
                        # LangGraph extended
                        settings_lg_checkpoint, settings_lg_human_review, settings_lg_hitl_threshold,
                        # CrewAI extended
                        settings_crewai_model, settings_crewai_process, settings_crewai_memory, settings_crewai_max_iter,
                        # AutoGen extended
                        settings_autogen_model, settings_autogen_debate_mode,
                        settings_autogen_threshold_low, settings_autogen_threshold_high, settings_autogen_always_debate,
                        # Distributed
                        settings_load_balancing,
                    ]

                    load_settings_btn.click(
                        fn=load_current_settings,
                        outputs=all_settings_outputs
                    )

                    save_settings_btn.click(
                        fn=save_model_settings,
                        inputs=all_settings_inputs,
                        outputs=[settings_status_html]
                    )

                    apply_settings_btn.click(
                        fn=apply_model_changes,
                        outputs=[settings_status_html]
                    )

        # ==========================================
        # Navigation Event Handlers
        # ==========================================
        pages = [page_dashboard, page_single, page_batch, page_system,
                 page_adag_dashboard, page_adag_media, page_adag_text, page_settings]

        def show_page(idx):
            return [gr.update(visible=(i == idx)) for i in range(8)]

        nav_dashboard.click(fn=lambda: show_page(0), outputs=pages)
        nav_single.click(fn=lambda: show_page(1), outputs=pages)
        nav_batch.click(fn=lambda: show_page(2), outputs=pages)
        nav_system.click(fn=lambda: show_page(3), outputs=pages)
        nav_adag_dash.click(fn=lambda: show_page(4), outputs=pages)
        nav_adag_media.click(fn=lambda: show_page(5), outputs=pages)
        nav_adag_text.click(fn=lambda: show_page(6), outputs=pages)
        nav_settings.click(fn=lambda: show_page(7), outputs=pages)

        # ADAG Dashboard Quick Action buttons
        adag_quick_media.click(fn=lambda: show_page(5), outputs=pages)
        adag_quick_text.click(fn=lambda: show_page(6), outputs=pages)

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

    _require_legacy_dev_flag("Gradio UI (ui_gradio.py)")
    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        share=False,
        show_error=True,
        theme=gr.themes.Soft(),
        css=custom_css,
        js=nav_js
    )


def _require_legacy_dev_flag(what: str) -> None:
    """2026-11-26 (secure by default): this legacy entry point has NO authentication and is not part of
    the sellable release (docs/RELEASE_SCOPE.md). It only starts when the operator opts in explicitly."""
    import os as _os
    import sys as _sys
    if _os.getenv("TRUTHLENS_DEV_ENABLE_LEGACY_UI", "0").strip().lower() not in ("1", "true", "yes"):
        _sys.stderr.write(
            f"[TruthLens] {what} is a legacy, UNAUTHENTICATED entry point and is disabled by default.\n"
            "Use the authenticated API (services/ai-core/src/api/server.py) and the React dashboard instead.\n"
            "For local development only: TRUTHLENS_DEV_ENABLE_LEGACY_UI=1 (binds to 127.0.0.1).\n")
        raise SystemExit(2)
    _sys.stderr.write(f"!!! [DEV] {what}: legacy UNAUTHENTICATED entry point enabled by "
                      "TRUTHLENS_DEV_ENABLE_LEGACY_UI=1 — never expose this to a network !!!\n")


if __name__ == "__main__":
    main()
