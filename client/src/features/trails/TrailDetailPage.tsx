import { useCallback, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { NotFoundPage } from '../../app/NotFoundPage';
import { ErrorMessage, Modal, Spinner } from '../../shared/components';
import { FollowButton, TrailLogs } from '../activity';
import { useAuth } from '../auth/useAuth';
import { WeatherWidget } from '../weather';
import { editPath, ratingText } from './helpers';
import { deleteTrail, getTrail, imageSrc } from './trailsApi';
import {
  DIFFICULTY_LABELS,
  SEASON_LABELS,
  START_TIME_LABELS,
  TAG_LABELS,
  TRAIL_TYPE_LABELS,
  formatDuration,
  type Trail,
} from './types';
import { errorMessage, isNotFound, useLoad } from './useLoad';
import './trails.css';

const TRAIL_ID_PATTERN = /^[1-9]\d*$/;

function DeleteTrail({ trail }: { trail: Trail }) {
  const navigate = useNavigate();
  const [isOpen, setIsOpen] = useState(false);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const confirm = async () => {
    setIsBusy(true);
    setError(null);
    try {
      await deleteTrail(trail.id);
    } catch (failure) {
      setError(errorMessage(failure));
      setIsBusy(false);
      return;
    }
    void navigate('/', { replace: true });
  };

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setIsOpen(true);
        }}
      >
        Obriši stazu
      </button>
      <Modal
        open={isOpen}
        title="Brisanje staze"
        onClose={() => {
          if (!isBusy) setIsOpen(false);
        }}
      >
        <p>
          Staza „{trail.name}“ biće obrisana zajedno sa ocenama, komentarima i beleškama o prelasku.
          To se ne može poništiti.
        </p>
        <ErrorMessage message={error} />
        <button
          type="button"
          disabled={isBusy}
          onClick={() => {
            void confirm();
          }}
        >
          Da, obriši
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => {
            setIsOpen(false);
          }}
        >
          Odustani
        </button>
      </Modal>
    </>
  );
}

function TrailFacts({ trail }: { trail: Trail }) {
  return (
    <dl className="trail-facts">
      <dt>Masiv</dt>
      <dd>{trail.massif.name}</dd>
      <dt>Tip staze</dt>
      <dd>{TRAIL_TYPE_LABELS[trail.trail_type]}</dd>
      <dt>Težina</dt>
      <dd>{DIFFICULTY_LABELS[trail.difficulty]}</dd>
      <dt>Dužina</dt>
      <dd>{trail.length_km} km</dd>
      <dt>Ukupan uspon</dt>
      <dd>{trail.ascent_m} m</dd>
      <dt>Visina vrha</dt>
      <dd>{trail.peak_elevation_m} m</dd>
      <dt>Koordinate vrha</dt>
      <dd>
        {trail.peak_lat}, {trail.peak_lon}
      </dd>
      <dt>Sezona</dt>
      <dd>{SEASON_LABELS[trail.season]}</dd>
      <dt>Početak hoda</dt>
      <dd>{START_TIME_LABELS[trail.start_time_of_day]}</dd>
      <dt>Procenjeno trajanje</dt>
      <dd>{formatDuration(trail.duration_min)}</dd>
      <dt>Preporučena veličina grupe</dt>
      <dd>{trail.group_size}</dd>
      <dt>Ocena</dt>
      <dd>{ratingText(trail.avg_rating, trail.rating_count)}</dd>
      <dt>Autor</dt>
      <dd>
        {trail.author.first_name} {trail.author.last_name}
      </dd>
    </dl>
  );
}

function TrailView({ id }: { id: number }) {
  const { user } = useAuth();
  const load = useCallback((signal: AbortSignal) => getTrail(id, signal), [id]);
  const { data: trail, error, isLoading, reload } = useLoad(`trail:${id}`, load);

  if (isLoading) return <Spinner />;
  if (isNotFound(error)) return <NotFoundPage />;
  if (!trail) return <ErrorMessage message={errorMessage(error)} onRetry={reload} />;

  // The server checks the owner again on every change; this only decides which buttons are shown.
  const isOwner = user?.role === 'author' && user.id === trail.author.id;
  return (
    <>
      <h1>{trail.name}</h1>
      {isOwner && (
        <p className="trail-actions">
          <Link to={editPath(trail.id)}>Izmeni stazu</Link>
          <DeleteTrail trail={trail} />
        </p>
      )}
      <FollowButton trailId={trail.id} />
      {trail.image_url && (
        <img
          className="trail-image"
          src={imageSrc(trail.image_url)}
          alt={`Fotografija staze ${trail.name}`}
        />
      )}
      <TrailFacts trail={trail} />
      {trail.tags.length > 0 && (
        <ul className="trail-tags" aria-label="Oznake">
          {trail.tags.map((tag) => (
            <li key={tag}>{TAG_LABELS[tag]}</li>
          ))}
        </ul>
      )}
      <section aria-labelledby="sections-heading">
        <h2 id="sections-heading">Opis staze po deonicama</h2>
        <ol>
          {trail.sections.map((section) => (
            <li key={section.position} className="multiline">
              {section.description}
            </li>
          ))}
        </ol>
      </section>
      <section aria-labelledby="equipment-heading">
        <h2 id="equipment-heading">Potrebna oprema</h2>
        <p className="multiline">{trail.equipment}</p>
      </section>
      <WeatherWidget trailId={trail.id} />
      <TrailLogs trailId={trail.id} />
    </>
  );
}

export function TrailDetailPage() {
  const { trailId } = useParams();
  if (!trailId || !TRAIL_ID_PATTERN.test(trailId)) return <NotFoundPage />;
  const id = Number(trailId);
  // The key resets the page and the embedded components when the user moves to another trail.
  return (
    <article key={id}>
      <TrailView id={id} />
    </article>
  );
}
