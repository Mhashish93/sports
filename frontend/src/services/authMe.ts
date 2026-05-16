import { apiJson } from "../api/client";
import type { AuthMe } from "../api/types";

let lastToken: string | null = null;
let cached: AuthMe | null = null;
let inFlight: Promise<AuthMe> | null = null;

export function invalidateAuthMe(): void {
  lastToken = null;
  cached = null;
  inFlight = null;
}

/** One in-flight request per access token; successful responses are cached until token changes. */
export function fetchAuthMe(accessToken: string): Promise<AuthMe> {
  if (lastToken !== accessToken) {
    lastToken = accessToken;
    cached = null;
    inFlight = null;
  }
  if (cached) return Promise.resolve(cached);
  if (inFlight) return inFlight;
  inFlight = apiJson<AuthMe>("/api/v1/auth/me")
    .then((me) => {
      cached = me;
      return me;
    })
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}

/** Clear cache for this token and fetch again (e.g. after invite redeem). */
export function refetchAuthMe(accessToken: string): Promise<AuthMe> {
  if (lastToken === accessToken) {
    cached = null;
    inFlight = null;
  }
  return fetchAuthMe(accessToken);
}
