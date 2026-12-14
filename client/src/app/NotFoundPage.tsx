import { Link } from 'react-router';

export function NotFoundPage() {
  return (
    <section>
      <h1>Stranica nije pronađena</h1>
      <Link to="/">Nazad na staze</Link>
    </section>
  );
}
