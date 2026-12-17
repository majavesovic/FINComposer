export default function Pagination({ page, pages, total, onChange }) {
  if (!total) return null;
  return (
    <div className="pagination">
      <button type="button" onClick={() => onChange(page - 1)} disabled={page <= 1}>← Prethodna</button>
      <span data-testid="page-info">Strana {page} od {pages} ({total} rezultata)</span>
      <button type="button" onClick={() => onChange(page + 1)} disabled={page >= pages}>Sledeća →</button>
    </div>
  );
}
