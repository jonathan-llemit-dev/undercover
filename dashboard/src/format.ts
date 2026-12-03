import type { Status } from "./api";

const statusLabels: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
};

export function statusLabel(status: Status): string {
  return statusLabels[status];
}

export function typeLabel(claimType: string): string {
  const words = claimType.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function money(amount: number | null): string {
  if (amount === null) {
    return "—";
  }
  return amount.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
  });
}

export function day(isoDate: string): string {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function time(isoDateTime: string): string {
  return new Date(isoDateTime).toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}
