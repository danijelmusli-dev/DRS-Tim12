import { Fragment } from 'react';
import { Link, Outlet } from 'react-router';
import { HealthStatus } from './HealthStatus';
import { navigation } from './routes';
import { useLoginRedirect } from './useLoginRedirect';

export function Layout() {
  useLoginRedirect();
  return (
    <>
      <header className="app-header">
        <Link to="/" className="app-brand">
          Planinarske staze
        </Link>
        <nav className="app-nav" aria-label="Glavna navigacija">
          {navigation.map((entry) => (
            <Fragment key={entry.id}>{entry.element}</Fragment>
          ))}
        </nav>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
      <footer className="app-footer">
        <HealthStatus />
      </footer>
    </>
  );
}
