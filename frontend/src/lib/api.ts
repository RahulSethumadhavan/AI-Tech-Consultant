import type {
  AuthTokenResponse,
  AuthUser,
  ChatMessage,
  ChatThread,
  CitationItem,
  CollectionItem,
  DashboardSummaryData,
  DocumentPageData,
  EmailRecordItem,
  EmailStats,
  EscalationItem,
  EvaluationRunItem,
  HealthResponse,
  IngestionStatusSummary,
  KnowledgeSource,
  OrganizationItem,
  ProviderStatus,
  ScopeProjectSummary,
  ScopeShareLinkItem,
  ScopeWorkspaceData,
  SharedProposalData,
  SourceFileType,
  SourceIndexStatus,
  WorkspaceSettings,
} from "./types";
import {
  DEMO_EMAILS,
  DEMO_EMAIL_STATS,
  DEMO_EVALUATIONS,
  DEMO_HEALTH,
  DEMO_RECENT_ACTIVITY,
  DEMO_SCOPE_WORKSPACE,
  DEMO_SETTINGS,
  DEMO_SOURCES,
  DEMO_TELEMETRY_SERIES,
} from "./mock-data";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "atc_jwt_token";
const USER_STORAGE_KEY = "atc_auth_user";
const ORG_STORAGE_KEY = "atc_organization_id";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

export class OfflineError extends Error {
  constructor(message = "Backend unreachable") {
    super(message);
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

export function getStoredOrganizationId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ORG_STORAGE_KEY);
}

export function setStoredOrganizationId(orgId: string | null): void {
  if (typeof window === "undefined") return;
  if (orgId) {
    window.localStorage.setItem(ORG_STORAGE_KEY, orgId);
  } else {
    window.localStorage.removeItem(ORG_STORAGE_KEY);
  }
}

async function rawFetch(path: string, init?: RequestInit, timeoutMs = 12000): Promise<Response> {
  const token = getStoredToken();
  const orgId = getStoredOrganizationId();
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type") && !(init?.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (orgId && !headers.has("X-Organization-Id")) {
    headers.set("X-Organization-Id", orgId);
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);

  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      signal: controller.signal,
    });
  } catch (err) {
    throw new OfflineError(err instanceof Error ? err.message : "Network error");
  } finally {
    clearTimeout(timeout);
  }
}

async function requestJson<T>(path: string, init?: RequestInit, timeoutMs = 12000): Promise<T> {
  const res = await rawFetch(path, init, timeoutMs);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as {
        detail?: string;
        message?: string;
        error?: { message?: string };
      };
      detail = body.error?.message || body.detail || body.message || detail;
    } catch {
      // ignore non-JSON error payloads
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export interface ApiResult<T> {
  data: T;
  isOffline: boolean;
  error?: string;
}

async function withOfflineFallback<T>(fn: () => Promise<T>, fallback: T): Promise<ApiResult<T>> {
  try {
    const data = await fn();
    return { data, isOffline: false };
  } catch (err) {
    if (err instanceof OfflineError) {
      return { data: fallback, isOffline: true, error: err.message };
    }
    throw err;
  }
}

// --- Payload Mappers from FastAPI snake_case to UI contracts ---

interface BackendProviderEntry {
  provider: string;
  configured: boolean;
  model: string;
  healthy?: boolean | null;
  latency_ms?: number | null;
  error_category?: string | null;
  message?: string | null;
}

function mapProviderEntry(entry: BackendProviderEntry): ProviderStatus {
  const name = entry.provider === "groq" ? "groq" : "gemini";
  return {
    provider: name,
    label: name === "gemini" ? "Primary Advisory Engine" : "Fast Triage & Drafting Engine",
    model: name === "gemini" ? "Deep Reasoning" : "Low-Latency Triage",
    configured: Boolean(entry.configured),
    healthy: entry.healthy ?? Boolean(entry.configured),
    latencyMs: entry.latency_ms ?? null,
    lastCheckedAt: new Date().toISOString(),
    errorCategory: entry.error_category ?? null,
    errorMessage: entry.message ?? null,
  };
}

function mapFileType(sourceType: string): SourceFileType {
  const low = (sourceType || "").toLowerCase();
  if (low === "pdf" || low === "docx" || low === "url" || low === "csv" || low === "txt") {
    return low;
  }
  if (low === "sitemap" || low === "sitemap_article") return "url";
  if (low === "image" || low === "png" || low === "jpg" || low === "jpeg") return "image";
  return "txt";
}

function mapSourceStatus(status: string): SourceIndexStatus {
  const low = (status || "").toLowerCase();
  if (low === "ready" || low === "indexed" || low === "completed" || low === "success") return "indexed";
  if (low === "failed" || low === "error") return "failed";
  return "processing";
}

interface BackendSourceRead {
  id: string;
  collection_id: string;
  title: string;
  source_type: string;
  original_filename?: string | null;
  source_url?: string | null;
  file_size_bytes?: number | null;
  status: string;
  page_count: number;
  chunk_count: number;
  updated_at: string;
}

function mapSourceRead(
  raw: BackendSourceRead,
  collectionMap: Map<string, string>
): KnowledgeSource {
  const kb = raw.file_size_bytes ? Math.max(1, Math.round(raw.file_size_bytes / 1024)) : 0;
  const sizeLabel = kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB` : kb > 0 ? `${kb} KB` : "—";
  return {
    id: raw.id,
    collectionId: raw.collection_id,
    title: raw.title,
    fileType: mapFileType(raw.source_type),
    status: mapSourceStatus(raw.status),
    chunksCount: raw.chunk_count ?? 0,
    pagesCount: raw.page_count ?? 0,
    sizeLabel,
    collectionName: collectionMap.get(raw.collection_id) || "Default Collection",
    sourceUrl: raw.source_url ?? undefined,
    originalFilename: raw.original_filename ?? null,
    updatedAt: raw.updated_at,
    pages: [],
  };
}

function mapUrgency(raw: string): EmailRecordItem["urgency"] {
  const low = (raw || "").toLowerCase();
  if (low === "critical") return "Critical";
  if (low === "high") return "High";
  if (low === "medium") return "Medium";
  return "Low";
}

function mapRisk(raw: string): EmailRecordItem["risk"] {
  const low = (raw || "").toLowerCase();
  if (low === "high" || low === "elevated" || low === "critical") return "Elevated";
  if (low === "medium" || low === "moderate") return "Moderate";
  return "Low";
}

function mapDraftStatus(draftStatus?: string, emailStatus?: string): EmailRecordItem["draftStatus"] {
  const ds = (draftStatus || "").toLowerCase();
  const es = (emailStatus || "").toLowerCase();
  if (es === "escalated" || ds === "escalated") return "Escalated";
  if (ds === "approved" || ds === "human-approved" || es === "approved") return "Human-Approved";
  if (ds === "rejected" || es === "rejected") return "Rejected";
  return "AI-Generated Draft";
}

interface BackendEmailBundle {
  email: {
    id: string;
    intake_source?: string;
    sender_name?: string | null;
    sender_email: string;
    subject: string;
    received_at?: string | null;
    created_at: string;
    raw_body: string;
    status: string;
  };
  classification?: {
    category: string;
    urgency: string;
    sentiment: string;
    risk_level: string;
    confidence: number;
    provider_used: string;
    model_used: string;
  } | null;
  draft?: {
    id: string;
    subject: string;
    body: string;
    draft_status: string;
    citations_json?: Array<{
      citation_number?: number;
      source_id?: string;
      source_title?: string;
      source_url?: string | null;
      page_number?: number;
      chunk_id?: string;
      score?: number;
      quoted_text?: string;
    }>;
    provider_used?: string;
    model_used?: string;
  } | null;
  validation?: {
    warnings?: string[];
  } | null;
}

function mapEmailBundle(bundle: BackendEmailBundle): EmailRecordItem {
  const cls = bundle.classification;
  const draft = bundle.draft;
  const rawCitations = draft?.citations_json ?? [];
  const citations: CitationItem[] = rawCitations.map((c, idx) => ({
    index: c.citation_number ?? idx + 1,
    sourceId: String(c.source_id ?? ""),
    sourceTitle: c.source_title || "Knowledge Source",
    sourceUrl: c.source_url ?? undefined,
    pageNumber: c.page_number ?? 1,
    chunkId: String(c.chunk_id ?? `cit-${idx}`),
    score: Number(c.score ?? 0.85),
    excerpt: c.quoted_text || "",
  }));

  return {
    id: bundle.email.id,
    intakeSource: bundle.email.intake_source || "manual",
    senderName: bundle.email.sender_name || bundle.email.sender_email.split("@")[0],
    senderEmail: bundle.email.sender_email,
    subject: bundle.email.subject,
    receivedAt: bundle.email.received_at || bundle.email.created_at,
    rawBody: bundle.email.raw_body,
    category: cls?.category || "Other",
    urgency: mapUrgency(cls?.urgency || "low"),
    sentiment: cls?.sentiment ? cls.sentiment[0].toUpperCase() + cls.sentiment.slice(1) : "Neutral",
    risk: mapRisk(cls?.risk_level || "low"),
    confidence: Number(cls?.confidence ?? 0.85),
    providerUsed: "Triage Engine",
    draftId: draft?.id,
    draftStatus: mapDraftStatus(draft?.draft_status, bundle.email.status),
    draftSubject: draft?.subject || `Re: ${bundle.email.subject}`,
    draftBody: draft?.body || "",
    citations,
    validationWarnings: bundle.validation?.warnings ?? [],
  };
}

function mapUser(raw: { id: string; email: string; full_name?: string; fullName?: string; role: string }): AuthUser {
  return {
    id: raw.id,
    email: raw.email,
    fullName: raw.full_name || raw.fullName || raw.email,
    role: raw.role,
  };
}

const OFFLINE_DASHBOARD_SUMMARY: DashboardSummaryData = {
  totalSources: DEMO_SOURCES.length,
  totalChunks: DEMO_SOURCES.reduce((acc, s) => acc + s.chunksCount, 0),
  ingestionJobs: DEMO_SOURCES.length,
  successfulIngestions: DEMO_SOURCES.filter((s) => s.status === "indexed").length,
  failedIngestions: 0,
  knowledgeQueries: 384,
  emailDrafts: DEMO_EMAIL_STATS.totalProcessed,
  emailApprovals: DEMO_EMAIL_STATS.approvedCount,
  pendingEmailReviews: DEMO_EMAIL_STATS.pendingReview,
  meetingsAnalyzed: 4,
  projectsCount: 2,
  scopeChanges: 3,
  telemetrySeries: DEMO_TELEMETRY_SERIES,
  recentActivity: DEMO_RECENT_ACTIVITY,
  providers: DEMO_HEALTH.providers,
};

export const apiClient = {
  baseUrl: API_BASE_URL,

  async getHealth(): Promise<ApiResult<HealthResponse>> {
    return withOfflineFallback(async () => {
      const res = await requestJson<{
        status: string;
        database: { connected?: boolean; pgvector_installed?: boolean };
        providers: Record<string, BackendProviderEntry>;
      }>("/health", undefined, 4000);

      const providers = Object.values(res.providers || {}).map(mapProviderEntry);
      return {
        status: res.status === "ok" ? "ok" : "degraded",
        database: res.database?.connected ? "connected" : "disconnected",
        pgvector: Boolean(res.database?.pgvector_installed),
        providers,
        mode: "live",
      };
    }, DEMO_HEALTH);
  },

  async login(email: string, password: string): Promise<AuthTokenResponse> {
    try {
      const res = await requestJson<{
        access_token: string;
        token_type: string;
        expires_in_minutes?: number;
        user: { id: string; email: string; full_name: string; role: string };
      }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      const user = mapUser(res.user);
      storeAuthSession(res.access_token, user);
      return {
        access_token: res.access_token,
        token_type: res.token_type,
        expires_in_minutes: res.expires_in_minutes,
        user,
      };
    } catch (err) {
      if (err instanceof OfflineError) {
        const demo: AuthTokenResponse = {
          access_token: "offline-demo-jwt-token",
          token_type: "bearer",
          user: {
            id: "usr-consultant-01",
            email,
            fullName: "Elena Vance (Offline Preview)",
            role: "consultant",
          },
        };
        storeAuthSession(demo.access_token, demo.user);
        return demo;
      }
      throw err;
    }
  },

  async devLogin(): Promise<AuthTokenResponse> {
    try {
      const res = await requestJson<{
        access_token: string;
        token_type: string;
        expires_in_minutes?: number;
        user: { id: string; email: string; full_name: string; role: string };
      }>("/auth/dev-login", { method: "POST" });
      const user = mapUser(res.user);
      storeAuthSession(res.access_token, user);
      return {
        access_token: res.access_token,
        token_type: res.token_type,
        expires_in_minutes: res.expires_in_minutes,
        user,
      };
    } catch (err) {
      if (err instanceof OfflineError) {
        const demo: AuthTokenResponse = {
          access_token: "offline-dev-token",
          token_type: "bearer",
          user: {
            id: "usr-dev-01",
            email: "consultant@aitechconsultant.local",
            fullName: "Elena Vance (Offline Dev)",
            role: "admin",
          },
        };
        storeAuthSession(demo.access_token, demo.user);
        return demo;
      }
      throw err;
    }
  },

  // --- Dashboard ---
  async getDashboardSummary(): Promise<ApiResult<DashboardSummaryData>> {
    return withOfflineFallback(async () => {
      const raw = await requestJson<{
        total_sources: number;
        total_chunks: number;
        ingestion_jobs: number;
        successful_ingestions: number;
        failed_ingestions: number;
        knowledge_queries: number;
        email_drafts: number;
        email_approvals: number;
        pending_email_reviews: number;
        meetings_analyzed: number;
        projects_count: number;
        scope_changes: number;
        telemetry_series: Array<{
          date: string;
          rag_queries: number;
          emails_drafted: number;
          avg_latency_ms: number;
        }>;
        recent_activity: Array<{
          id: string;
          module: string;
          summary: string;
          timestamp: string;
          status: string;
        }>;
        provider_health: Record<string, unknown>;
      }>("/dashboard/summary");

      const ph = raw.provider_health || {};
      const providers: ProviderStatus[] = [];
      if (ph.gemini && typeof ph.gemini === "object") {
        providers.push(mapProviderEntry(ph.gemini as BackendProviderEntry));
      }
      if (ph.groq && typeof ph.groq === "object") {
        providers.push(mapProviderEntry(ph.groq as BackendProviderEntry));
      }

      return {
        totalSources: raw.total_sources,
        totalChunks: raw.total_chunks,
        ingestionJobs: raw.ingestion_jobs,
        successfulIngestions: raw.successful_ingestions,
        failedIngestions: raw.failed_ingestions,
        knowledgeQueries: raw.knowledge_queries,
        emailDrafts: raw.email_drafts,
        emailApprovals: raw.email_approvals,
        pendingEmailReviews: raw.pending_email_reviews,
        meetingsAnalyzed: raw.meetings_analyzed,
        projectsCount: raw.projects_count,
        scopeChanges: raw.scope_changes,
        telemetrySeries: (raw.telemetry_series || []).map((pt) => ({
          date: pt.date,
          ragQueries: pt.rag_queries,
          emailsDrafted: pt.emails_drafted,
          avgLatencyMs: pt.avg_latency_ms,
        })),
        recentActivity: raw.recent_activity || [],
        providers,
      };
    }, OFFLINE_DASHBOARD_SUMMARY);
  },

  // --- Settings & Providers ---
  async getProviderSettings(): Promise<
    ApiResult<{
      providers: ProviderStatus[];
      embeddingModel: string;
      embeddingDimension: number;
    }>
  > {
    return withOfflineFallback(async () => {
      const raw = await requestJson<{
        gemini: BackendProviderEntry;
        groq: BackendProviderEntry;
        embedding_model: string;
        embedding_dimension: number;
      }>("/settings/providers");
      return {
        providers: [mapProviderEntry(raw.gemini), mapProviderEntry(raw.groq)],
        embeddingModel: raw.embedding_model,
        embeddingDimension: raw.embedding_dimension,
      };
    }, {
      providers: DEMO_HEALTH.providers,
      embeddingModel: DEMO_SETTINGS.embeddingModel,
      embeddingDimension: DEMO_SETTINGS.embeddingDimension,
    });
  },

  async checkProviders(): Promise<ApiResult<ProviderStatus[]>> {
    return withOfflineFallback(async () => {
      const raw = await requestJson<{
        gemini: BackendProviderEntry;
        groq: BackendProviderEntry;
      }>("/settings/providers/check?live=true", { method: "POST" }, 15000);
      return [mapProviderEntry(raw.gemini), mapProviderEntry(raw.groq)];
    }, DEMO_HEALTH.providers.map((p) => ({ ...p, lastCheckedAt: new Date().toISOString() })));
  },

  async reindexKnowledge(payload: {
    modelName?: string;
    force?: boolean;
  }): Promise<{
    model: string;
    dimension: number;
    totalInspected: number;
    reindexedChunks: number;
    skippedChunks: number;
    sourcesUpdated: number;
  }> {
    const raw = await requestJson<{
      model: string;
      dimension: number;
      total_inspected: number;
      reindexed_chunks: number;
      skipped_chunks: number;
      sources_updated: number;
    }>(
      "/knowledge/reindex",
      {
        method: "POST",
        body: JSON.stringify({
          model_name: payload.modelName,
          force: Boolean(payload.force),
        }),
      },
      60000
    );
    return {
      model: raw.model,
      dimension: raw.dimension,
      totalInspected: raw.total_inspected,
      reindexedChunks: raw.reindexed_chunks,
      skippedChunks: raw.skipped_chunks,
      sourcesUpdated: raw.sources_updated,
    };
  },

  async getSettings(): Promise<ApiResult<WorkspaceSettings>> {
    const res = await this.getProviderSettings();
    return {
      isOffline: res.isOffline,
      data: {
        ...DEMO_SETTINGS,
        embeddingModel:
          res.data.embeddingModel === "sentence-transformers/all-MiniLM-L6-v2"
            ? "sentence-transformers/all-MiniLM-L6-v2"
            : "BAAI/bge-small-en-v1.5",
        embeddingDimension: res.data.embeddingDimension || 384,
      },
    };
  },

  // --- Knowledge Brain ---
  async getCollections(): Promise<ApiResult<CollectionItem[]>> {
    return withOfflineFallback(async () => {
      const rows = await requestJson<
        Array<{ id: string; name: string; description?: string | null; is_default: boolean }>
      >("/knowledge/collections");
      return rows.map((c) => ({
        id: c.id,
        name: c.name,
        description: c.description,
        isDefault: c.is_default,
      }));
    }, [
      { id: "col-default", name: "Default Collection", description: null, isDefault: true },
      { id: "col-arch", name: "Reference Architecture", description: null, isDefault: false },
      { id: "col-sec", name: "Compliance & Security", description: null, isDefault: false },
    ]);
  },

  async createCollection(name: string, description?: string): Promise<CollectionItem> {
    const raw = await requestJson<{
      id: string;
      name: string;
      description?: string | null;
      is_default: boolean;
    }>("/knowledge/collections", {
      method: "POST",
      body: JSON.stringify({ name, description }),
    });
    return {
      id: raw.id,
      name: raw.name,
      description: raw.description,
      isDefault: raw.is_default,
    };
  },

  async getSources(): Promise<ApiResult<KnowledgeSource[]>> {
    return withOfflineFallback(async () => {
      const [sourcesRaw, collectionsRaw] = await Promise.all([
        requestJson<BackendSourceRead[]>("/knowledge/sources?limit=500"),
        requestJson<Array<{ id: string; name: string }>>("/knowledge/collections").catch(() => []),
      ]);
      const colMap = new Map<string, string>(collectionsRaw.map((c) => [c.id, c.name]));
      return sourcesRaw.map((s) => mapSourceRead(s, colMap));
    }, DEMO_SOURCES);
  },

  async uploadSourceFile(
    file: File,
    collectionId?: string,
    title?: string
  ): Promise<{ source: KnowledgeSource; skippedDuplicate: boolean }> {
    const form = new FormData();
    form.append("file", file);
    if (collectionId) form.append("collection_id", collectionId);
    if (title) form.append("title", title);

    const res = await requestJson<{
      source: BackendSourceRead;
      skipped_duplicate: boolean;
    }>("/knowledge/sources", { method: "POST", body: form }, 60000);

    return {
      source: mapSourceRead(res.source, new Map()),
      skippedDuplicate: Boolean(res.skipped_duplicate),
    };
  },

  async ingestSourceUrl(payload: {
    source_url: string;
    title?: string;
    collection_id?: string;
    max_depth?: number;
    max_pages?: number;
    include_sitemap?: boolean;
  }): Promise<{ sources: KnowledgeSource[]; discoveredCount: number; skippedDuplicate: boolean }> {
    const res = await requestJson<{
      sources: BackendSourceRead[];
      discovered_count: number;
      skipped_duplicate: boolean;
    }>(
      "/knowledge/sources",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      60000
    );

    return {
      sources: (res.sources || []).map((s) => mapSourceRead(s, new Map())),
      discoveredCount: res.discovered_count ?? 0,
      skippedDuplicate: Boolean(res.skipped_duplicate),
    };
  },

  async deleteSource(sourceId: string): Promise<void> {
    await requestJson(`/knowledge/sources/${sourceId}`, { method: "DELETE" });
  },

  async bulkDeleteSources(sourceIds: string[]): Promise<{ deletedCount: number; deletedIds: string[] }> {
    const res = await requestJson<{ deleted_count: number; deleted_ids: string[] }>(
      "/knowledge/sources/bulk-delete",
      {
        method: "POST",
        body: JSON.stringify({ source_ids: sourceIds }),
      },
      30000
    );
    return {
      deletedCount: res.deleted_count ?? 0,
      deletedIds: res.deleted_ids ?? [],
    };
  },

  async getDocumentPages(documentId: string): Promise<ApiResult<DocumentPageData[]>> {
    return withOfflineFallback(async () => {
      const pages = await requestJson<
        Array<{
          page_number: number;
          title?: string | null;
          cleaned_text: string;
          raw_text: string;
        }>
      >(`/knowledge/documents/${documentId}/pages`);
      return pages.map((p) => ({
        pageNumber: p.page_number,
        heading: p.title || `Page ${p.page_number}`,
        content: p.cleaned_text || p.raw_text || "",
      }));
    }, DEMO_SOURCES.find((s) => s.id === documentId)?.pages ?? []);
  },

  async downloadDocumentFile(documentId: string, filename: string): Promise<void> {
    const res = await rawFetch(`/knowledge/documents/${documentId}/file`, undefined, 30000);
    if (!res.ok) {
      throw new ApiError(res.status, `Download failed (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },

  async getConversations(): Promise<ApiResult<ChatThread[]>> {
    return withOfflineFallback(async () => {
      const rows = await requestJson<
        Array<{ id: string; title: string; updated_at: string }>
      >("/knowledge/conversations");
      return rows.map((c) => ({
        id: c.id,
        title: c.title,
        updatedAt: c.updated_at,
        messages: [],
      }));
    }, []);
  },

  async deleteConversation(conversationId: string): Promise<void> {
    await requestJson(`/knowledge/conversations/${conversationId}`, { method: "DELETE" });
  },

  async bulkDeleteConversations(
    conversationIds: string[]
  ): Promise<{ deletedCount: number; deletedIds: string[] }> {
    const res = await requestJson<{ deleted_count: number; deleted_ids: string[] }>(
      "/knowledge/conversations/bulk-delete",
      {
        method: "POST",
        body: JSON.stringify({ conversation_ids: conversationIds }),
      },
      30000
    );
    return {
      deletedCount: res.deleted_count ?? 0,
      deletedIds: res.deleted_ids ?? [],
    };
  },

  async getConversationMessages(conversationId: string): Promise<ChatMessage[]> {
    const rows = await requestJson<
      Array<{
        id: string;
        role: "user" | "assistant";
        content: string;
        created_at: string;
        model_used?: string | null;
        provider_used?: string | null;
        fallback_used?: boolean;
        feedback?: "up" | "down" | null;
        citations?: Array<{
          citation_number: number;
          source_id: string;
          source_title?: string | null;
          source_url?: string | null;
          page_number?: number | null;
          chunk_id?: string | null;
          quoted_text: string;
          score?: number | null;
        }>;
      }>
    >(`/knowledge/conversations/${conversationId}/messages`);

    return rows.map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      createdAt: m.created_at,
      modelUsed: m.model_used ?? undefined,
      providerUsed: m.provider_used ?? undefined,
      fallbackUsed: Boolean(m.fallback_used),
      feedback: m.feedback ?? null,
      citations: (m.citations || []).map((c) => ({
        index: c.citation_number,
        sourceId: c.source_id,
        sourceTitle: c.source_title || `Source ${c.source_id.slice(0, 8)}`,
        sourceUrl: c.source_url ?? undefined,
        pageNumber: c.page_number ?? 1,
        chunkId: c.chunk_id || "",
        score: Number(c.score ?? 0.8),
        excerpt: c.quoted_text,
      })),
    }));
  },

  async queryKnowledge(payload: {
    query: string;
    conversation_id?: string | null;
    collection_id?: string | null;
    source_ids?: string[] | null;
    top_k?: number;
  }): Promise<
    ApiResult<{
      conversationId: string;
      assistantMessageId: string;
      answer: string;
      insufficientEvidence: boolean;
      modelUsed: string;
      providerUsed?: string;
      fallbackUsed: boolean;
      escalationId?: string | null;
      citations: CitationItem[];
    }>
  > {
    return withOfflineFallback(
      async () => {
        const res = await requestJson<{
          conversation_id: string;
          assistant_message_id: string;
          answer: string;
          insufficient_evidence: boolean;
          model_used?: string | null;
          provider_used?: string | null;
          fallback_used?: boolean;
          escalation_id?: string | null;
          citations: Array<{
            citation_number: number;
            source_id: string;
            source_title: string;
            source_url?: string | null;
            page_number?: number | null;
            chunk_id: string;
            quoted_text: string;
            score: number;
          }>;
        }>(
          "/knowledge/query",
          {
            method: "POST",
            body: JSON.stringify({
              query: payload.query,
              conversation_id: payload.conversation_id || undefined,
              collection_id: payload.collection_id || undefined,
              source_ids:
                payload.source_ids && payload.source_ids.length > 0
                  ? payload.source_ids
                  : undefined,
              top_k: payload.top_k ?? 6,
            }),
          },
          30000
        );

        return {
          conversationId: res.conversation_id,
          assistantMessageId: res.assistant_message_id,
          answer: res.answer,
          insufficientEvidence: res.insufficient_evidence,
          modelUsed: res.insufficient_evidence ? "Insufficient evidence" : "Grounded",
          providerUsed: res.provider_used ?? undefined,
          fallbackUsed: Boolean(res.fallback_used),
          escalationId: res.escalation_id ?? null,
          citations: (res.citations || []).map((c) => ({
            index: c.citation_number,
            sourceId: c.source_id,
            sourceTitle: c.source_title,
            sourceUrl: c.source_url ?? undefined,
            pageNumber: c.page_number ?? 1,
            chunkId: c.chunk_id,
            score: Number(c.score ?? 0.8),
            excerpt: c.quoted_text,
          })),
        };
      },
      {
        conversationId: "",
        assistantMessageId: "",
        answer: "",
        insufficientEvidence: false,
        modelUsed: "Grounded",
        providerUsed: undefined,
        fallbackUsed: false,
        escalationId: null,
        citations: [],
      }
    );
  },

  async submitMessageFeedback(messageId: string, feedback: "up" | "down"): Promise<void> {
    await requestJson(`/knowledge/messages/${messageId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ feedback }),
    });
  },

  async getEscalations(): Promise<ApiResult<EscalationItem[]>> {
    return withOfflineFallback(async () => {
      const rows = await requestJson<
        Array<{
          id: string;
          source_entity_type: string;
          source_entity_id?: string | null;
          reason: string;
          severity: string;
          status: string;
          resolution_notes?: string | null;
          created_at: string;
          resolved_at?: string | null;
        }>
      >("/knowledge/escalations");
      return rows.map((e) => ({
        id: e.id,
        sourceEntityType: e.source_entity_type,
        sourceEntityId: e.source_entity_id,
        reason: e.reason,
        severity: e.severity,
        status: e.status,
        resolutionNotes: e.resolution_notes,
        createdAt: e.created_at,
        resolvedAt: e.resolved_at,
      }));
    }, []);
  },

  async resolveEscalation(
    escalationId: string,
    resolutionNotes?: string
  ): Promise<EscalationItem> {
    const e = await requestJson<{
      id: string;
      source_entity_type: string;
      source_entity_id?: string | null;
      reason: string;
      severity: string;
      status: string;
      resolution_notes?: string | null;
      created_at: string;
      resolved_at?: string | null;
    }>(`/knowledge/escalations/${escalationId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ resolution_notes: resolutionNotes, status: "resolved" }),
    });
    return {
      id: e.id,
      sourceEntityType: e.source_entity_type,
      sourceEntityId: e.source_entity_id,
      reason: e.reason,
      severity: e.severity,
      status: e.status,
      resolutionNotes: e.resolution_notes,
      createdAt: e.created_at,
      resolvedAt: e.resolved_at,
    };
  },

  async getIngestionStatus(): Promise<ApiResult<IngestionStatusSummary>> {
    return withOfflineFallback(async () => {
      const res = await requestJson<{
        jobs: Array<{
          id: string;
          source_id: string;
          job_type: string;
          status: string;
          total_steps: number;
          completed_steps: number;
          error_message?: string | null;
          created_at: string;
          finished_at?: string | null;
        }>;
        summary: IngestionStatusSummary["summary"];
      }>("/knowledge/ingestion/status");
      return {
        jobs: res.jobs.map((j) => ({
          id: j.id,
          sourceId: j.source_id,
          jobType: j.job_type,
          status: j.status,
          totalSteps: j.total_steps,
          completedSteps: j.completed_steps,
          errorMessage: j.error_message,
          createdAt: j.created_at,
          finishedAt: j.finished_at,
        })),
        summary: res.summary,
      };
    }, {
      jobs: [],
      summary: { total: 0, queued: 0, running: 0, completed: 0, skipped: 0, failed: 0 },
    });
  },

  // --- Email Assistant ---
  async getEmails(): Promise<ApiResult<{ items: EmailRecordItem[]; stats: EmailStats }>> {
    return withOfflineFallback(async () => {
      const res = await requestJson<{
        items: BackendEmailBundle[];
        stats: {
          total_processed: number;
          pending_review: number;
          approved_count: number;
          rejected_count?: number;
          escalated_count: number;
          consecutive_approvals: number;
          consecutive_threshold: number;
          category_breakdown?: Record<
            string,
            {
              count: number;
              consecutive_approvals: number;
              threshold: number;
              threshold_reached: boolean;
            }
          >;
        };
      }>("/emails");

      const categoryBreakdown: Record<
        string,
        {
          count: number;
          consecutiveApprovals: number;
          threshold: number;
          thresholdReached: boolean;
        }
      > = {};
      for (const [cat, info] of Object.entries(res.stats.category_breakdown || {})) {
        categoryBreakdown[cat] = {
          count: info.count,
          consecutiveApprovals: info.consecutive_approvals,
          threshold: info.threshold,
          thresholdReached: info.threshold_reached,
        };
      }

      return {
        items: (res.items || []).map(mapEmailBundle),
        stats: {
          totalProcessed: res.stats.total_processed,
          pendingReview: res.stats.pending_review,
          approvedCount: res.stats.approved_count,
          rejectedCount: res.stats.rejected_count ?? 0,
          escalatedCount: res.stats.escalated_count,
          consecutiveApprovals: res.stats.consecutive_approvals,
          consecutiveThreshold: res.stats.consecutive_threshold,
          categoryBreakdown,
        },
      };
    }, { items: DEMO_EMAILS, stats: DEMO_EMAIL_STATS });
  },

  async analyzeEmailJson(payload: {
    sender_name?: string;
    sender_email: string;
    subject: string;
    raw_body: string;
  }): Promise<EmailRecordItem> {
    const res = await requestJson<BackendEmailBundle>(
      "/emails/analyze",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      30000
    );
    return mapEmailBundle(res);
  },

  async analyzeEmailFile(file: File): Promise<EmailRecordItem> {
    const form = new FormData();
    form.append("file", file);
    const res = await requestJson<BackendEmailBundle>(
      "/emails/analyze",
      { method: "POST", body: form },
      30000
    );
    return mapEmailBundle(res);
  },

  async saveEmailDraft(emailId: string, subject: string, body: string): Promise<void> {
    await requestJson(`/emails/${emailId}/draft`, {
      method: "PUT",
      body: JSON.stringify({ subject, body }),
    });
  },

  async approveEmailDraft(emailId: string, draftId?: string, notes?: string) {
    return requestJson<{
      category: string;
      consecutive_approval_count: number;
      consecutive_threshold: number;
      threshold_reached: boolean;
      auto_send_executed: boolean;
    }>(`/emails/${emailId}/approve`, {
      method: "POST",
      body: JSON.stringify({ draft_id: draftId, notes }),
    });
  },

  async rejectEmailDraft(emailId: string, draftId?: string, notes?: string) {
    return requestJson(`/emails/${emailId}/reject`, {
      method: "POST",
      body: JSON.stringify({ draft_id: draftId, notes }),
    });
  },

  async regenerateEmailDraft(emailId: string, instructions?: string): Promise<EmailRecordItem["draftBody"]> {
    const res = await requestJson<{ draft: { body: string } }>(
      `/emails/${emailId}/regenerate`,
      {
        method: "POST",
        body: JSON.stringify({ instructions }),
      },
      30000
    );
    return res.draft.body;
  },

  async escalateEmail(emailId: string, reason: string, severity = "high") {
    return requestJson(`/emails/${emailId}/escalate`, {
      method: "POST",
      body: JSON.stringify({ reason, severity }),
    });
  },

  async submitEmailFeedback(emailId: string, rating: number, comment?: string, draftId?: string) {
    return requestJson(`/emails/${emailId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ rating, comment, draft_id: draftId }),
    });
  },

  // --- Meeting & Scope ---
  async getScopeWorkspace(): Promise<ApiResult<ScopeWorkspaceData>> {
    return withOfflineFallback(async () => {
      const data = await requestJson<ScopeWorkspaceData>("/scope/current");
      // Also attach latestVersionId if projects endpoint has it
      if (data.projectId) {
        try {
          const detail = await requestJson<{
            scope_versions: Array<{ id: string; label: string; is_locked: boolean }>;
          }>(`/scope/projects/${data.projectId}`);
          const latest = detail.scope_versions?.[detail.scope_versions.length - 1];
          if (latest) {
            data.latestVersionId = latest.id;
          }
        } catch {
          // ignore supplementary version id lookup
        }
      }
      return data;
    }, DEMO_SCOPE_WORKSPACE);
  },

  async getScopeProjects(): Promise<ApiResult<ScopeProjectSummary[]>> {
    return withOfflineFallback(async () => {
      const res = await requestJson<{
        items: Array<{
          id: string;
          name: string;
          client_name?: string | null;
          status: string;
          current_scope_version_id?: string | null;
          requirements_count: number;
          versions_count: number;
          latest_version?: { id: string; label: string } | null;
        }>;
      }>("/scope/projects");
      return (res.items || []).map((p) => ({
        id: p.id,
        name: p.name,
        clientName: p.client_name || "",
        status: p.status,
        currentScopeVersionId: p.current_scope_version_id,
        latestVersionId: p.latest_version?.id ?? null,
        latestVersionLabel: p.latest_version?.label ?? null,
        requirementsCount: p.requirements_count,
        versionsCount: p.versions_count,
      }));
    }, []);
  },

  async ingestMeetingJson(payload: {
    title: string;
    transcript_text: string;
    project_name?: string;
    client_name?: string;
    project_id?: string;
    hourly_rate?: number;
  }): Promise<{ projectId: string; versionId: string }> {
    const res = await requestJson<{
      project: { id: string };
      scope_version: { id: string };
    }>(
      "/scope/meetings",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      45000
    );
    return { projectId: res.project.id, versionId: res.scope_version.id };
  },

  async ingestMeetingFile(
    file: File,
    opts?: { title?: string; projectName?: string; clientName?: string; projectId?: string }
  ): Promise<{ projectId: string; versionId: string }> {
    const form = new FormData();
    form.append("file", file);
    if (opts?.title) form.append("title", opts.title);
    if (opts?.projectName) form.append("project_name", opts.projectName);
    if (opts?.clientName) form.append("client_name", opts.clientName);
    if (opts?.projectId) form.append("project_id", opts.projectId);

    const res = await requestJson<{
      project: { id: string };
      scope_version: { id: string };
    }>("/scope/meetings", { method: "POST", body: form }, 45000);
    return { projectId: res.project.id, versionId: res.scope_version.id };
  },

  async approveScopeBaseline(
    projectId: string,
    versionId: string,
    allowOverwrite = false,
    reason?: string
  ): Promise<void> {
    await requestJson(`/scope/projects/${projectId}/versions/${versionId}/approve`, {
      method: "POST",
      body: JSON.stringify({ allow_overwrite: allowOverwrite, authorization_reason: reason }),
    });
  },

  async compareFollowupTranscript(
    projectId: string,
    payload: { title?: string; transcriptText?: string; file?: File }
  ): Promise<void> {
    if (payload.file) {
      const form = new FormData();
      form.append("file", payload.file);
      if (payload.title) form.append("title", payload.title);
      await requestJson(
        `/scope/projects/${projectId}/compare`,
        { method: "POST", body: form },
        45000
      );
      return;
    }

    await requestJson(
      `/scope/projects/${projectId}/compare`,
      {
        method: "POST",
        body: JSON.stringify({
          title: payload.title || "Follow-up Discovery Call",
          transcript_text: payload.transcriptText || "",
        }),
      },
      45000
    );
  },

  async downloadScopeExport(
    projectId: string,
    versionId: string,
    format: "docx" | "pdf"
  ): Promise<void> {
    const res = await rawFetch(
      `/scope/projects/${projectId}/versions/${versionId}/export?format=${format}`,
      undefined,
      30000
    );
    if (!res.ok) {
      throw new ApiError(res.status, `Export failed (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `scope-${projectId.slice(0, 8)}.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  },

  // --- Evaluations ---
  async getEvaluations(): Promise<ApiResult<EvaluationRunItem[]>> {
    return withOfflineFallback(async () => {
      const rows = await requestJson<
        Array<{
          id: string;
          name: string;
          dataset_name: string;
          total_cases: number;
          passed_cases: number;
          failed_cases: number;
          avg_faithfulness?: number | null;
          avg_relevancy?: number | null;
          avg_latency_ms?: number | null;
          status: string;
          created_at: string;
        }>
      >("/evaluations");

      return rows.map((r) => ({
        id: r.id,
        name: r.name,
        datasetFile: r.dataset_name,
        runAt: r.created_at,
        totalCases: r.total_cases,
        passedCases: r.passed_cases,
        failedCases: r.failed_cases,
        precisionAt5: Number(r.avg_relevancy ?? 0),
        groundedness: Number(r.avg_faithfulness ?? 0),
        citationAccuracy:
          r.total_cases > 0 ? Number((r.passed_cases / r.total_cases).toFixed(2)) : 0,
        avgLatencyMs: Math.round(Number(r.avg_latency_ms ?? 0)),
        status:
          r.status.toLowerCase() === "completed"
            ? "Completed"
            : r.status.toLowerCase() === "failed"
              ? "Failed"
              : "Running",
        notes: `${r.passed_cases}/${r.total_cases} cases passed on ${r.dataset_name}`,
      }));
    }, DEMO_EVALUATIONS);
  },

  async runEvaluation(payload: {
    name?: string;
    dataset_name:
      | "all"
      | "knowledge_qa"
      | "brilliant_directories_qa"
      | "email_classification"
      | "meeting_scope";
    mode: "offline" | "live";
  }): Promise<EvaluationRunItem> {
    const r = await requestJson<{
      id: string;
      name: string;
      dataset_name: string;
      total_cases: number;
      passed_cases: number;
      failed_cases: number;
      avg_faithfulness?: number | null;
      avg_relevancy?: number | null;
      avg_latency_ms?: number | null;
      status: string;
      created_at: string;
    }>(
      "/evaluations/run",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      60000
    );

    return {
      id: r.id,
      name: r.name,
      datasetFile: r.dataset_name,
      runAt: r.created_at,
      totalCases: r.total_cases,
      passedCases: r.passed_cases,
      failedCases: r.failed_cases,
      precisionAt5: Number(r.avg_relevancy ?? 0),
      groundedness: Number(r.avg_faithfulness ?? 0),
      citationAccuracy:
        r.total_cases > 0 ? Number((r.passed_cases / r.total_cases).toFixed(2)) : 0,
      avgLatencyMs: Math.round(Number(r.avg_latency_ms ?? 0)),
      status: r.status.toLowerCase() === "completed" ? "Completed" : "Failed",
      notes: `${r.passed_cases}/${r.total_cases} cases passed on ${r.dataset_name}`,
    };
  },

  // --- Sitemap Sources (Brilliant Directories Integration) ---
  async getSitemaps(): Promise<ApiResult<import("./types").SitemapSourceItem[]>> {
    return withOfflineFallback(async () => {
      const rows = await requestJson<Array<{
        id: string;
        collection_id: string;
        name: string;
        sitemap_url: string;
        source_type: string;
        status: string;
        is_paused: boolean;
        connection_status: string;
        last_sync_status: string;
        total_urls_discovered: number;
        ingested_count: number;
        failed_count: number;
        inactive_count: number;
        total_chunks: number;
        last_synced_at?: string | null;
        last_error?: string | null;
        config_json: Record<string, unknown>;
        created_at: string;
        updated_at: string;
      }>>("/knowledge/sitemaps");

      return rows.map((s) => ({
        id: s.id,
        collectionId: s.collection_id,
        name: s.name,
        sitemapUrl: s.sitemap_url,
        sourceType: s.source_type,
        status: s.status,
        isPaused: Boolean(s.is_paused),
        connectionStatus: s.connection_status,
        lastSyncStatus: s.last_sync_status,
        totalUrlsDiscovered: s.total_urls_discovered,
        ingestedCount: s.ingested_count,
        failedCount: s.failed_count,
        inactiveCount: s.inactive_count,
        totalChunks: s.total_chunks,
        lastSyncedAt: s.last_synced_at ?? null,
        lastError: s.last_error ?? null,
        configJson: s.config_json ?? {},
        createdAt: s.created_at,
        updatedAt: s.updated_at,
      }));
    }, []);
  },

  async createSitemap(payload: {
    name?: string;
    sitemap_url?: string;
    collection_id?: string;
    articles_only?: boolean;
    max_concurrency?: number;
  }): Promise<import("./types").SitemapSourceItem> {
    const s = await requestJson<{
      id: string;
      collection_id: string;
      name: string;
      sitemap_url: string;
      source_type: string;
      status: string;
      is_paused: boolean;
      connection_status: string;
      last_sync_status: string;
      total_urls_discovered: number;
      ingested_count: number;
      failed_count: number;
      inactive_count: number;
      total_chunks: number;
      last_synced_at?: string | null;
      last_error?: string | null;
      config_json: Record<string, unknown>;
      created_at: string;
      updated_at: string;
    }>("/knowledge/sitemaps", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    return {
      id: s.id,
      collectionId: s.collection_id,
      name: s.name,
      sitemapUrl: s.sitemap_url,
      sourceType: s.source_type,
      status: s.status,
      isPaused: Boolean(s.is_paused),
      connectionStatus: s.connection_status,
      lastSyncStatus: s.last_sync_status,
      totalUrlsDiscovered: s.total_urls_discovered,
      ingestedCount: s.ingested_count,
      failedCount: s.failed_count,
      inactiveCount: s.inactive_count,
      totalChunks: s.total_chunks,
      lastSyncedAt: s.last_synced_at ?? null,
      lastError: s.last_error ?? null,
      configJson: s.config_json ?? {},
      createdAt: s.created_at,
      updatedAt: s.updated_at,
    };
  },

  async testSitemapConnection(
    sitemapId: string
  ): Promise<import("./types").SitemapConnectionTestResult> {
    const res = await requestJson<{
      sitemap_url: string;
      reachable: boolean;
      robots_allowed: boolean;
      xml_valid: boolean;
      total_urls_discovered: number;
      article_urls_discovered: number;
      nested_sitemaps_count: number;
      latency_ms: number;
      error?: string | null;
    }>(`/knowledge/sitemaps/${sitemapId}/test`, { method: "POST" }, 30000);

    return {
      sitemapUrl: res.sitemap_url,
      reachable: res.reachable,
      robotsAllowed: res.robots_allowed,
      xmlValid: res.xml_valid,
      totalUrlsDiscovered: res.total_urls_discovered,
      articleUrlsDiscovered: res.article_urls_discovered,
      nestedSitemapsCount: res.nested_sitemaps_count,
      latencyMs: res.latency_ms,
      error: res.error ?? null,
    };
  },

  async triggerSitemapSync(
    sitemapId: string,
    action: "ingest" | "sync" | "retry-failed",
    options?: { max_articles?: number; run_in_background?: boolean }
  ): Promise<import("./types").SitemapSyncActionResult> {
    const res = await requestJson<{
      sitemap_source_id: string;
      mode: string;
      queued: boolean;
      status: string;
      run?: {
        id: string;
        sitemap_source_id: string;
        run_type: string;
        status: string;
        discovered_urls: number;
        new_articles: number;
        updated_articles: number;
        unchanged_articles: number;
        deactivated_articles: number;
        failed_articles: number;
        logs_json: Array<Record<string, unknown>>;
        error_message?: string | null;
        started_at: string;
        finished_at?: string | null;
      } | null;
    }>(
      `/knowledge/sitemaps/${sitemapId}/${action}`,
      {
        method: "POST",
        body: JSON.stringify(options ?? { run_in_background: true }),
      },
      120000
    );

    return {
      sitemapSourceId: res.sitemap_source_id,
      mode: res.mode,
      queued: res.queued,
      status: res.status,
      run: res.run
        ? {
            id: res.run.id,
            sitemapSourceId: res.run.sitemap_source_id,
            runType: res.run.run_type,
            status: res.run.status,
            discoveredUrls: res.run.discovered_urls,
            newArticles: res.run.new_articles,
            updatedArticles: res.run.updated_articles,
            unchangedArticles: res.run.unchanged_articles,
            deactivatedArticles: res.run.deactivated_articles,
            failedArticles: res.run.failed_articles,
            logsJson: res.run.logs_json ?? [],
            errorMessage: res.run.error_message ?? null,
            startedAt: res.run.started_at,
            finishedAt: res.run.finished_at ?? null,
          }
        : null,
    };
  },

  async pauseSitemap(sitemapId: string): Promise<void> {
    await requestJson(`/knowledge/sitemaps/${sitemapId}/pause`, { method: "POST" });
  },

  async resumeSitemap(sitemapId: string): Promise<void> {
    await requestJson(`/knowledge/sitemaps/${sitemapId}/resume`, { method: "POST" });
  },

  async getSitemapArticles(
    sitemapId: string,
    params?: { status?: string; search?: string; limit?: number; offset?: number }
  ): Promise<import("./types").SitemapArticleItem[]> {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    const queryStr = qs.toString() ? `?${qs.toString()}` : "";

    const rows = await requestJson<Array<{
      id: string;
      sitemap_source_id: string;
      source_id?: string | null;
      article_url: string;
      canonical_url?: string | null;
      article_id?: string | null;
      title: string;
      lastmod?: string | null;
      content_hash?: string | null;
      status: string;
      is_active: boolean;
      chunk_count: number;
      error_message?: string | null;
      last_status_code?: number | null;
      attempts: number;
      last_crawled_at?: string | null;
      updated_at: string;
    }>>(`/knowledge/sitemaps/${sitemapId}/articles${queryStr}`);

    return rows.map((a) => ({
      id: a.id,
      sitemapSourceId: a.sitemap_source_id,
      sourceId: a.source_id ?? null,
      articleUrl: a.article_url,
      canonicalUrl: a.canonical_url ?? null,
      articleId: a.article_id ?? null,
      title: a.title,
      lastmod: a.lastmod ?? null,
      contentHash: a.content_hash ?? null,
      status: a.status,
      isActive: a.is_active,
      chunkCount: a.chunk_count,
      errorMessage: a.error_message ?? null,
      lastStatusCode: a.last_status_code ?? null,
      attempts: a.attempts,
      lastCrawledAt: a.last_crawled_at ?? null,
      updatedAt: a.updated_at,
    }));
  },

  async getSitemapLogs(
    sitemapId: string,
    limit = 20
  ): Promise<import("./types").SitemapSyncRunItem[]> {
    const rows = await requestJson<Array<{
      id: string;
      sitemap_source_id: string;
      run_type: string;
      status: string;
      discovered_urls: number;
      new_articles: number;
      updated_articles: number;
      unchanged_articles: number;
      deactivated_articles: number;
      failed_articles: number;
      logs_json: Array<Record<string, unknown>>;
      error_message?: string | null;
      started_at: string;
      finished_at?: string | null;
    }>>(`/knowledge/sitemaps/${sitemapId}/logs?limit=${limit}`);

    return rows.map((r) => ({
      id: r.id,
      sitemapSourceId: r.sitemap_source_id,
      runType: r.run_type,
      status: r.status,
      discoveredUrls: r.discovered_urls,
      newArticles: r.new_articles,
      updatedArticles: r.updated_articles,
      unchangedArticles: r.unchanged_articles,
      deactivatedArticles: r.deactivated_articles,
      failedArticles: r.failed_articles,
      logsJson: r.logs_json ?? [],
      errorMessage: r.error_message ?? null,
      startedAt: r.started_at,
      finishedAt: r.finished_at ?? null,
    }));
  },

  async getWorkspaces(): Promise<ApiResult<OrganizationItem[]>> {
    return withOfflineFallback(async () => {
      return await requestJson<OrganizationItem[]>("/workspaces");
    }, [
      {
        id: "default-workspace",
        name: "Default Workspace",
        slug: "default",
        is_default: true,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ]);
  },

  async createWorkspace(payload: {
    name: string;
    slug?: string;
    inbound_email_address?: string;
  }): Promise<OrganizationItem> {
    return await requestJson<OrganizationItem>("/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async createScopeShareLink(
    projectId: string,
    versionId: string,
    expiresInDays?: number | null
  ): Promise<{ share: ScopeShareLinkItem; share_path: string; version_label: string }> {
    return await requestJson<{
      share: ScopeShareLinkItem;
      share_path: string;
      version_label: string;
    }>(`/scope/projects/${projectId}/versions/${versionId}/share`, {
      method: "POST",
      body: JSON.stringify({ expires_in_days: expiresInDays ?? null }),
    });
  },

  async getScopeShareLinks(projectId: string): Promise<ScopeShareLinkItem[]> {
    const res = await requestJson<{ items: ScopeShareLinkItem[] }>(
      `/scope/projects/${projectId}/shares`
    );
    return res.items || [];
  },

  async revokeScopeShareLink(projectId: string, shareId: string): Promise<void> {
    await requestJson(`/scope/projects/${projectId}/shares/${shareId}`, {
      method: "DELETE",
    });
  },

  async getSharedProposal(token: string): Promise<SharedProposalData> {
    return await requestJson<SharedProposalData>(`/scope/shared/${encodeURIComponent(token)}`);
  },
};
