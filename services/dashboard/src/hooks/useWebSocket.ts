import { useEffect, useRef, useCallback, useState } from 'react';
import { useAuthStore } from '../stores/authStore';

interface WSMessage {
  type: string;
  task_id?: string;
  progress?: number;
  step?: string;
  status?: string;
  verdict?: string;
  confidence?: number;
  modality_scores?: Record<string, number>;
  evidence_chain?: Array<{ modality: string; finding: string; score: number }>;
  explanation?: string;
  processing_time_ms?: number;
  [key: string]: unknown;
}

interface UseTaskWebSocketOptions {
  onProgress?: (progress: number, step: string) => void;
  onResult?: (data: WSMessage) => void;
  onError?: (error: Event) => void;
  enabled?: boolean;
}

export function useTaskWebSocket(taskId: string | undefined, options: UseTaskWebSocketOptions = {}) {
  const { onProgress, onResult, onError, enabled = true } = options;
  const wsRef = useRef<WebSocket | null>(null);
  const [connected, setConnected] = useState(false);
  const pingRef = useRef<ReturnType<typeof setInterval>>();
  const mountedRef = useRef(true);
  const retryRef = useRef<ReturnType<typeof setTimeout>>();

  const connect = useCallback(() => {
    if (!taskId || !enabled || !mountedRef.current) return;

    // Close any existing connection first
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host; // includes port — proxied through Vite/Nginx
    // WebSockets are authenticated (2026-11-26). Browsers cannot set headers on a WebSocket, so the
    // session JWT travels as the `token` query parameter.
    const token = useAuthStore.getState().token;
    if (!token) return;
    const url = `${protocol}//${host}/ws/task/${taskId}?token=${encodeURIComponent(token)}`;

    try {
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!mountedRef.current) { ws.close(); return; }
        setConnected(true);
        pingRef.current = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send('ping');
          }
        }, 30000);
      };

      ws.onmessage = (event) => {
        try {
          const data: WSMessage = JSON.parse(event.data);
          if (data.type === 'pong') return;

          if (data.type === 'progress' && onProgress) {
            onProgress(data.progress ?? 0, data.step ?? '');
          } else if (data.type === 'result' && onResult) {
            onResult(data);
          }
        } catch {
          // ignore parse errors
        }
      };

      ws.onerror = () => {
        // Silently degrade — polling fallback handles this
        onError?.(new Event('error'));
      };

      ws.onclose = () => {
        setConnected(false);
        if (pingRef.current) clearInterval(pingRef.current);
      };
    } catch {
      // WebSocket connection failed, will fall back to polling
    }
  }, [taskId, enabled, onProgress, onResult, onError]);

  useEffect(() => {
    mountedRef.current = true;
    // Small delay to avoid connecting during initial page load/HMR
    retryRef.current = setTimeout(connect, 100);
    return () => {
      mountedRef.current = false;
      if (retryRef.current) clearTimeout(retryRef.current);
      if (pingRef.current) clearInterval(pingRef.current);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect]);

  return { connected };
}
