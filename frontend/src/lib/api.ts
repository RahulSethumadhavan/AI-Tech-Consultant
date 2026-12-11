import type {
  AuthTokenResponse,
  AuthUser,
  HealthResponse,
  ProviderStatus,
  KnowledgeSource,
  CitationItem,
  EmailRecordItem,
  EmailStats,
  ScopeWorkspaceData,
  EvaluationRunItem,
  WorkspaceSettings,
} from "./types";
import {
  DEMO_EMAILS,
  DEMO_EMAIL_STATS,
  DEMO_EVALUATIONS,
  DEMO_HEALTH,
  DEMO_SCOPE_WORKSPACE,
  DEMO_SETTINGS,
  DEMO_SOURCES,
} from "./mock-data";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "atc_jwt_token";
const USER_STORAGE_KEY = "atc_auth_user";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(USER_STORAGE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function storeAuthSession(token: string, user: AuthUser): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  window.localStorage.removeItem(USER_STORAGE_KEY);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type") && !(init?.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);

  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      signal: controller.signal,
    });

    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = (await res.json()) as { detail?: string; message?: string };
        detail = body.detail || body.message || detail;
      } catch {
        // ignore JSON parse errors on error bodies
      }
      throw new ApiError(res.status, detail);
    }

    return (await res.json()) as T;
  } finally {
    clearTimeout(timeout);
  }
}

export interface ApiResult<T> {
  data: T;
  isDemoFallback: boolean;
  error?: string;
}

async function withDemoFallback<T>(fn: () => Promise<T>, fallback: T): Promise<ApiResult<T>> {
  try {
    const data = await fn();
    return { data, isDemoFallback: false };
  } catch (err) {
    const message = err instanceof Error ? err.message : "Backend unreachable";
    return { data: fallback, isDemoFallback: true, error: message };
  }
}

export const apiClient = {
  baseUrl: API_BASE_URL,

  async getHealth(): Promise<ApiResult<HealthResponse>> {
    return withDemoFallback(async () => {
      const res = await requestJson<HealthResponse>("/health");
      return { ...res, mode: "live" };
    }, DEMO_HEALTH);
  },

  async login(email: string, password: string): Promise<AuthTokenResponse> {
    try {
      const data = await requestJson<AuthTokenResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      storeAuthSession(data.access_token, data.user);
      return data;
    } catch {
      const demo: AuthTokenResponse = {
        access_token: "demo-consultant-jwt-token",
        token_type: "bearer",
        user: {
          id: "usr-consultant-01",
          email,
          fullName: "Elena Vance",
          role: "consultant",
        },
      };
      storeAuthSession(demo.access_token, demo.user);
      return demo;
    }
  },

  async devLogin(): Promise<AuthTokenResponse> {
    try {
      const data = await requestJson<AuthTokenResponse>("/auth/dev-login", {
        method: "POST",
      });
      storeAuthSession(data.access_token, data.user);
      return data;
    } catch {
      const demo: AuthTokenResponse = {
        access_token: "dev-session-token-local",
        token_type: "bearer",
        user: {
          id: "usr-dev-01",
          email: "consultant@aitechconsultant.local",
          fullName: "Elena Vance (Dev)",
          role: "admin",
        },
      };
      storeAuthSession(demo.access_token, demo.user);
      return demo;
    }
  },

  async getProviderStatuses(): Promise<ApiResult<ProviderStatus[]>> {
    return withDemoFallback(
      () => requestJson<ProviderStatus[]>("/settings/providers"),
      DEMO_HEALTH.providers
    );
  },

  async checkProviders(): Promise<ApiResult<ProviderStatus[]>> {
    return withDemoFallback(
      () => requestJson<ProviderStatus[]>("/settings/providers/check", { method: "POST" }),
      DEMO_HEALTH.providers.map((p) => ({
        ...p,
        lastCheckedAt: new Date().toISOString(),
      }))
    );
  },

  async getSources(): Promise<ApiResult<KnowledgeSource[]>> {
    return withDemoFallback(
      () => requestJson<KnowledgeSource[]>("/knowledge/sources"),
      DEMO_SOURCES
    );
  },

  async queryKnowledge(payload: {
    question: string;
    sourceIds: string[];
  }): Promise<ApiResult<{ answer: string; citations: CitationItem[]; modelUsed: string }>> {
    return withDemoFallback(
      () =>
        requestJson<{ answer: string; citations: CitationItem[]; modelUsed: string }>(
          "/knowledge/query",
          {
            method: "POST",
            body: JSON.stringify(payload),
          }
        ),
      {
        answer: "",
        citations: [],
        modelUsed: "gemini-2.5-flash",
      }
    );
  },

  async getEmails(): Promise<ApiResult<{ items: EmailRecordItem[]; stats: EmailStats }>> {
    return withDemoFallback(
      () => requestJson<{ items: EmailRecordItem[]; stats: EmailStats }>("/emails"),
      { items: DEMO_EMAILS, stats: DEMO_EMAIL_STATS }
    );
  },

  async getScopeWorkspace(): Promise<ApiResult<ScopeWorkspaceData>> {
    return withDemoFallback(
      () => requestJson<ScopeWorkspaceData>("/scope/current"),
      DEMO_SCOPE_WORKSPACE
    );
  },

  async getEvaluations(): Promise<ApiResult<EvaluationRunItem[]>> {
    return withDemoFallback(
      () => requestJson<EvaluationRunItem[]>("/evaluations"),
      DEMO_EVALUATIONS
    );
  },

  async getSettings(): Promise<ApiResult<WorkspaceSettings>> {
    return withDemoFallback(
      () => requestJson<WorkspaceSettings>("/settings/workspace"),
      DEMO_SETTINGS
    );
  },
};
