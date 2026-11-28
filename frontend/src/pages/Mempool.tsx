import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Notice, TransactionRow } from "../components";
import { formatCoins } from "../format";
import { usePolling } from "../usePolling";

export function Mempool() {
  const pending = usePolling(api.pending);
  const wallet = usePolling(api.wallet, 15000);
  const status = usePolling(api.status, 15000);
  const [error, setError] = useState<string | null>(null);
  const [mining, setMining] = useState(false);
  const navigate = useNavigate();

  const mine = async () => {
    setMining(true);
    setError(null);
    try {
      await api.mine();
      navigate("/explorer");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setMining(false);
    }
  };

  const transactions = pending.data ?? [];
  return (
    <>
      <div className="section-head">
        <h1>Pending transfers</h1>
        <button type="button" className="button" disabled={mining} onClick={() => void mine()}>
          {mining ? "Mining…" : "Mine a block"}
        </button>
      </div>
      <p className="muted">
        Mining records these transfers in a new block and pays this node{" "}
        {status.data ? formatCoins(status.data.mining_reward) : "the reward"}.
      </p>
      {(error ?? pending.error) && <Notice kind="error">{error ?? pending.error}</Notice>}
      {transactions.length === 0 && !pending.loading && (
        <div className="card empty">No pending transfers. You can still mine a block to earn the reward.</div>
      )}
      {transactions.map((transaction) => (
        <div className="card" key={transaction.id}>
          <TransactionRow transaction={transaction} own={wallet.data?.address} />
        </div>
      ))}
    </>
  );
}
