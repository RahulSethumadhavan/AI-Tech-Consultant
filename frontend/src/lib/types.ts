export type ProviderName = "gemini" | "groq";

export interface ProviderStatus {
  provider: ProviderName;
  label: string;
  model: string;
  configured: boolean;
  healthy: boolean;
  latencyMs: number | null;
  lastCheckedAt: string;
  errorCategory?: string | null;
  errorMessage?: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded" | "offline";
  database: "connected" | "disconnected";
  pgvector: boolean;
  providers: ProviderStatus[];
  mode: "live" | "offline";
}

export interface AuthUser {
  id: string;
  email: string;
  fullName: string;
  role: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes?: number;
  user: AuthUser;
}

// --- Knowledge Brain Types ---
export type SourceFileType = "pdf" | "docx" | "url" | "csv" | "txt" | "image";
export type SourceIndexStatus = "indexed" | "processing" | "failed";

export interface CollectionItem {
  id: string;
  name: string;
  description?: string | null;
  isDefault: boolean;
}

export interface DocumentPageData {
  pageNumber: number;
  heading: string;
  content: string;
}

export interface KnowledgeSource {
  id: string;
  collectionId: string;
  title: string;
  fileType: SourceFileType;
  status: SourceIndexStatus;
  chunksCount: number;
  pagesCount: number;
  sizeLabel: string;
  collectionName: string;
  sourceUrl?: string;
  originalFilename?: string | null;
  updatedAt: string;
  pages: DocumentPageData[];
}

export interface CitationItem {
  index: number;
  sourceId: string;
  sourceTitle: string;
  sourceUrl?: string;
  pageNumber: number;
  chunkId: string;
  score: number;
  excerpt: string;
}

export interface SitemapSourceItem {
  id: string;
  collectionId: string;
  name: string;
  sitemapUrl: string;
  sourceType: string;
  status: string;
  isPaused: boolean;
  connectionStatus: string;
  lastSyncStatus: string;
  totalUrlsDiscovered: number;
  ingestedCount: number;
  failedCount: number;
  inactiveCount: number;
  totalChunks: number;
  lastSyncedAt?: string | null;
  lastError?: string | null;
  configJson: Record<string, unknown>;
  createdAt: string;
  updatedAt: string;
}

export interface SitemapConnectionTestResult {
  sitemapUrl: string;
  reachable: boolean;
  robotsAllowed: boolean;
  xmlValid: boolean;
  totalUrlsDiscovered: number;
  articleUrlsDiscovered: number;
  nestedSitemapsCount: number;
  latencyMs: number;
  error?: string | null;
}

export interface SitemapArticleItem {
  id: string;
  sitemapSourceId: string;
  sourceId?: string | null;
  articleUrl: string;
  canonicalUrl?: string | null;
  articleId?: string | null;
  title: string;
  lastmod?: string | null;
  contentHash?: string | null;
  status: string;
  isActive: boolean;
  chunkCount: number;
  errorMessage?: string | null;
  lastStatusCode?: number | null;
  attempts: number;
  lastCrawledAt?: string | null;
  updatedAt: string;
}

export interface SitemapSyncRunItem {
  id: string;
  sitemapSourceId: string;
  runType: string;
  status: string;
  discoveredUrls: number;
  newArticles: number;
  updatedArticles: number;
  unchangedArticles: number;
  deactivatedArticles: number;
  failedArticles: number;
  logsJson: Array<Record<string, unknown>>;
  errorMessage?: string | null;
  startedAt: string;
  finishedAt?: string | null;
}

export interface OrganizationItem {
  id: string;
  name: string;
  slug: string;
  inbound_email_address?: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface ScopeShareLinkItem {
  id: string;
  project_id: string;
  scope_version_id: string;
  token: string;
  share_path: string;
  expires_at?: string | null;
  is_revoked: boolean;
  view_count: number;
  last_viewed_at?: string | null;
  created_at: string;
}

export interface SharedProposalData {
  projectName: string;
  clientName: string;
  versionLabel: string;
  lockedAt?: string | null;
  requirements: {
    id: string;
    code: string;
    title: string;
    classification: RequirementClassification;
    priority: string;
    feasibility: FeasibilityStatus;
    feasibilityNote: string;
  }[];
  estimateItems: EstimateLineItem[];
  proposalMarkdown: string;
  viewCount: number;
  expiresAt?: string | null;
}

export interface SitemapSyncActionResult {
  sitemapSourceId: string;
  mode: string;
  queued: boolean;
  status: string;
  run?: SitemapSyncRunItem | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  modelUsed?: string;
  providerUsed?: string;
  fallbackUsed?: boolean;
  insufficientEvidence?: boolean;
  escalationId?: string | null;
  citations?: CitationItem[];
  feedback?: "up" | "down" | null;
}

export interface ChatThread {
  id: string;
  title: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface EscalationItem {
  id: string;
  sourceEntityType: string;
  sourceEntityId?: string | null;
  reason: string;
  severity: string;
  status: string;
  resolutionNotes?: string | null;
  createdAt: string;
  resolvedAt?: string | null;
}

export interface IngestionJobItem {
  id: string;
  sourceId: string;
  jobType: string;
  status: string;
  totalSteps: number;
  completedSteps: number;
  errorMessage?: string | null;
  createdAt: string;
  finishedAt?: string | null;
}

export interface OrganizationItem {
  id: string;
  name: string;
  slug: string;
  inbound_email_address?: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface ScopeShareLinkItem {
  id: string;
  project_id: string;
  scope_version_id: string;
  token: string;
  share_path: string;
  expires_at?: string | null;
  is_revoked: boolean;
  view_count: number;
  last_viewed_at?: string | null;
  created_at: string;
}

export interface SharedProposalData {
  projectName: string;
  clientName: string;
  versionLabel: string;
  lockedAt?: string | null;
  requirements: {
    id: string;
    code: string;
    title: string;
    classification: RequirementClassification;
    priority: string;
    feasibility: FeasibilityStatus;
    feasibilityNote: string;
  }[];
  estimateItems: EstimateLineItem[];
  proposalMarkdown: string;
  viewCount: number;
  expiresAt?: string | null;
}

export interface IngestionStatusSummary {
  jobs: IngestionJobItem[];
  summary: {
    total: number;
    queued: number;
    running: number;
    completed: number;
    skipped: number;
    failed: number;
  };
}

export interface UsageTelemetry {
  storageUsedMb: number;
  storageLimitMb: number;
  pagesIndexed: number;
  pagesLimit: number;
  queriesUsed: number;
  queriesLimit: number;
}

// --- Email Assistant Types ---
export type EmailCategory = string;
export type UrgencyLevel = "Low" | "Medium" | "High" | "Critical";
export type SentimentType = string;
export type RiskLevel = "Low" | "Moderate" | "Elevated";
export type DraftStatus = "AI-Generated Draft" | "Human-Approved" | "Rejected" | "Escalated";

export interface EmailRecordItem {
  id: string;
  intakeSource?: string;
  senderName: string;
  senderEmail: string;
  subject: string;
  receivedAt: string;
  rawBody: string;
  category: EmailCategory;
  urgency: UrgencyLevel;
  sentiment: SentimentType;
  risk: RiskLevel;
  confidence: number;
  providerUsed: string;
  draftId?: string;
  draftStatus: DraftStatus;
  draftSubject: string;
  draftBody: string;
  citations: CitationItem[];
  validationWarnings?: string[];
  reviewedBy?: string;
  reviewedAt?: string;
  feedbackNotes?: string;
}

export interface CategoryStreak {
  count: number;
  consecutiveApprovals: number;
  threshold: number;
  thresholdReached: boolean;
}

export interface EmailStats {
  totalProcessed: number;
  pendingReview: number;
  approvedCount: number;
  rejectedCount?: number;
  escalatedCount: number;
  consecutiveApprovals: number;
  consecutiveThreshold: number;
  categoryBreakdown?: Record<string, CategoryStreak>;
}

// --- Meeting & Scope Types ---
export type RequirementClassification =
  | "Confirmed"
  | "AI Interpretation"
  | "Assumption"
  | "Missing Info";

export type FeasibilityStatus = "Feasible" | "Partial" | "Risk";

export interface ScopeRequirement {
  id: string;
  code: string;
  title: string;
  classification: RequirementClassification;
  priority: string;
  feasibility: FeasibilityStatus;
  feasibilityNote: string;
  citationRef?: CitationItem;
  owner: string;
}

export interface EstimateLineItem {
  workstream: string;
  optimisticHours: number;
  mostLikelyHours: number;
  pessimisticHours: number;
  expectedHours: number;
  hourlyRate: number;
}

export interface ScopeDiffItem {
  id: string;
  code: string;
  title: string;
  changeType: "Added" | "Modified" | "Removed";
  previousValue?: string;
  currentValue?: string;
  hoursDelta: number;
}

export interface ScopeProjectSummary {
  id: string;
  name: string;
  clientName: string;
  status: string;
  currentScopeVersionId?: string | null;
  latestVersionId?: string | null;
  latestVersionLabel?: string | null;
  requirementsCount: number;
  versionsCount: number;
}

export interface ScopeWorkspaceData {
  projectId: string;
  projectName: string;
  clientName: string;
  meetingDate: string;
  baselineLocked: boolean;
  baselineVersion: string;
  baselineVersionId?: string | null;
  latestVersionId?: string | null;
  transcriptSegments: {
    id: string;
    timestamp: string;
    speaker: string;
    text: string;
  }[];
  requirements: ScopeRequirement[];
  estimateItems: EstimateLineItem[];
  diffItems: ScopeDiffItem[];
  proposalMarkdown: string;
}

// --- Evaluations Types ---
export interface EvaluationRunItem {
  id: string;
  name: string;
  datasetFile: string;
  runAt: string;
  totalCases: number;
  passedCases?: number;
  failedCases?: number;
  precisionAt5: number;
  groundedness: number;
  citationAccuracy: number;
  avgLatencyMs: number;
  status: "Completed" | "Running" | "Failed";
  notes: string;
}

// --- Settings Types ---
export interface WorkspaceSettings {
  embeddingModel: "BAAI/bge-small-en-v1.5" | "sentence-transformers/all-MiniLM-L6-v2";
  embeddingDimension: number;
  chunkSizeTokens: number;
  chunkOverlapTokens: number;
  crawlScheduleCron: string;
  crawlAllowedDomains: string[];
  emailAutoDraftThreshold: number;
  strictCitationMode: boolean;
}

// --- Dashboard Types ---
export interface DashboardTelemetryPoint {
  date: string;
  ragQueries: number;
  emailsDrafted: number;
  avgLatencyMs: number;
}

export interface RecentActivityItem {
  id: string;
  module: "Knowledge" | "Email" | "Scope" | "Eval" | string;
  summary: string;
  timestamp: string;
  status: "success" | "warning" | "info" | string;
}

export interface DashboardSummaryData {
  totalSources: number;
  totalChunks: number;
  ingestionJobs: number;
  successfulIngestions: number;
  failedIngestions: number;
  knowledgeQueries: number;
  emailDrafts: number;
  emailApprovals: number;
  pendingEmailReviews: number;
  meetingsAnalyzed: number;
  projectsCount: number;
  scopeChanges: number;
  telemetrySeries: DashboardTelemetryPoint[];
  recentActivity: RecentActivityItem[];
  providers: ProviderStatus[];
}
