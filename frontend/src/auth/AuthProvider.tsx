import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import type { AuthMe } from "../api/types";
import { getSupabase, isSupabaseConfigured } from "../lib/supabase";
import { tryRedeemPendingInvite } from "../lib/redeemInvite";
import { fetchAuthMe, invalidateAuthMe, refetchAuthMe as refetchAuthMeRequest } from "../services/authMe";

type AuthContextValue = {
  session: Session | null;
  loading: boolean;
  configured: boolean;
  signOut: () => Promise<void>;
  authMe: AuthMe | null;
  authMeLoading: boolean;
  authMeError: Error | null;
  /** True when there is no token, or /auth/me finished (success or error). */
  authMeReady: boolean;
  refetchAuthMe: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [authMe, setAuthMe] = useState<AuthMe | null>(null);
  const [authMeLoading, setAuthMeLoading] = useState(false);
  const [authMeError, setAuthMeError] = useState<Error | null>(null);

  useEffect(() => {
    if (!isSupabaseConfigured()) {
      setSession(null);
      setLoading(false);
      return;
    }
    const supabase = getSupabase();
    let cancelled = false;
    supabase.auth.getSession().then(({ data: { session: s } }) => {
      if (!cancelled) {
        setSession(s);
        setLoading(false);
      }
    });
    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, s) => {
      setSession(s);
    });
    return () => {
      cancelled = true;
      subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    const token = session?.access_token;
    if (!token) {
      invalidateAuthMe();
      setAuthMe(null);
      setAuthMeLoading(false);
      setAuthMeError(null);
      return;
    }
    let cancelled = false;
    setAuthMeLoading(true);
    setAuthMeError(null);
    void (async () => {
      try {
        await tryRedeemPendingInvite();
        const me = await fetchAuthMe(token);
        if (!cancelled) setAuthMe(me);
      } catch (e) {
        if (!cancelled) {
          setAuthMe(null);
          setAuthMeError(e instanceof Error ? e : new Error(String(e)));
        }
      } finally {
        if (!cancelled) setAuthMeLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [session?.access_token]);

  const signOut = useCallback(async () => {
    invalidateAuthMe();
    if (!isSupabaseConfigured()) return;
    await getSupabase().auth.signOut();
  }, []);

  const refetchAuthMe = useCallback(async () => {
    if (!isSupabaseConfigured()) return;
    const { data } = await getSupabase().auth.getSession();
    const token = data.session?.access_token;
    if (!token) return;
    setAuthMeLoading(true);
    setAuthMeError(null);
    try {
      const me = await refetchAuthMeRequest(token);
      setAuthMe(me);
    } catch (e) {
      setAuthMe(null);
      setAuthMeError(e instanceof Error ? e : new Error(String(e)));
    } finally {
      setAuthMeLoading(false);
    }
  }, []);

  const authMeReady = useMemo(
    () =>
      !session?.access_token ||
      Boolean(authMeError) ||
      (!authMeLoading && authMe !== null),
    [session?.access_token, authMeError, authMeLoading, authMe],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      loading,
      configured: isSupabaseConfigured(),
      signOut,
      authMe,
      authMeLoading,
      authMeError,
      authMeReady,
      refetchAuthMe,
    }),
    [session, loading, signOut, authMe, authMeLoading, authMeError, authMeReady, refetchAuthMe],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
