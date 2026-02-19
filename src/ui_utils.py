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
                "메트릭": "조작 확률",
                "값": f"{visual.get('fake_probability', 0) * 100:.1f}%",
                "상태": "의심스러움" if visual.get("fake_probability", 0) > 0.5 else "정상"
            })
            rows.append({
                "분석 모듈": "시각적 분석",
                "메트릭": "평균 라플라시안 분산",
                "값": f"{visual.get('average_laplacian', 0):.2f}",
                "상태": "의심스러움" if visual.get("is_suspicious") else "정상"
            })
            if visual.get("face_detection_rate") is not None:
                rows.append({
                    "분석 모듈": "시각적 분석",
                    "메트릭": "얼굴 검출율",
                    "값": f"{visual.get('face_detection_rate', 0) * 100:.1f}%",
                    "상태": "정상" if visual.get('face_detection_rate', 0) > 0.5 else "의심스러움"
                })
            rows.append({
                "분석 모듈": "시각적 분석",
                "메트릭": "분석 방법",
                "값": visual.get("method", "unknown"),
                "상태": "-"
            })

    # 오디오 분석
    if audio := details.get("audio"):
        if not audio.get("skipped"):
            rows.append({
                "분석 모듈": "오디오 분석",
                "메트릭": "조작 확률",
                "값": f"{audio.get('fake_probability', 0) * 100:.1f}%",
                "상태": "의심스러움" if audio.get("fake_probability", 0) > 0.5 else "정상"
            })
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
            rows.append({
                "분석 모듈": "생체신호 분석",
                "메트릭": "조작 확률",
                "값": f"{bio.get('fake_probability', 0) * 100:.1f}%",
                "상태": "의심스러움" if bio.get("fake_probability", 0) > 0.5 else "정상"
            })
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

    # A/V 동기화 분석
    if av_sync := details.get("av_sync"):
        if not av_sync.get("skipped"):
            rows.append({
                "분석 모듈": "A/V 동기화",
                "메트릭": "조작 확률",
                "값": f"{av_sync.get('fake_probability', 0) * 100:.1f}%",
                "상태": "의심스러움" if av_sync.get("fake_probability", 0) > 0.5 else "정상"
            })
            if lip_sync := av_sync.get("lip_sync"):
                rows.append({
                    "분석 모듈": "A/V 동기화",
                    "메트릭": "립싱크 상관계수",
                    "값": f"{lip_sync.get('correlation', 0):.3f}",
                    "상태": "정상" if lip_sync.get("correlation", 0) > 0.3 else "비정상"
                })
            if speaker := av_sync.get("speaker_consistency"):
                rows.append({
                    "분석 모듈": "A/V 동기화",
                    "메트릭": "화자 일관성",
                    "값": f"{speaker.get('avg_distance', 0):.3f}",
                    "상태": "정상" if speaker.get("avg_distance", 0) < 0.3 else "의심스러움"
                })

    # OCR/텍스트 포렌식
    if ocr := details.get("ocr"):
        if not ocr.get("skipped"):
            text_count = ocr.get("text_region_count", len(ocr.get("text_regions", [])))
            rows.append({
                "분석 모듈": "OCR 포렌식",
                "메트릭": "검출 텍스트 영역",
                "값": str(text_count),
                "상태": "-"
            })

    # 교차 모달 검증
    if cross := details.get("cross_modal"):
        if not cross.get("skipped"):
            anomaly_count = len(cross.get("anomalies", []))
            rows.append({
                "분석 모듈": "교차 모달 검증",
                "메트릭": "이상 징후",
                "값": f"{anomaly_count} 건",
                "상태": "정상" if anomaly_count == 0 else "의심스러움"
            })

    # Few-shot 분석
    if few_shot := details.get("few_shot"):
        if not few_shot.get("skipped"):
            rows.append({
                "분석 모듈": "Few-shot 분석",
                "메트릭": "유사 사례 일치율",
                "값": f"{few_shot.get('similarity', 0) * 100:.1f}%",
                "상태": "-"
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


def create_system_overview_html() -> str:
    """시스템 개요 HTML 카드 생성 (다크 모드 호환)"""
    S = "box-shadow:0 1px 3px rgba(0,0,0,0.3)"
    C = "background:rgba(255,255,255,0.06); border:1px solid rgba(148,163,184,0.15); border-radius:12px"

    return f"""
    <div style="padding:0;">

      <!-- Hero Banner -->
      <div style="background:linear-gradient(135deg, rgba(59,130,246,0.15) 0%, rgba(139,92,246,0.12) 50%, rgba(16,185,129,0.10) 100%);
                  border:1px solid rgba(59,130,246,0.2); border-radius:16px; padding:32px 36px; margin-bottom:28px; {S};">
        <div style="display:flex; align-items:center; gap:16px; margin-bottom:18px;">
          <div style="width:52px; height:52px; border-radius:14px; background:linear-gradient(135deg,#3b82f6,#8b5cf6);
                      display:flex; align-items:center; justify-content:center;">
            <svg width="28" height="28" fill="none" stroke="#fff" stroke-width="2" viewBox="0 0 24 24">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
          </div>
          <div>
            <div style="font-size:26px; font-weight:800; color:#f1f5f9; letter-spacing:-0.5px;">TruthLens v2.6.0</div>
            <div style="font-size:14px; color:#94a3b8; margin-top:2px;">Multi-Agent DeepFake Detection System</div>
          </div>
        </div>
        <div style="font-size:14px; color:#cbd5e1; line-height:1.7;">
          <b style="color:#e2e8f0;">LangGraph + CrewAI + AutoGen + Ollama</b> 기반 멀티에이전트 딥페이크 탐지 시스템.
          7개 Blue Team 탐지 에이전트와 CrewAI 6인 전문가 합의 판정, AutoGen 적대적 토론 (1v1 + GroupChat),
          그리고 4개 ADAG Red Team 모듈이 자동 피드백 루프로 연동되어 탐지 성능을 지속적으로 강화합니다.
        </div>
      </div>

      <!-- Stats Row -->
      <div style="display:grid; grid-template-columns:repeat(5,1fr); gap:14px; margin-bottom:28px;">
        <div style="{C}; padding:20px 16px; text-align:center; {S};">
          <div style="font-size:28px; font-weight:800; color:#3b82f6;">7</div>
          <div style="font-size:12px; color:#94a3b8; margin-top:4px;">Blue Team<br/>탐지 에이전트</div>
        </div>
        <div style="{C}; padding:20px 16px; text-align:center; {S};">
          <div style="font-size:28px; font-weight:800; color:#8b5cf6;">6</div>
          <div style="font-size:12px; color:#94a3b8; margin-top:4px;">CrewAI<br/>전문가 패널</div>
        </div>
        <div style="{C}; padding:20px 16px; text-align:center; {S};">
          <div style="font-size:28px; font-weight:800; color:#f59e0b;">9</div>
          <div style="font-size:12px; color:#94a3b8; margin-top:4px;">AutoGen<br/>토론 에이전트</div>
        </div>
        <div style="{C}; padding:20px 16px; text-align:center; {S};">
          <div style="font-size:28px; font-weight:800; color:#ef4444;">4</div>
          <div style="font-size:12px; color:#94a3b8; margin-top:4px;">ADAG Red Team<br/>공격 모듈</div>
        </div>
        <div style="{C}; padding:20px 16px; text-align:center; {S};">
          <div style="font-size:28px; font-weight:800; color:#10b981;">3</div>
          <div style="font-size:12px; color:#94a3b8; margin-top:4px;">AI 프레임워크<br/>오케스트레이션</div>
        </div>
      </div>

      <!-- Architecture Cards Row -->
      <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-bottom:28px;">

        <!-- LangGraph -->
        <div style="{C}; padding:24px; {S};">
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:14px;">
            <div style="width:36px; height:36px; border-radius:8px; background:rgba(59,130,246,0.15);
                        display:flex; align-items:center; justify-content:center;">
              <svg width="18" height="18" fill="none" stroke="#3b82f6" stroke-width="2" viewBox="0 0 24 24">
                <circle cx="12" cy="12" r="3"/><path d="M12 1v4M12 19v4M4.22 4.22l2.83 2.83M16.95 16.95l2.83 2.83M1 12h4M19 12h4M4.22 19.78l2.83-2.83M16.95 7.05l2.83-2.83"/></svg>
            </div>
            <div style="font-size:16px; font-weight:700; color:#f1f5f9;">LangGraph</div>
          </div>
          <div style="font-size:12px; color:#64748b; font-weight:600; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:8px;">Pipeline Orchestration</div>
          <ul style="margin:0; padding-left:16px; font-size:13px; color:#cbd5e1; line-height:1.9;">
            <li>StateGraph 비동기 워크플로우</li>
            <li><b style="color:#60a5fa;">Send()</b> 병렬 에이전트 디스패치</li>
            <li><b style="color:#60a5fa;">MemorySaver</b> Checkpoint</li>
            <li><b style="color:#60a5fa;">Human-in-the-Loop</b> 인터럽트</li>
            <li>조건부 라우팅 + 동적 융합</li>
          </ul>
        </div>

        <!-- CrewAI -->
        <div style="{C}; padding:24px; {S};">
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:14px;">
            <div style="width:36px; height:36px; border-radius:8px; background:rgba(139,92,246,0.15);
                        display:flex; align-items:center; justify-content:center;">
              <svg width="18" height="18" fill="none" stroke="#8b5cf6" stroke-width="2" viewBox="0 0 24 24">
                <path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 00-3-3.87"/><path d="M16 3.13a4 4 0 010 7.75"/></svg>
            </div>
            <div style="font-size:16px; font-weight:700; color:#f1f5f9;">CrewAI</div>
          </div>
          <div style="font-size:12px; color:#64748b; font-weight:600; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:8px;">Multi-Expert Verdict</div>
          <ul style="margin:0; padding-left:16px; font-size:13px; color:#cbd5e1; line-height:1.9;">
            <li><b style="color:#a78bfa;">6명 전문가</b> 심의 판정</li>
            <li>Sequential / Hierarchical 모드</li>
            <li>Visual + Audio + Bio + OCR + AV + Chief</li>
            <li>Ollama 로컬 LLM (llama3.2:3b)</li>
            <li>비활성화 시 자동 폴백</li>
          </ul>
        </div>

        <!-- AutoGen -->
        <div style="{C}; padding:24px; {S};">
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:14px;">
            <div style="width:36px; height:36px; border-radius:8px; background:rgba(245,158,11,0.15);
                        display:flex; align-items:center; justify-content:center;">
              <svg width="18" height="18" fill="none" stroke="#f59e0b" stroke-width="2" viewBox="0 0 24 24">
                <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>
            </div>
            <div style="font-size:16px; font-weight:700; color:#f1f5f9;">AutoGen</div>
          </div>
          <div style="font-size:12px; color:#64748b; font-weight:600; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:8px;">Adversarial Debate</div>
          <ul style="margin:0; padding-left:16px; font-size:13px; color:#cbd5e1; line-height:1.9;">
            <li>애매 구간 (0.35~0.65) 자동 발동</li>
            <li><b style="color:#fbbf24;">1v1</b>: Prosecutor vs. Defense</li>
            <li><b style="color:#fbbf24;">GroupChat</b>: 6 도메인 에이전트</li>
            <li>동적 임계값 자동 조정</li>
            <li>토론 전사록 + 구조화 판정</li>
          </ul>
        </div>

      </div>
    </div>
    """


def create_system_info_markdown() -> str:
    """시스템 정보를 마크다운으로 생성 (하위 호환)"""
    return "시스템 정보는 아래 탭에서 확인하세요."
