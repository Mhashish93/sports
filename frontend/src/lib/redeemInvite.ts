import { apiJson } from "../api/client";
import type { AuthMe } from "../api/types";
import { clearPendingInviteToken, getPendingInviteToken } from "./inviteStorage";

/** Redeem invite after Supabase session exists. Safe to call multiple times. */
export async function tryRedeemPendingInvite(): Promise<AuthMe | null> {
  const token = getPendingInviteToken();
  if (!token) return null;
  try {
    const me = await apiJson<AuthMe>("/api/v1/invites/redeem", {
      method: "POST",
      body: JSON.stringify({ token }),
    });
    clearPendingInviteToken();
    return me;
  } catch {
    return null;
  }
}
