"""
c2pa_analyzer.py - C2PA (Coalition for Content Provenance and Authenticity) 분석기

콘텐츠 출처, 편집 이력, 제작자 정보를 추출하여 딥페이크 유포자 추적에 활용
"""
import json
from pathlib import Path
from typing import Optional, Dict, List, Any
from loguru import logger
from datetime import datetime


class C2PAAnalyzer:
    """
    C2PA 메타데이터를 분석하여 콘텐츠 출처 추적

    C2PA는 Adobe, Microsoft, BBC 등이 참여하는 오픈 표준으로
    디지털 콘텐츠의 출처와 편집 이력을 검증 가능하게 함
    """

    def __init__(self):
        """C2PA 분석기 초기화"""
        self.c2pa_available = False
        self._check_c2pa_support()
        logger.info(f"C2PA Analyzer initialized (available: {self.c2pa_available})")

    def _check_c2pa_support(self):
        """C2PA 라이브러리 사용 가능 여부 확인"""
        try:
            import c2pa
            self.c2pa = c2pa
            self.c2pa_available = True
            logger.info("c2pa-python library detected")
        except ImportError:
            logger.warning("c2pa-python not installed - C2PA analysis will be limited")
            self.c2pa_available = False

    def analyze(self, file_path: str) -> Dict[str, Any]:
        """
        파일의 C2PA 메타데이터 분석

        Args:
            file_path: 분석할 미디어 파일 경로

        Returns:
            C2PA 분석 결과 딕셔너리
        """
        result = {
            'has_c2pa': False,
            'is_valid': False,
            'provenance_chain': [],
            'creator_info': {},
            'edit_history': [],
            'signatures': [],
            'warnings': [],
            'tracking_info': {}
        }

        if not Path(file_path).exists():
            result['warnings'].append(f"File not found: {file_path}")
            return result

        if self.c2pa_available:
            result = self._analyze_with_c2pa(file_path, result)
        else:
            result = self._analyze_without_c2pa(file_path, result)

        return result

    def _analyze_with_c2pa(self, file_path: str, result: Dict) -> Dict:
        """
        c2pa-python 라이브러리를 사용한 분석

        Args:
            file_path: 파일 경로
            result: 결과 딕셔너리

        Returns:
            업데이트된 결과 딕셔너리
        """
        try:
            # C2PA manifest 읽기
            reader = self.c2pa.Reader.from_file(file_path)

            if reader.manifest_store is None:
                result['warnings'].append("No C2PA manifest found in file")
                return result

            result['has_c2pa'] = True

            # Active manifest 가져오기
            active_manifest = reader.manifest_store.get_active()

            if active_manifest:
                result['is_valid'] = True

                # 제작자 정보 추출
                if hasattr(active_manifest, 'claim_generator'):
                    result['creator_info']['generator'] = active_manifest.claim_generator

                if hasattr(active_manifest, 'title'):
                    result['creator_info']['title'] = active_manifest.title

                # 서명 정보
                if hasattr(active_manifest, 'signature_info'):
                    sig_info = active_manifest.signature_info
                    result['signatures'].append({
                        'issuer': getattr(sig_info, 'issuer', 'Unknown'),
                        'time': getattr(sig_info, 'time', None),
                        'cert_chain': len(getattr(sig_info, 'cert_chain', []))
                    })

                # Assertions (주장) 분석
                if hasattr(active_manifest, 'assertions'):
                    for assertion in active_manifest.assertions:
                        assertion_data = {
                            'label': getattr(assertion, 'label', 'unknown'),
                            'data': str(assertion)[:200]
                        }

                        # 편집 이력 추출
                        if 'actions' in assertion_data['label'].lower():
                            result['edit_history'].append(assertion_data)

                # Provenance chain (출처 체인) 구축
                result['provenance_chain'] = self._build_provenance_chain(reader.manifest_store)

                # 추적 정보 추출
                result['tracking_info'] = self._extract_tracking_info(active_manifest)

            logger.info(f"C2PA analysis complete: {file_path}")

        except Exception as e:
            logger.error(f"C2PA analysis failed: {e}")
            result['warnings'].append(f"C2PA parsing error: {str(e)}")

        return result

    def _analyze_without_c2pa(self, file_path: str, result: Dict) -> Dict:
        """
        c2pa 라이브러리 없이 기본 분석 (JUMBF 시그니처 검사)

        Args:
            file_path: 파일 경로
            result: 결과 딕셔너리

        Returns:
            업데이트된 결과 딕셔너리
        """
        try:
            # JPEG Universal Metadata Box Format (JUMBF) 시그니처 확인
            with open(file_path, 'rb') as f:
                content = f.read(1024 * 1024)  # 첫 1MB 확인

                # C2PA JUMBF 박스 시그니처
                jumbf_signatures = [
                    b'c2pa',  # C2PA manifest
                    b'jumb',  # JUMBF box
                    b'c2ma',  # C2PA manifest assertion
                ]

                for sig in jumbf_signatures:
                    if sig in content:
                        result['has_c2pa'] = True
                        result['warnings'].append(
                            "C2PA data detected but c2pa-python not installed. "
                            "Install with: pip install c2pa-python"
                        )
                        break

            logger.info(f"Basic C2PA check complete: {file_path}")

        except Exception as e:
            logger.error(f"Basic C2PA check failed: {e}")
            result['warnings'].append(f"File reading error: {str(e)}")

        return result

    def _build_provenance_chain(self, manifest_store) -> List[Dict]:
        """
        Provenance chain (출처 체인) 구축

        Args:
            manifest_store: C2PA manifest store

        Returns:
            Provenance chain 리스트
        """
        chain = []

        try:
            # 모든 manifest 순회
            manifests = manifest_store.manifests() if hasattr(manifest_store, 'manifests') else []

            for manifest in manifests:
                chain_item = {
                    'label': getattr(manifest, 'label', 'unknown'),
                    'timestamp': None,
                    'generator': getattr(manifest, 'claim_generator', 'Unknown'),
                    'actions': []
                }

                # 타임스탬프 추출
                if hasattr(manifest, 'signature_info'):
                    sig_info = manifest.signature_info
                    if hasattr(sig_info, 'time'):
                        chain_item['timestamp'] = sig_info.time

                chain.append(chain_item)

        except Exception as e:
            logger.warning(f"Failed to build provenance chain: {e}")

        return chain

    def _extract_tracking_info(self, manifest) -> Dict[str, Any]:
        """
        유포자 추적을 위한 정보 추출

        Args:
            manifest: C2PA manifest

        Returns:
            추적 정보 딕셔너리
        """
        tracking = {
            'creator_software': None,
            'creation_device': None,
            'original_source': None,
            'distribution_chain': [],
            'modification_count': 0
        }

        try:
            # Claim generator (제작 소프트웨어)
            if hasattr(manifest, 'claim_generator'):
                tracking['creator_software'] = manifest.claim_generator

            # Assertions에서 추가 정보 추출
            if hasattr(manifest, 'assertions'):
                for assertion in manifest.assertions:
                    label = getattr(assertion, 'label', '')

                    # 편집 횟수 카운트
                    if 'action' in label.lower():
                        tracking['modification_count'] += 1

                    # 디바이스 정보
                    if 'exif' in label.lower() or 'device' in label.lower():
                        # EXIF assertion에서 디바이스 정보 추출
                        tracking['creation_device'] = str(assertion)[:100]

        except Exception as e:
            logger.warning(f"Failed to extract tracking info: {e}")

        return tracking

    def generate_report(self, analysis_result: Dict) -> str:
        """
        C2PA 분석 결과를 사람이 읽을 수 있는 리포트로 생성

        Args:
            analysis_result: analyze() 메서드 결과

        Returns:
            마크다운 형식의 리포트
        """
        report_lines = ["## 📋 C2PA 콘텐츠 출처 분석", ""]

        if not analysis_result['has_c2pa']:
            report_lines.extend([
                "**상태**: ❌ C2PA 메타데이터 없음",
                "",
                "이 파일에는 C2PA 콘텐츠 인증 정보가 포함되어 있지 않습니다.",
                "출처 추적이 제한됩니다.",
                ""
            ])
        else:
            status = "✅ 유효" if analysis_result['is_valid'] else "⚠️ 무효"
            report_lines.extend([
                f"**상태**: {status}",
                ""
            ])

            # 제작자 정보
            if analysis_result['creator_info']:
                report_lines.append("### 제작자 정보")
                for key, value in analysis_result['creator_info'].items():
                    report_lines.append(f"- **{key}**: {value}")
                report_lines.append("")

            # Provenance chain
            if analysis_result['provenance_chain']:
                report_lines.append("### 출처 체인 (Provenance Chain)")
                for i, item in enumerate(analysis_result['provenance_chain'], 1):
                    report_lines.append(f"{i}. **{item['generator']}**")
                    if item['timestamp']:
                        report_lines.append(f"   - 시간: {item['timestamp']}")
                report_lines.append("")

            # 편집 이력
            if analysis_result['edit_history']:
                report_lines.append("### 편집 이력")
                report_lines.append(f"총 {len(analysis_result['edit_history'])}회 편집됨")
                report_lines.append("")

            # 추적 정보
            tracking = analysis_result['tracking_info']
            if tracking and any(tracking.values()):
                report_lines.append("### 🔍 유포자 추적 정보")
                if tracking.get('creator_software'):
                    report_lines.append(f"- **제작 소프트웨어**: {tracking['creator_software']}")
                if tracking.get('modification_count'):
                    report_lines.append(f"- **수정 횟수**: {tracking['modification_count']}")
                report_lines.append("")

        # 경고
        if analysis_result['warnings']:
            report_lines.append("### ⚠️ 경고")
            for warning in analysis_result['warnings']:
                report_lines.append(f"- {warning}")
            report_lines.append("")

        return "\n".join(report_lines)


# 전역 인스턴스
_c2pa_analyzer = None


def get_c2pa_analyzer() -> C2PAAnalyzer:
    """C2PA 분석기 싱글톤 인스턴스 반환"""
    global _c2pa_analyzer
    if _c2pa_analyzer is None:
        _c2pa_analyzer = C2PAAnalyzer()
    return _c2pa_analyzer


if __name__ == "__main__":
    # 테스트
    analyzer = C2PAAnalyzer()

    test_file = "test_image.jpg"
    if Path(test_file).exists():
        result = analyzer.analyze(test_file)
        print(json.dumps(result, indent=2))
        print("\n" + analyzer.generate_report(result))
    else:
        print(f"Test file not found: {test_file}")
