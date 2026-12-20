/** Success envelope of a single resource (conventions §2). */
export interface Envelope<T> {
  data: T;
}

export interface PageMeta {
  page: number;
  per_page: number;
  total: number;
  pages: number;
}

/** Success envelope of a paginated list (conventions §2). */
export interface PaginatedEnvelope<T> {
  data: T[];
  meta: PageMeta;
}

export type FieldErrors = Record<string, string[]>;

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: FieldErrors;
  };
}
