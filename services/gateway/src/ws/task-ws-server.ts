import { Server as HttpServer } from 'http';
import { WebSocketServer, WebSocket } from 'ws';

export function attachTaskWebSocketServer(httpServer: HttpServer): void {
  const wss = new WebSocketServer({ noServer: true });
  const aiCoreUrl = process.env.AI_CORE_URL || 'http://localhost:8200';
  const wsTarget = aiCoreUrl.replace(/^http/, 'ws');

  httpServer.on('upgrade', (req, socket, head) => {
    const pathname = req.url || '';

    const taskMatch = pathname.match(/^\/ws\/task\/(.+)/);
    const streamMatch = pathname.match(/^\/ws\/stream\/(.+)/);

    if (!taskMatch && !streamMatch) {
      return;
    }

    wss.handleUpgrade(req, socket, head, (clientWs) => {
      const upstream = new WebSocket(`${wsTarget}${pathname}`);

      upstream.on('open', () => {
        clientWs.on('message', (data) => {
          try {
            const msg = JSON.parse(data.toString());
            if (msg.type === 'ping') {
              clientWs.send(JSON.stringify({ type: 'pong' }));
              return;
            }
          } catch {}
          if (upstream.readyState === WebSocket.OPEN) {
            upstream.send(data);
          }
        });

        upstream.on('message', (data) => {
          if (clientWs.readyState === WebSocket.OPEN) {
            clientWs.send(data);
          }
        });
      });

      upstream.on('error', () => socket.destroy());
      upstream.on('close', () => clientWs.close());
      clientWs.on('close', () => upstream.close());
      clientWs.on('error', () => upstream.close());
    });
  });
}
