import { Link, isRouteErrorResponse, useRouteError } from 'react-router-dom';
import { AlertOctagon, SearchX } from 'lucide-react';

/** M-10: custom NotFound + route ErrorBoundary (replaces React Router's default error screen). */
export function NotFoundPage() {
  return (
    <div className="min-h-[60vh] flex flex-col items-center justify-center text-center gap-3">
      <SearchX className="w-12 h-12 text-gray-400" />
      <h1 className="text-2xl font-bold text-gray-800">404 — 페이지를 찾을 수 없습니다</h1>
      <p className="text-gray-500">요청한 경로가 존재하지 않습니다.</p>
      <Link to="/" className="mt-2 px-4 py-2 rounded-lg bg-primary-500 text-white text-sm">홈으로</Link>
    </div>
  );
}

export function RouteErrorBoundary() {
  const error = useRouteError();
  let title = '오류가 발생했습니다';
  let detail = '';
  if (isRouteErrorResponse(error)) {
    if (error.status === 404) return <NotFoundPage />;
    title = `${error.status} ${error.statusText}`;
    detail = typeof error.data === 'string' ? error.data : '';
  } else if (error instanceof Error) {
    detail = error.message;
  }
  return (
    <div className="min-h-[60vh] flex flex-col items-center justify-center text-center gap-3">
      <AlertOctagon className="w-12 h-12 text-danger-500" />
      <h1 className="text-2xl font-bold text-gray-800">{title}</h1>
      {detail && <pre className="text-xs text-gray-500 max-w-xl whitespace-pre-wrap">{detail}</pre>}
      <Link to="/" className="mt-2 px-4 py-2 rounded-lg bg-primary-500 text-white text-sm">홈으로</Link>
    </div>
  );
}
