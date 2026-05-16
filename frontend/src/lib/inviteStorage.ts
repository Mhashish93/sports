const KEY = "sports_pending_invite_token";

export function captureInviteFromSearch(search: string): void {
  const params = new URLSearchParams(search);
  const t = params.get("invite");
  if (t?.trim()) sessionStorage.setItem(KEY, t.trim());
}

export function getPendingInviteToken(): string | null {
  return sessionStorage.getItem(KEY);
}

export function clearPendingInviteToken(): void {
  sessionStorage.removeItem(KEY);
}
