import { useParams } from 'react-router';
import { NotFoundPage } from '../../app/NotFoundPage';
import { FollowButton, TrailLogs } from '../activity';
import { WeatherWidget } from '../weather';

const TRAIL_ID_PATTERN = /^[1-9]\d*$/;

export function TrailDetailPage() {
  const { trailId } = useParams();
  if (!trailId || !TRAIL_ID_PATTERN.test(trailId)) return <NotFoundPage />;
  const id = Number(trailId);
  return (
    // The key resets the embedded components when the user moves to another trail.
    <article key={id}>
      <h1>Staza #{id}</h1>
      <FollowButton trailId={id} />
      <WeatherWidget trailId={id} />
      <TrailLogs trailId={id} />
    </article>
  );
}
