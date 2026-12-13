// 2026-12-13: 합성 수치용 고정 화면을 실제 분석 결과 화면(DetectionPanel)으로 교체. 서버: /ai/detection/blending-analysis
import { Palette } from 'lucide-react';
import DetectionPanel from '../components/DetectionPanel';

export default function BlendingAnalysisPage() {
  return <DetectionPanel panel="blending-analysis" icon={Palette} />;
}
