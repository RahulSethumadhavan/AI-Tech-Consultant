"use client";

import * as React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ToastProvider } from "@/components/ui/Toast";
import {
  apiClient,
  clearAuthSession,
  getStoredToken,
  getStoredUser,
} from "@/lib/api";
import type { AuthUser } from "@/lib/types";

export const DEFAULT_LOGIN_EMAIL =
  process.env.NEXT_PUBLIC_DEMO_EMAIL || "admin@aitechconsultant.com";
export const DEFAULT_LOGIN_PASSWORD =
  process.env.NEXT_PUBLIC_DEMO_PASSWORD || "aAGa4rNBUFL1eaE9aIFprg";

interface AuthContextValue {
  user: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  devLogin: () => Promise<void>;
  logout: () => void;
}

const AuthContext = React.createContext<AuthContextValue | null>(null);

export function useAuth() {
  const ctx = React.useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AppProviders");
  return ctx;
}

export function AppProviders({ children }: { children: React.ReactNode }) {
  const [queryClient] = React.useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            retry: false,
          },
        },
      })
  );

  const [user, setUser] = React.useState<AuthUser | null>(null);
  const [token, setToken] = React.useState<string | null>(null);

  React.useEffect(() => {
    setUser(getStoredUser());
    setToken(getStoredToken());
  }, []);

  const login = React.useCallback(async (email: string, password: string) => {
    const res = await apiClient.login(email, password);
    setUser(res.user);
    setToken(res.access_token);
  }, []);

  const devLogin = React.useCallback(async () => {
    try {
      const res = await apiClient.devLogin();
      setUser(res.user);
      setToken(res.access_token);
    } catch {
      const res = await apiClient.login(DEFAULT_LOGIN_EMAIL, DEFAULT_LOGIN_PASSWORD);
      setUser(res.user);
      setToken(res.access_token);
    }
  }, []);

  const logout = React.useCallback(() => {
    clearAuthSession();
    setUser(null);
    setToken(null);
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider
        value={{
          user,
          token,
          isAuthenticated: Boolean(token && user),
          login,
          devLogin,
          logout,
        }}
      >
        <ToastProvider>{children}</ToastProvider>
      </AuthContext.Provider>
    </QueryClientProvider>
  );
}
