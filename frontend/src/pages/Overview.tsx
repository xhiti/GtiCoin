import { Link } from "react-router-dom";
import { api } from "../api";
import { Address, BlockCard, Notice } from "../components";
import { formatCoins } from "../format";
import { usePolling } from "../usePolling";

export function Overview() {
  const wallet = usePolling(api.wallet);
  const status = usePolling(api.status);
  const latest = usePolling(() => api.blocks(0, 3));
  const error = wallet.error ?? status.error ?? latest.error;

  return (
    <>
      {error && <Notice kind="error">{error}</Notice>}
      <section className="card hero">
        <p className="label">Balance</p>
        <p className="balance">{wallet.data ? formatCoins(wallet.data.balance) : "—"}</p>
        {wallet.data?.pending_balance != null && (
          <p className="muted">{formatCoins(wallet.data.pending_balance)} after your pending transfer is mined</p>
        )}
        {wallet.data && (
          <p className="muted">
            Address <Address value={wallet.data.address} />{" "}
            <button
              type="button"
              className="link"
              onClick={() => void navigator.clipboard?.writeText(wallet.data!.address)}
            >
              Copy
            </button>
          </p>
        )}
        <div className="actions">
          <Link className="button" to="/send">
            Send
          </Link>
          <Link className="button button-secondary" to="/mempool">
            Mine pending transfers
          </Link>
        </div>
      </section>

      <section className="stats" aria-label="Network">
        <div className="card stat">
          <p className="label">Block height</p>
          <p className="stat-value">{status.data?.height.toLocaleString("en-US") ?? "—"}</p>
        </div>
        <div className="card stat">
          <p className="label">Difficulty</p>
          <p className="stat-value">{status.data ? `${status.data.difficulty} bits` : "—"}</p>
        </div>
        <div className="card stat">
          <p className="label">Pending transfers</p>
          <p className="stat-value">{status.data?.mempool_size ?? "—"}</p>
        </div>
        <div className="card stat">
          <p className="label">Peers</p>
          <p className="stat-value">{status.data?.peers.length ?? "—"}</p>
        </div>
      </section>

      <section>
        <div className="section-head">
          <h2>Latest blocks</h2>
          <Link to="/explorer">View all</Link>
        </div>
        {latest.data?.blocks.map((block) => (
          <BlockCard key={block.hash} block={block} own={wallet.data?.address} />
        ))}
      </section>
    </>
  );
}
