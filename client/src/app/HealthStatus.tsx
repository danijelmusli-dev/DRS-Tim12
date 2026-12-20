import { useEffect, useState } from 'react';
import { apiClient, type Envelope } from './api';

interface Health {
  db: string;
  redis: string;
}

/** Shows what `GET /api/health` answers, so a broken Engine or database is visible at once. */
export function HealthStatus() {
  const [status, setStatus] = useState('provera…');

  useEffect(() => {
    const controller = new AbortController();
    apiClient
      .get<Envelope<Health>>('/health', { signal: controller.signal, skipAuth: true })
      .then(({ data: body }) => setStatus(`db: ${body.data.db} · redis: ${body.data.redis}`))
      .catch(() => {
        if (!controller.signal.aborted) setStatus('nije dostupan');
      });
    return () => controller.abort();
  }, []);

  return <p aria-live="polite">Server: {status}</p>;
}
