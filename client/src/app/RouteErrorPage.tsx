import { ErrorMessage } from '../shared/components';

/** Shown when a page crashes. Never shows error internals to the user. */
export function RouteErrorPage() {
  return <ErrorMessage message="Došlo je do greške. Osvežite stranicu." />;
}
