import { Fragment } from 'react';
import { Link, Outlet } from 'react-router';
import { navigation } from './routes';

export function Layout() {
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
    </>
  );
}
