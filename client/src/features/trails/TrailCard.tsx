import { Link } from 'react-router';
import { ratingText } from './helpers';
import { imageSrc } from './trailsApi';
import { DIFFICULTY_LABELS, TRAIL_TYPE_LABELS, formatDuration, type TrailSummary } from './types';

/** One row of the trail list. */
export function TrailCard({ trail }: { trail: TrailSummary }) {
  return (
    <article className="trail-card">
      {trail.image_url ? (
        <img src={imageSrc(trail.image_url)} alt="" width={160} height={110} loading="lazy" />
      ) : (
        <div className="trail-card-placeholder" aria-hidden="true" />
      )}
      <div>
        <h2>
          <Link to={`/trails/${trail.id}`}>{trail.name}</Link>
        </h2>
        <p>
          {trail.massif.name} · {TRAIL_TYPE_LABELS[trail.trail_type]} ·{' '}
          {DIFFICULTY_LABELS[trail.difficulty]}
        </p>
        <p>
          {trail.length_km} km · uspon {trail.ascent_m} m · vrh {trail.peak_elevation_m} m ·{' '}
          {formatDuration(trail.duration_min)}
        </p>
        <p>
          Ocena: {ratingText(trail.avg_rating, trail.rating_count)} · Autor:{' '}
          {trail.author.first_name} {trail.author.last_name}
        </p>
      </div>
    </article>
  );
}
