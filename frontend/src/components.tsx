import { useState } from "react";
import { type Block, type Transaction, isReward } from "./api";
import { formatCoins, formatTimestamp, shorten } from "./format";

export function Address({ value, own }: { value: string; own?: string }) {
  return (
    <span className="mono" title={value}>
      {shorten(value)}
      {own === value && <span className="tag">you</span>}
    </span>
  );
}

export function Notice({ kind, children }: { kind: "error" | "success"; children: React.ReactNode }) {
  return (
    <p className={`notice notice-${kind}`} role={kind === "error" ? "alert" : "status"}>
      {children}
    </p>
  );
}

export function TransactionRow({ transaction, own }: { transaction: Transaction; own?: string }) {
  const reward = isReward(transaction);
  const sender = reward ? null : transaction.input.address;
  const payments = Object.entries(transaction.output).filter(([address]) => address !== sender);
  const change = sender ? transaction.output[sender] : undefined;

  return (
    <div className="tx">
      <div className="tx-head">
        <span className={`tag ${reward ? "tag-reward" : ""}`}>{reward ? "Mining reward" : "Transfer"}</span>
        <span className="mono muted" title={transaction.id}>
          {shorten(transaction.id, 8, 4)}
        </span>
      </div>
      {sender && (
        <div className="tx-line">
          <span className="muted">From</span> <Address value={sender} own={own} />
        </div>
      )}
      {payments.map(([address, amount]) => (
        <div className="tx-line" key={address}>
          <span className="muted">To</span> <Address value={address} own={own} />
          <span className="amount">{formatCoins(amount)}</span>
        </div>
      ))}
      {change !== undefined && (
        <div className="tx-line muted">
          <span>Change</span>
          <span className="amount">{formatCoins(change)}</span>
        </div>
      )}
    </div>
  );
}

export function BlockCard({ block, own }: { block: Block; own?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <article className="card block">
      <header className="block-head">
        <div>
          <h3>Block #{block.height}</h3>
          <p className="muted">{formatTimestamp(block.timestamp)}</p>
        </div>
        <dl className="facts">
          <div>
            <dt>Hash</dt>
            <dd className="mono" title={block.hash}>
              {shorten(block.hash, 10, 6)}
            </dd>
          </div>
          <div>
            <dt>Difficulty</dt>
            <dd>{block.difficulty} bits</dd>
          </div>
          <div>
            <dt>Nonce</dt>
            <dd>{block.nonce.toLocaleString("en-US")}</dd>
          </div>
          <div>
            <dt>Transactions</dt>
            <dd>{block.data.length}</dd>
          </div>
        </dl>
      </header>
      {block.data.length > 0 && (
        <button type="button" className="link" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? "Hide transactions" : "Show transactions"}
        </button>
      )}
      {open && block.data.map((tx) => <TransactionRow key={tx.id} transaction={tx} own={own} />)}
    </article>
  );
}
