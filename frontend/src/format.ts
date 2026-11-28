// Display helpers. Kept free of React so they can be unit-tested.

const ADDRESS_PATTERN = /^aql[0-9a-f]{40}$/;

export const TICKER = "AQL";

export function isAddress(value: string): boolean {
  return ADDRESS_PATTERN.test(value.trim());
}

/** Shorten a hash or address to its start and end: `aql5a1f…bfa52b`. */
export function shorten(value: string, head = 7, tail = 6): string {
  if (value.length <= head + tail + 1) return value;
  return `${value.slice(0, head)}…${value.slice(-tail)}`;
}

export function formatCoins(amount: number): string {
  return `${amount.toLocaleString("en-US")} ${TICKER}`;
}

/** Node timestamps are nanoseconds since the Unix epoch. */
export function formatTimestamp(nanoseconds: number): string {
  if (nanoseconds === 0) return "Genesis";
  const date = new Date(nanoseconds / 1_000_000);
  return date.toLocaleString("en-GB", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

/** Validate the send form; returns an error message, or null when the input is fine. */
export function validateTransfer(
  recipient: string,
  amountText: string,
  available: number,
  ownAddress?: string,
): string | null {
  const address = recipient.trim();
  if (!isAddress(address)) return "Enter an Aquila address: aql followed by 40 hex characters.";
  if (address === ownAddress) return "You cannot send coins to your own address.";
  if (!/^\d+$/.test(amountText.trim())) return "Enter a whole number of coins.";
  const amount = Number(amountText);
  if (amount <= 0) return "The amount must be greater than zero.";
  if (amount > available) return `You can send at most ${formatCoins(available)}.`;
  return null;
}
