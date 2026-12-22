import { useCallback } from 'react';
import { useParams } from 'react-router';
import { NotFoundPage } from '../../app/NotFoundPage';
import { ErrorMessage, Spinner } from '../../shared/components';
import { useAuth } from '../auth/useAuth';
import { TrailForm } from './TrailForm';
import { getTrail, listMassifs } from './trailsApi';
import { errorMessage, isNotFound, useLoad } from './useLoad';

const TRAIL_ID_PATTERN = /^[1-9]\d*$/;

/** `/trails/new`: only authors reach it (REQ-22). */
export function NewTrailPage() {
  const massifs = useLoad('massifs', listMassifs);
  if (massifs.isLoading) return <Spinner />;
  if (!massifs.data)
    return <ErrorMessage message={errorMessage(massifs.error)} onRetry={massifs.reload} />;
  return (
    <section>
      <h1>Nova staza</h1>
      <TrailForm massifs={massifs.data} />
    </section>
  );
}

function EditTrail({ id }: { id: number }) {
  const { user } = useAuth();
  const loadTrail = useCallback((signal: AbortSignal) => getTrail(id, signal), [id]);
  const trail = useLoad(`trail:${id}`, loadTrail);
  const massifs = useLoad('massifs', listMassifs);

  if (trail.isLoading || massifs.isLoading) return <Spinner />;
  if (isNotFound(trail.error)) return <NotFoundPage />;
  if (!trail.data || !massifs.data) {
    const failed = trail.data ? massifs : trail;
    return <ErrorMessage message={errorMessage(failed.error)} onRetry={failed.reload} />;
  }
  // The server checks the owner again on the change itself (REQ-25).
  if (user?.id !== trail.data.author.id) {
    return (
      <p role="alert" className="error-message">
        Samo autor staze može da je menja.
      </p>
    );
  }
  return (
    <section>
      <h1>Izmena staze</h1>
      <TrailForm trail={trail.data} massifs={massifs.data} />
    </section>
  );
}

/** `/trails/:trailId/edit` (REQ-25). */
export function EditTrailPage() {
  const { trailId } = useParams();
  if (!trailId || !TRAIL_ID_PATTERN.test(trailId)) return <NotFoundPage />;
  const id = Number(trailId);
  return <EditTrail key={id} id={id} />;
}
