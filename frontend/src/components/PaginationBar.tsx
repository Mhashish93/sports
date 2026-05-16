type Props = {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
};

export function PaginationBar({ page, pageSize, total, onPageChange }: Props) {
  const totalPages = total === 0 ? 1 : Math.ceil(total / pageSize);
  return (
    <div className="row gap" style={{ alignItems: "center", marginTop: "0.75rem" }}>
      <button type="button" className="btn small ghost" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
        Previous
      </button>
      <span className="muted">
        Page {page} of {totalPages} ({total} total)
      </span>
      <button
        type="button"
        className="btn small ghost"
        disabled={page >= totalPages}
        onClick={() => onPageChange(page + 1)}
      >
        Next
      </button>
    </div>
  );
}
