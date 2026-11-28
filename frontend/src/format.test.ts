import { describe, expect, it } from "vitest";
import { errorMessage, isReward, type Transaction } from "./api";
import { formatCoins, formatTimestamp, isAddress, shorten, validateTransfer } from "./format";

const ADDRESS = `aql${"a".repeat(40)}`;
const OTHER = `aql${"b".repeat(40)}`;

describe("format", () => {
  it("recognises Aquila addresses", () => {
    expect(isAddress(ADDRESS)).toBe(true);
    expect(isAddress(` ${ADDRESS} `)).toBe(true);
    expect(isAddress(`aql${"a".repeat(39)}`)).toBe(false);
    expect(isAddress(`AQL${"a".repeat(40)}`)).toBe(false);
  });

  it("shortens long values only", () => {
    expect(shorten(ADDRESS)).toBe("aqlaaaa…aaaaaa");
    expect(shorten("short")).toBe("short");
  });

  it("formats coins and timestamps", () => {
    expect(formatCoins(1234)).toBe("1,234 AQL");
    expect(formatTimestamp(0)).toBe("Genesis");
    expect(formatTimestamp(1_700_000_000_000_000_000)).toContain("2023");
  });
});

describe("validateTransfer", () => {
  it.each([
    ["nobody", "1", "Enter an Aquila address"],
    [ADDRESS, "1", "your own address"],
    [OTHER, "1.5", "whole number"],
    [OTHER, "-3", "whole number"],
    [OTHER, "0", "greater than zero"],
    [OTHER, "101", "at most 100 AQL"],
  ])("rejects %s / %s", (recipient, amount, message) => {
    expect(validateTransfer(recipient, amount, 100, ADDRESS)).toContain(message);
  });

  it("accepts a valid transfer", () => {
    expect(validateTransfer(OTHER, "100", 100, ADDRESS)).toBeNull();
  });
});

describe("api helpers", () => {
  it("reads FastAPI error bodies", () => {
    expect(errorMessage({ detail: "Amount exceeds balance" }, 400)).toBe("Amount exceeds balance");
    expect(errorMessage({ detail: [{ loc: ["body", "amount"], msg: "too small" }] }, 422)).toBe(
      "amount: too small",
    );
    expect(errorMessage(null, 502)).toBe("The node answered with HTTP 502");
  });

  it("tells rewards from transfers", () => {
    const reward: Transaction = { id: "1", input: { address: "aql-mining-reward" }, output: {} };
    expect(isReward(reward)).toBe(true);
    const transfer: Transaction = {
      id: "2",
      input: { address: ADDRESS, amount: 1, timestamp: 1, public_key: "", signature: "" },
      output: {},
    };
    expect(isReward(transfer)).toBe(false);
  });
});
