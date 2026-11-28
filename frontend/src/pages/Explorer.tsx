import { useState } from "react";
import { api } from "../api";
import { BlockCard, Notice } from "../components";
import { usePolling } from "../usePolling";

const PAGE_SIZE = 5;

export function Explorer() {
  const [page, setPage] = useState(0);
  const blocks = usePolling(() => api.blocks(page * PAGE_SIZE, PAGE_SIZE));
  const wallet = usePolling(api.wallet, 15000);
  const pages = Math.max(1, Math.ceil((blocks.data?.total ?? 0) / PAGE_SIZE));

  const go = (next: number) => {
    setPage(next);
    void blocks.refresh();
  };

  return (
    <>
      <div className="section-head">
        <h1>Explorer</h1>
        <p className="muted">{blocks.data ? `${blocks.data.total.toLocaleString("en-US")} blocks` : ""}</p>
      </div>
      {blocks.error && <Notice kind="error">{blocks.error}</Notice>}
      {blocks.data?.blocks.map((block) => (
        <BlockCard key={block.hash} block={block} own={wallet.data?.address} />
      ))}
      <nav className="pager" aria-label="Pages">
        <button type="button" className="button button-secondary" disabled={page === 0} onClick={() => go(page - 1)}>
          Newer
        </button>
        <span className="muted">
          Page {page + 1} of {pages}
        </span>
        <button
          type="button"
          className="button button-secondary"
          disabled={page + 1 >= pages}
          onClick={() => go(page + 1)}
        >
          Older
        </button>
      </nav>
    </>
  );
}
