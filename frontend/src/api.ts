// Typed client for the node's /api endpoints.

export const API_URL: string =
  (import.meta.env.VITE_API_URL as string | undefined) ?? "http://127.0.0.1:5000";

export type Output = Record<string, number>;

export interface TransferInput {
  timestamp: number;
  amount: number;
  address: string;
  public_key: string;
  signature: string;
}

export interface RewardInput {
  address: string;
}

export interface Transaction {
  id: string;
  input: TransferInput | RewardInput;
  output: Output;
}

export interface Block {
  height: number;
  timestamp: number;
  last_hash: string;
  data: Transaction[];
  difficulty: number;
  nonce: number;
  hash: string;
}

export interface Status {
  ticker: string;
  height: number;
  tip_hash: string;
  difficulty: number;
  total_work: string;
  mempool_size: number;
  peers: string[];
  address: string;
  mining_reward: number;
  target_block_time_ms: number;
}

export interface WalletInfo {
  address: string;
  balance: number;
  pending_balance: number | null;
}

export interface BlockPage {
  total: number;
  blocks: Block[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function isReward(transaction: Transaction): boolean {
  return !("signature" in transaction.input);
}

/** Turn an error body from FastAPI into one readable sentence. */
export function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { loc?: unknown[]; msg?: string };
      const field = first.loc?.at(-1);
      return field ? `${String(field)}: ${first.msg ?? "invalid"}` : (first.msg ?? "Invalid request");
    }
  }
  return `The node answered with HTTP ${status}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(`Cannot reach the node at ${API_URL}. Is it running?`, 0);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(body, response.status), response.status);
  return body as T;
}

export const api = {
  status: () => request<Status>("/api/status"),
  wallet: () => request<WalletInfo>("/api/wallet"),
  blocks: (offset: number, limit: number) =>
    request<BlockPage>(`/api/blocks?offset=${offset}&limit=${limit}`),
  addresses: () => request<string[]>("/api/addresses"),
  pending: () => request<Transaction[]>("/api/transactions/pending"),
  send: (recipient: string, amount: number) =>
    request<Transaction>("/api/transactions", {
      method: "POST",
      body: JSON.stringify({ recipient, amount }),
    }),
  mine: () => request<Block>("/api/mine", { method: "POST" }),
};
