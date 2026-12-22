import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect, useRef, useState } from 'react';
import { useFieldArray, useForm } from 'react-hook-form';
import { useLocation, useNavigate } from 'react-router';
import { ErrorMessage, Field, TextField } from '../../shared/components';
import { applyServerErrors } from '../../shared/forms/applyServerErrors';
import {
  createTrail,
  removeTrailImage,
  updateTrail,
  uploadTrailImage,
  imageSrc,
} from './trailsApi';
import {
  DIFFICULTIES,
  DIFFICULTY_LABELS,
  SEASONS,
  SEASON_LABELS,
  START_TIMES,
  START_TIME_LABELS,
  TAGS,
  TAG_LABELS,
  TRAIL_TYPES,
  TRAIL_TYPE_LABELS,
  type Massif,
  type Trail,
} from './types';
import { errorMessage } from './useLoad';
import {
  EMPTY_FORM,
  IMAGE_TYPES,
  MAX_SECTIONS,
  imageProblem,
  toFormValues,
  trailSchema,
  type TrailFormData,
  type TrailFormInput,
} from './validation';
import './trails.css';

const FIELDS = [
  'name',
  'massif_id',
  'trail_type',
  'length_km',
  'ascent_m',
  'peak_elevation_m',
  'peak_lat',
  'peak_lon',
  'season',
  'start_time_of_day',
  'duration_min',
  'difficulty',
  'group_size',
  'equipment',
  'sections',
  'tags',
] as const;

type NumberField =
  | 'length_km'
  | 'ascent_m'
  | 'peak_elevation_m'
  | 'peak_lat'
  | 'peak_lon'
  | 'duration_min'
  | 'group_size';

interface TrailFormProps {
  /** The trail being edited; missing when a new trail is created. */
  trail?: Trail;
  massifs: Massif[];
}

/** Create (REQ-22, REQ-24) and edit (REQ-25) a trail. Fields are checked here and again by the server (REQ-69). */
export function TrailForm({ trail, massifs }: TrailFormProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const flash = (location.state as { notice?: string } | null)?.notice ?? null;
  const [formError, setFormError] = useState<string | null>(flash);
  // The notice is shown once: a reload of the page must not bring it back.
  useEffect(() => {
    if (location.state !== null) void navigate('.', { replace: true, state: null });
  }, [location.state, navigate]);
  const [imageError, setImageError] = useState<string | null>(null);
  const [removeImage, setRemoveImage] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const {
    register,
    handleSubmit,
    setError,
    control,
    formState: { errors, isSubmitting },
  } = useForm<TrailFormInput, unknown, TrailFormData>({
    resolver: zodResolver(trailSchema),
    defaultValues: trail ? toFormValues(trail) : EMPTY_FORM,
  });
  const sections = useFieldArray({ control, name: 'sections' });

  const onSubmit = async (data: TrailFormData) => {
    setFormError(null);
    const file = fileInput.current?.files?.[0];
    const problem = file ? imageProblem(file) : null;
    if (problem) {
      setImageError(problem);
      return;
    }
    let saved: Trail;
    try {
      saved = trail ? await updateTrail(trail.id, data) : await createTrail(data);
    } catch (error) {
      setFormError(applyServerErrors(error, FIELDS, setError));
      return;
    }
    try {
      if (file) await uploadTrailImage(saved.id, file);
      else if (removeImage && trail?.image_url) await removeTrailImage(saved.id);
    } catch (error) {
      const message = `Staza je sačuvana, ali slika nije izmenjena: ${errorMessage(error)}`;
      if (trail) {
        setFormError(message);
      } else {
        // The trail exists now; continue on its edit page so saving again does not create a second one.
        void navigate(`/trails/${saved.id}/edit`, { replace: true, state: { notice: message } });
      }
      return;
    }
    void navigate(`/trails/${saved.id}`);
  };

  const select = <T extends string>(
    name: 'trail_type' | 'season' | 'start_time_of_day' | 'difficulty',
    label: string,
    values: readonly T[],
    labels: Record<T, string>,
  ) => (
    <Field label={label} error={errors[name]?.message}>
      {(controlProps) => (
        <select {...controlProps} {...register(name)}>
          {values.map((value) => (
            <option key={value} value={value}>
              {labels[value]}
            </option>
          ))}
        </select>
      )}
    </Field>
  );

  const number = (name: NumberField, label: string, hint: string) => (
    <TextField
      label={`${label} (${hint})`}
      inputMode="decimal"
      autoComplete="off"
      error={errors[name]?.message}
      {...register(name)}
    />
  );

  return (
    <form
      className="trail-form"
      onSubmit={(event) => void handleSubmit(onSubmit)(event)}
      noValidate
    >
      <ErrorMessage message={formError} />
      <TextField label="Naziv staze" error={errors.name?.message} {...register('name')} />
      <Field label="Masiv" error={errors.massif_id?.message}>
        {(controlProps) => (
          <select {...controlProps} {...register('massif_id')}>
            <option value="">Izaberite masiv</option>
            {massifs.map((massif) => (
              <option key={massif.id} value={String(massif.id)}>
                {massif.name}
              </option>
            ))}
          </select>
        )}
      </Field>
      {select('trail_type', 'Tip staze', TRAIL_TYPES, TRAIL_TYPE_LABELS)}
      {select('difficulty', 'Težina', DIFFICULTIES, DIFFICULTY_LABELS)}
      {number('length_km', 'Dužina', 'km')}
      {number('ascent_m', 'Ukupan uspon', 'm')}
      {number('peak_elevation_m', 'Visina vrha', 'm')}
      <fieldset>
        <legend>Koordinate vrha</legend>
        {number('peak_lat', 'Geografska širina', '−90 do 90')}
        {number('peak_lon', 'Geografska dužina', '−180 do 180')}
      </fieldset>
      {select('season', 'Sezona', SEASONS, SEASON_LABELS)}
      {select('start_time_of_day', 'Doba dana za početak', START_TIMES, START_TIME_LABELS)}
      {number('duration_min', 'Procenjeno trajanje', 'minuta')}
      {number('group_size', 'Preporučena veličina grupe', 'osoba')}
      <Field label="Potrebna oprema" error={errors.equipment?.message}>
        {(controlProps) => <textarea rows={3} {...controlProps} {...register('equipment')} />}
      </Field>

      <fieldset>
        <legend>Opis staze po deonicama</legend>
        <ErrorMessage message={errors.sections?.message ?? errors.sections?.root?.message} />
        {sections.fields.map((section, index) => (
          <div className="section-row" key={section.id}>
            <Field
              label={`Deonica ${index + 1}`}
              error={errors.sections?.[index]?.description?.message}
            >
              {(controlProps) => (
                <textarea
                  rows={2}
                  {...controlProps}
                  {...register(`sections.${index}.description`)}
                />
              )}
            </Field>
            <button
              type="button"
              disabled={sections.fields.length <= 1}
              aria-label={`Ukloni deonicu ${index + 1}`}
              onClick={() => {
                sections.remove(index);
              }}
            >
              Ukloni
            </button>
          </div>
        ))}
        <button
          type="button"
          disabled={sections.fields.length >= MAX_SECTIONS}
          onClick={() => {
            sections.append({ description: '' });
          }}
        >
          Dodaj deonicu
        </button>
      </fieldset>

      <fieldset>
        <legend>Oznake</legend>
        <div className="tag-options">
          {TAGS.map((tag) => (
            <label key={tag}>
              <input type="checkbox" value={tag} {...register('tags')} /> {TAG_LABELS[tag]}
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend>Fotografija staze</legend>
        {trail?.image_url && !removeImage && (
          <img
            className="trail-image"
            src={imageSrc(trail.image_url)}
            alt="Trenutna fotografija staze"
            width={240}
          />
        )}
        <ErrorMessage message={imageError} />
        <label htmlFor="trail-image-input">Izaberite sliku (JPEG, PNG ili WebP, do 5 MB)</label>
        <input
          id="trail-image-input"
          ref={fileInput}
          type="file"
          accept={IMAGE_TYPES.join(',')}
          onChange={(event) => {
            const file = event.target.files?.[0];
            setImageError(file ? imageProblem(file) : null);
          }}
        />
        {trail?.image_url && (
          <label>
            <input
              type="checkbox"
              checked={removeImage}
              onChange={(event) => {
                setRemoveImage(event.target.checked);
              }}
            />{' '}
            Ukloni trenutnu sliku
          </label>
        )}
      </fieldset>

      <button type="submit" disabled={isSubmitting}>
        {trail ? 'Sačuvaj izmene' : 'Objavi stazu'}
      </button>
    </form>
  );
}
