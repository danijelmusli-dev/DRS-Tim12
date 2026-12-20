export function Spinner({ label = 'Učitavanje…' }: { label?: string }) {
  return <p role="status">{label}</p>;
}
