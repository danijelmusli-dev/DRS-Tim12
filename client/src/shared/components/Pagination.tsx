export interface PaginationProps {
  page: number;
  pages: number;
  onPageChange: (page: number) => void;
}

export function Pagination({ page, pages, onPageChange }: PaginationProps) {
  // A page past the end (e.g. after a delete) still needs a way back.
  if (pages <= 1 && page <= 1) return null;
  return (
    <nav className="pagination" aria-label="Stranice">
      <button
        type="button"
        disabled={page <= 1}
        onClick={() => onPageChange(Math.max(1, Math.min(page - 1, pages)))}
      >
        Prethodna
      </button>
      <span>
        Strana {page} od {pages}
      </span>
      <button type="button" disabled={page >= pages} onClick={() => onPageChange(page + 1)}>
        Sledeća
      </button>
    </nav>
  );
}
