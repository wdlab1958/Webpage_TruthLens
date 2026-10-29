import {
  createBrowserRouter,
  RouterProvider,
  Navigate,
  Outlet,
} from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useAuthStore } from './stores/authStore';
import Layout from './components/Layout';
import { RouteErrorBoundary, NotFoundPage } from './components/ErrorPages';
import LoginPage from './pages/LoginPage';
import AnalyzePage from './pages/AnalyzePage';
import ResultsPage from './pages/ResultsPage';
import HistoryPage from './pages/HistoryPage';
import BIPage from './pages/BIPage';
import AdminPage from './pages/AdminPage';
import SettingsPage from './pages/SettingsPage';
import ApiDocsPage from './pages/ApiDocsPage';
import OrganizationsPage from './pages/OrganizationsPage';
import ApiKeysPage from './pages/ApiKeysPage';
import AgentSettingsPage from './pages/AgentSettingsPage';
import AutoGenDebatePage from './pages/AutoGenDebatePage';
import LLMSettingsPage from './pages/LLMSettingsPage';
import ADAGRedTeamPage from './pages/ADAGRedTeamPage';
import MCSimulationPage from './pages/MCSimulationPage';
// Rev 3.0 — 공간·주파수 도메인
import DMDetectionPage from './pages/DMDetectionPage';
import ViTAnalysisPage from './pages/ViTAnalysisPage';
import BlendingAnalysisPage from './pages/BlendingAnalysisPage';
import FrequencyAnalysisPage from './pages/FrequencyAnalysisPage';
import FoundationModelsPage from './pages/FoundationModelsPage';
// Rev 3.0 — 시간·생체 분석
import TemporalAnalysisPage from './pages/TemporalAnalysisPage';
import LipForensicsPage from './pages/LipForensicsPage';
import MicroExpressionPage from './pages/MicroExpressionPage';
import GazeAnalysisPage from './pages/GazeAnalysisPage';
import HeadPosePage from './pages/HeadPosePage';
// Rev 3.0 — 오디오 포렌식
import AudioForensicsPage from './pages/AudioForensicsPage';
import AudioSSLPage from './pages/AudioSSLPage';
import VocoderIdPage from './pages/VocoderIdPage';
// Rev 3.0 — 방어 & XAI
import XAIDeepDivePage from './pages/XAIDeepDivePage';
import ForensicReportPage from './pages/ForensicReportPage';
import ThreeClassPage from './pages/ThreeClassPage';
import ProactiveDefensePage from './pages/ProactiveDefensePage';
// Module #39 — Model Fingerprinter
import ModelFingerprinterPage from './pages/ModelFingerprinterPage';
// Rev 3.0 — 실시간 & 인프라
import RealtimeMonitorPage from './pages/RealtimeMonitorPage';
import ThreatIntelPage from './pages/ThreatIntelPage';
import FingerprintDBPage from './pages/FingerprintDBPage';
import ModelDistillationPage from './pages/ModelDistillationPage';
// Rev 4.0 — Multi-Agent Framework (P0/P1)
import MultiAgentPage from './pages/MultiAgentPage';
// Rev 4.3 — Module #40 T-GD Attribution
import TGDAttributionPage from './pages/TGDAttributionPage';
// Rev 4.4 — Ontology Pipeline Validator
import OntologyPipelinePage from './pages/OntologyPipelinePage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
});

function ProtectedRoute() {
  const token = useAuthStore((s) => s.token);
  if (!token) return <Navigate to="/login" replace />;
  return <Outlet />;
}

function AdminRoute() {
  const { token, user } = useAuthStore();
  if (!token) return <Navigate to="/login" replace />;
  if (user?.role !== 'ADMIN') return <Navigate to="/" replace />;
  return <Outlet />;
}

const router = createBrowserRouter(
  [
    { path: '/login', element: <LoginPage /> },
    {
      path: '/',
      element: <ProtectedRoute />,
      errorElement: <RouteErrorBoundary />,
      children: [
        {
          element: <Layout />,
          children: [
            { index: true, element: <AnalyzePage /> },
            { path: 'results/:jobId', element: <ResultsPage /> },
            { path: 'history', element: <HistoryPage /> },
            { path: 'bi', element: <BIPage /> },
            { path: 'settings', element: <SettingsPage /> },
            { path: 'api-docs', element: <ApiDocsPage /> },
            { path: 'docs', element: <Navigate to="/api-docs" replace /> },
            { path: 'agent-settings', element: <AgentSettingsPage /> },
            { path: 'autogen-debate', element: <AutoGenDebatePage /> },
            { path: 'llm-settings', element: <LLMSettingsPage /> },
            { path: 'adag-redteam', element: <ADAGRedTeamPage /> },
            { path: 'mc-simulation', element: <MCSimulationPage /> },
            // Rev 3.0 — 공간·주파수 도메인 (전용 페이지)
            { path: 'dm-detection', element: <DMDetectionPage /> },
            { path: 'vit-analysis', element: <ViTAnalysisPage /> },
            { path: 'blending-analysis', element: <BlendingAnalysisPage /> },
            { path: 'frequency-analysis', element: <FrequencyAnalysisPage /> },
            { path: 'foundation-models', element: <FoundationModelsPage /> },
            // Rev 3.0 — 시간·생체 분석 (전용 페이지)
            { path: 'temporal-analysis', element: <TemporalAnalysisPage /> },
            { path: 'lip-forensics', element: <LipForensicsPage /> },
            { path: 'micro-expression', element: <MicroExpressionPage /> },
            { path: 'gaze-analysis', element: <GazeAnalysisPage /> },
            { path: 'head-pose', element: <HeadPosePage /> },
            // Rev 3.0 — 오디오 포렌식 (전용 페이지)
            { path: 'audio-forensics', element: <AudioForensicsPage /> },
            { path: 'audio-ssl', element: <AudioSSLPage /> },
            { path: 'vocoder-id', element: <VocoderIdPage /> },
            // Rev 3.0 — 방어 & XAI (전용 페이지)
            { path: 'xai-deep-dive', element: <XAIDeepDivePage /> },
            { path: 'model-fingerprinter', element: <ModelFingerprinterPage /> },
            { path: 'forensic-report', element: <ForensicReportPage /> },
            { path: 'three-class', element: <ThreeClassPage /> },
            { path: 'proactive-defense', element: <ProactiveDefensePage /> },
            // Rev 3.0 — 실시간 & 인프라 (전용 페이지)
            { path: 'realtime-monitor', element: <RealtimeMonitorPage /> },
            { path: 'threat-intel', element: <ThreatIntelPage /> },
            { path: 'fingerprint-db', element: <FingerprintDBPage /> },
            { path: 'model-distillation', element: <ModelDistillationPage /> },
            // Rev 4.0 — Multi-Agent Framework (P0/P1)
            { path: 'multi-agent', element: <MultiAgentPage /> },
            // Rev 4.3 — Module #40 T-GD Attribution
            { path: 'tgd-attribution', element: <TGDAttributionPage /> },
            // Rev 4.4 — Ontology Pipeline Validator
            { path: 'ontology-pipeline', element: <OntologyPipelinePage /> },
            // Admin
            {
              path: 'admin',
              element: <AdminRoute />,
              children: [
                { index: true, element: <AdminPage /> },
                { path: 'organizations', element: <OrganizationsPage /> },
                { path: 'api-keys', element: <ApiKeysPage /> },
              ],
            },
            // M-10: custom 404 inside the authenticated layout
            { path: '*', element: <NotFoundPage /> },
          ],
        },
      ],
    },
    { path: '*', element: <NotFoundPage /> },
  ],
  {
    future: {
      v7_relativeSplatPath: true,
    },
  },
);

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Toaster position="top-right" />
      <RouterProvider
        router={router}
        future={{ v7_startTransition: true }}
      />
    </QueryClientProvider>
  );
}
