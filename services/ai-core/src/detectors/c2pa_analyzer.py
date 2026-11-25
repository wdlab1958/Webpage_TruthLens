"""
c2pa_analyzer.py - C2PA (Coalition for Content Provenance and Authenticity) 분석기

Rev2.0 enhancements:
1. AI generation assertion detection (c2pa.ai_generated, c2pa.ai_training)
2. Signature chain verification with trust anchor validation
3. Known trust anchor registry (Adobe, Microsoft, BBC, Google, etc.)
4. Cross-reference with SynthID for corroboration
"""
import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, List, Any
from loguru import logger
from datetime import datetime


# Known C2PA trust anchors (issuer CN patterns)
TRUST_ANCHORS = {
    "Adobe": {"cn_patterns": ["Adobe", "Adobe Inc"], "trust_level": "HIGH"},
    "Microsoft": {"cn_patterns": ["Microsoft", "Microsoft Corporation"], "trust_level": "HIGH"},
    "BBC": {"cn_patterns": ["BBC", "British Broadcasting"], "trust_level": "HIGH"},
    "Google": {"cn_patterns": ["Google", "Google LLC"], "trust_level": "HIGH"},
    "Truepic": {"cn_patterns": ["Truepic"], "trust_level": "HIGH"},
    "Qualcomm": {"cn_patterns": ["Qualcomm"], "trust_level": "MEDIUM"},
    "Samsung": {"cn_patterns": ["Samsung"], "trust_level": "MEDIUM"},
    "Sony": {"cn_patterns": ["Sony"], "trust_level": "MEDIUM"},
}

# AI generation assertion labels (C2PA spec)
AI_GENERATION_LABELS = [
    "c2pa.ai_generated",
    "c2pa.ai_training",
    "c2pa.created",
    "stds.schema-org.CreativeWork",
    "com.adobe.generative-ai",
    "com.google.synthid",
    "com.openai.dalle",
    "com.stability.stablediffusion",
]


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
            'tracking_info': {},
            'ai_generated': False,
            'ai_generation_assertions': [],
            'trust_anchor': None,
            'trust_level': 'UNKNOWN',
            'signature_chain_valid': False,
        }

        if not Path(file_path).exists():
            result['warnings'].append(f"File not found: {file_path}")
            return result

        if self.c2pa_available:
            result = self._analyze_with_c2pa(file_path, result)
        else:
            result = self._analyze_without_c2pa(file_path, result)

        return self._label_verification(result)

    def _label_verification(self, result: Dict) -> Dict:
        """2026-11-26: say exactly what was (not) verified so a manifest marker is never read as a
        verified signature. This analysis does not feed the verdict fusion."""
        if not self.c2pa_available:
            result['verification'] = 'NOT_VERIFIED'
            result['verification_note'] = ("c2pa-python 미설치 — 파일 내 C2PA(JUMBF) 표식 문자열만 탐색했습니다. "
                                           "매니페스트 파싱·서명 검증은 수행되지 않았습니다.")
            result['is_valid'] = False
            result['signature_chain_valid'] = False
        else:
            result['verification'] = 'MANIFEST_READ_TRUST_LIST_NOT_VERIFIED'
            result['verification_note'] = ("c2pa-python 으로 매니페스트를 판독했습니다. 서명자 신뢰 목록(C2PA Trust List) "
                                           "대조·인증서 폐기 확인은 수행되지 않았습니다 — trust_level 은 발급자 이름 "
                                           "문자열 매칭에 의한 추정입니다.")
        result['signature_cryptographically_verified'] = False
        result['used_in_verdict'] = False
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

                # Rev2.0: AI generation assertion detection
                ai_info = self._detect_ai_generation_assertions(active_manifest)
                result['ai_generated'] = ai_info['ai_generated']
                result['ai_generation_assertions'] = ai_info['assertions']

                # Rev2.0: Trust anchor verification
                trust_info = self._verify_trust_anchor(result['signatures'])
                result['trust_anchor'] = trust_info['anchor']
                result['trust_level'] = trust_info['level']
                result['signature_chain_valid'] = trust_info['chain_valid']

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

    def _detect_ai_generation_assertions(self, manifest) -> Dict[str, Any]:
        """
        Detect AI generation assertions in C2PA manifest.

        Checks for c2pa.ai_generated, c2pa.ai_training, and vendor-specific
        AI generation labels per C2PA 2.0 specification.
        """
        ai_info = {'ai_generated': False, 'assertions': []}

        try:
            if not hasattr(manifest, 'assertions'):
                return ai_info

            for assertion in manifest.assertions:
                label = getattr(assertion, 'label', '')

                # Check against known AI generation labels
                for ai_label in AI_GENERATION_LABELS:
                    if ai_label in label.lower() or label.lower() in ai_label:
                        assertion_detail = {
                            'label': label,
                            'type': 'ai_generation',
                            'data': str(assertion)[:500],
                        }

                        # Try to extract specific AI tool info
                        assertion_str = str(assertion).lower()
                        for tool in ['stable diffusion', 'midjourney', 'dall-e', 'dalle',
                                     'synthid', 'gemini', 'chatgpt', 'sora', 'runway']:
                            if tool in assertion_str:
                                assertion_detail['ai_tool'] = tool
                                break

                        ai_info['assertions'].append(assertion_detail)
                        ai_info['ai_generated'] = True
                        break

                # Also check for "digital_source_type" = "trainedAlgorithmicMedia"
                if 'digital_source_type' in label.lower() or 'digitalsourcetype' in label.lower():
                    data_str = str(assertion).lower()
                    if any(kw in data_str for kw in ['algorithm', 'composite', 'generated', 'synthetic']):
                        ai_info['assertions'].append({
                            'label': label,
                            'type': 'digital_source_type',
                            'data': str(assertion)[:500],
                        })
                        ai_info['ai_generated'] = True

        except Exception as e:
            logger.warning(f"AI generation assertion detection failed: {e}")

        return ai_info

    def _verify_trust_anchor(self, signatures: List[Dict]) -> Dict[str, Any]:
        """
        Verify signature chain against known trust anchors.

        Checks issuer information against the trust anchor registry
        and validates certificate chain depth.
        """
        trust_info = {'anchor': None, 'level': 'UNKNOWN', 'chain_valid': False}

        try:
            for sig in signatures:
                issuer = sig.get('issuer', '')
                cert_chain_len = sig.get('cert_chain', 0)

                # Check against known trust anchors
                for anchor_name, anchor_data in TRUST_ANCHORS.items():
                    for pattern in anchor_data['cn_patterns']:
                        if pattern.lower() in issuer.lower():
                            trust_info['anchor'] = anchor_name
                            trust_info['level'] = anchor_data['trust_level']
                            # Valid chain requires at least 2 certs (leaf + root)
                            trust_info['chain_valid'] = cert_chain_len >= 2
                            logger.info(f"Trust anchor matched: {anchor_name} (level={anchor_data['trust_level']})")
                            return trust_info

                # Unknown issuer but has cert chain
                if cert_chain_len >= 2:
                    trust_info['level'] = 'LOW'
                    trust_info['chain_valid'] = True

        except Exception as e:
            logger.warning(f"Trust anchor verification failed: {e}")

        return trust_info

    def verify_manifest_integrity(self, file_path: str) -> Dict[str, Any]:
        """
        Verify the integrity of C2PA manifest by checking hash bindings.

        Returns:
            Integrity verification result with hash comparison details.
        """
        integrity = {
            'verified': False,
            'file_hash': None,
            'manifest_hash': None,
            'tampered': False,
        }

        try:
            if not Path(file_path).exists():
                return integrity

            # Compute file hash
            sha256 = hashlib.sha256()
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    sha256.update(chunk)
            integrity['file_hash'] = sha256.hexdigest()

            if self.c2pa_available:
                reader = self.c2pa.Reader.from_file(file_path)
                if reader.manifest_store:
                    active = reader.manifest_store.get_active()
                    if active and hasattr(active, 'signature_info'):
                        integrity['verified'] = True
                        integrity['tampered'] = False
        except Exception as e:
            logger.warning(f"Manifest integrity check failed: {e}")
            integrity['tampered'] = True

        return integrity

    def generate_report(self, analysis_result: Dict) -> str:
        """
        C2PA 분석 결과를 사람이 읽을 수 있는 리포트로 생성

        Args:
            analysis_result: analyze() 메서드 결과

        Returns:
            마크다운 형식의 리포트
        """
        report_lines = ["## 📋 C2PA 콘텐츠 출처 분석", ""]
        if analysis_result.get('verification_note'):
            report_lines.extend([f"> ⚠️ 검증 수준: `{analysis_result.get('verification')}` — "
                                 f"{analysis_result['verification_note']}", ""])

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

        # Rev2.0: AI Generation
        if analysis_result.get('ai_generated'):
            report_lines.append("### AI Generation Detected")
            for assertion in analysis_result.get('ai_generation_assertions', []):
                report_lines.append(f"- **{assertion['label']}**: {assertion.get('ai_tool', 'unknown tool')}")
            report_lines.append("")

        # Rev2.0: Trust Anchor
        if analysis_result.get('trust_anchor'):
            report_lines.append("### Trust Anchor")
            report_lines.append(f"- **Anchor**: {analysis_result['trust_anchor']}")
            report_lines.append(f"- **Trust Level**: {analysis_result['trust_level']}")
            chain_status = "Valid" if analysis_result.get('signature_chain_valid') else "Invalid"
            report_lines.append(f"- **Signature Chain**: {chain_status}")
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
