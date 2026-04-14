import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react({ fastRefresh: true })],
  server: {
    host: '0.0.0.0',
    port: 7001,
    strictPort: true,
    hmr: {
      protocol: 'ws',
      host: '10.10.30.104',
      port: 7001,
    },
    headers: {
      'Cache-Control': 'no-store',
    },
    proxy: {
      '/api/v1/detect/history': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/detect\/history/, '/ai/detect/history'),
      },
      '/api/v1/detect/analytics': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/detect\/analytics/, '/ai/detect/analytics'),
      },
      // Rev 3.0 — /api/v1/detection/* (must be BEFORE /api/v1/detect to avoid prefix conflict)
      '/api/v1/detection': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/detection/, '/ai/detection'),
      },
      '/api/v1/detect/url': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/detect\/url/, '/detect/url'),
      },
      '/api/v1/detect': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/detect/, '/detect'),
      },
      '/api/v1/report': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/report/, '/report'),
      },
      '/api/v1/usage': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/usage/, '/ai/usage'),
      },
      '/api/v1/ollama': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/ollama/, '/ai/ollama'),
      },
      '/api/v1/agents': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/agents/, '/ai/agents'),
      },
      '/api/v1/pipeline': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/pipeline/, '/ai/pipeline'),
      },
      '/api/v1/autogen': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/autogen/, '/ai/autogen'),
      },
      '/api/v1/debate': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/debate/, '/ai/debate'),
      },
      '/api/v1/inference': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/inference/, '/ai/inference'),
      },
      '/api/v1/adag': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/adag/, '/ai/adag'),
      },
      '/api/v1/mc-fusion': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/mc-fusion/, '/ai/mc-fusion'),
        timeout: 600000,
      },
      // Rev 4.0 — Multi-Agent Framework API
      '/api/v1/multi-agent': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/multi-agent/, '/ai/multi-agent'),
      },
      // Rev 3.0 신규 API 프록시
      '/api/v1/xai': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/xai/, '/ai/xai'),
      },
      '/api/v1/realtime': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/realtime/, '/ai/realtime'),
      },
      '/api/v1/threat-intel': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/threat-intel/, '/ai/threat-intel'),
      },
      '/api/v1/forensic-report': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/forensic-report/, '/ai/forensic-report'),
      },
      '/api/v1/fingerprint-db': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/fingerprint-db/, '/ai/fingerprint-db'),
      },
      '/api/v1/defense': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/defense/, '/ai/defense'),
      },
      '/api/v1/distillation': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/distillation/, '/ai/distillation'),
      },
      // Module #39 — Model Fingerprinter
      '/api/v1/fingerprinter': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/fingerprinter/, '/ai/fingerprinter'),
        timeout: 120000,
      },
      // Rev 4.3 — Module #40 T-GD Attribution API
      '/api/v1/tgd': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/tgd/, '/ai/tgd'),
      },
      // Rev 4.4 — Ontology Pipeline Validator API
      '/api/v1/ai/ontology': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/ai\/ontology/, '/ai/ontology'),
      },
      '/api/v1/auth': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/auth/, '/auth'),
      },
      '/api/v1/users': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/users/, '/users'),
      },
      '/api/v1/organizations': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/organizations/, '/organizations'),
      },
      // ── AiNex Consulting Platform (port 8001) ──────────────
      '/api/v1/ainex/security': {
        target: 'http://localhost:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/ainex\/security/, '/api/security'),
      },
      '/api/v1/ainex': {
        target: 'http://localhost:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1\/ainex/, '/api/v1'),
      },
      '/ainex/static': {
        target: 'http://localhost:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/ainex\/static/, '/static'),
      },
      '/ainex': {
        target: 'http://localhost:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/ainex/, '/'),
      },
      // ───────────────────────────────────────────────────────
      '/api/v1': {
        target: 'http://localhost:8002',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/v1/, ''),
      },
      '/ws': {
        target: 'ws://localhost:8002',
        ws: true,
        changeOrigin: true,
      },
    },
  },
  optimizeDeps: {
    include: [
      'react', 'react-dom', 'react-router-dom',
      '@tanstack/react-query', 'axios', 'react-hot-toast',
      'lucide-react', 'clsx', 'recharts',
    ],
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
});
