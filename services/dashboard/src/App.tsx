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
            {
              path: 'admin',
              element: <AdminRoute />,
              children: [
                { index: true, element: <AdminPage /> },
                { path: 'organizations', element: <OrganizationsPage /> },
                { path: 'api-keys', element: <ApiKeysPage /> },
              ],
            },
          ],
        },
      ],
    },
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
