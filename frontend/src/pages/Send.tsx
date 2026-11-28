import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Address, Notice } from "../components";
import { formatCoins, validateTransfer } from "../format";
import { usePolling } from "../usePolling";

export function Send() {
  const wallet = usePolling(api.wallet);
  const addresses = usePolling(api.addresses, 15000);
  const [recipient, setRecipient] = useState("");
  const [amount, setAmount] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // A pending transfer spends from its change, so that is what is left to send.
  const available = wallet.data?.pending_balance ?? wallet.data?.balance ?? 0;
  const others = (addresses.data ?? []).filter((address) => address !== wallet.data?.address);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSent(null);
    const problem = validateTransfer(recipient, amount, available, wallet.data?.address);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    try {
      await api.send(recipient.trim(), Number(amount));
      setSent(`${formatCoins(Number(amount))} is on its way. It moves once a block is mined.`);
      setRecipient("");
      setAmount("");
      setError(null);
      await wallet.refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1>Send</h1>
      <form className="card form" onSubmit={(event) => void submit(event)} noValidate>
        <label htmlFor="recipient">Recipient address</label>
        <input
          id="recipient"
          className="mono"
          placeholder="aql…"
          autoComplete="off"
          spellCheck={false}
          value={recipient}
          onChange={(event) => setRecipient(event.target.value)}
        />
        <label htmlFor="amount">Amount</label>
        <input
          id="amount"
          inputMode="numeric"
          placeholder="0"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
        />
        <p className="muted">Available: {formatCoins(available)}</p>
        {error && <Notice kind="error">{error}</Notice>}
        {sent && (
          <Notice kind="success">
            {sent} <Link to="/mempool">See pending transfers</Link>
          </Notice>
        )}
        <button type="submit" className="button" disabled={busy}>
          {busy ? "Sending…" : "Send"}
        </button>
      </form>

      {others.length > 0 && (
        <section>
          <h2>Known addresses</h2>
          <ul className="address-list">
            {others.map((address) => (
              <li key={address}>
                <button type="button" className="link" onClick={() => setRecipient(address)}>
                  <Address value={address} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
