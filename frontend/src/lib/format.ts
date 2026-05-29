import type { NumericValue } from "../types/report";

export function money(value: NumericValue | undefined): string {
  const numeric = toNumber(value);
  if (numeric === null) return "";
  return numeric.toLocaleString(undefined, { style: "currency", currency: "USD" });
}

export function numberValue(value: NumericValue | undefined): string {
  const numeric = toNumber(value);
  if (numeric === null) return "";
  return Number.isInteger(numeric) ? String(numeric) : String(numeric).replace(/0+$/, "").replace(/\.$/, "");
}

export function itemKey(...values: Array<string | null | undefined>): string {
  return values.find((value) => value && value.trim().length > 0) ?? "";
}

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function percent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "";
  return `${Math.round(value * 100)}%`;
}

function toNumber(value: NumericValue | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const numeric = typeof value === "number" ? value : Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}
