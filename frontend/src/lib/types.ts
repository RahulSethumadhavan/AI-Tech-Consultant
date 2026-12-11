export type ProviderName = "gemini" | "groq";

export interface ProviderStatus {
  provider: ProviderName;
  label: string;
  model: string;
  configured: boolean;
  healthy: boolean;
  latencyMs: number | null;
  lastCheckedAt: string;
  errorMessage?: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded" | "offline";
  database: "connected" | "disconnected";
  pgvector: boolean;
  providers: ProviderStatus[];
  mode: "live" | "demo";
}

export interface AuthUser {
  id: string;
  email: string;
  fullName: string;
  role: "admin" | "consultant" | "viewer";
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: AuthUser;
}

// --- Knowledge Brain Types ---
export type SourceFileType = "pdf" | "docx" | "url" | "csv" | "txt" | "image";
export type SourceIndexStatus = "indexed" | "processing" | "failed";

export interface DocumentPageData {
  pageNumber: number;
  heading: string;
  content: string;
}

export interface KnowledgeSource {
  id: string;
  title: string;
  fileType: SourceFileType;
  status: SourceIndexStatus;
  chunksCount: number;
  pagesCount: number;
  sizeLabel: string;
  collectionName: string;
  sourceUrl?: string;
  updatedAt: string;
  pages: DocumentPageData[];
}

export interface CitationItem {
  index: number;
  sourceId: string;
  sourceTitle: string;
  pageNumber: number;
  chunkId: string;
  score: number;
  excerpt: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  modelUsed?: string;
  citations?: CitationItem[];
  feedback?: "up" | "down" | null;
}

export interface ChatThread {
  id: string;
  title: string;
  updatedAt: string;
  messages: ChatMessage[];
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
export type EmailCategory =
  | "Presales Inquiry"
  | "Architecture Review"
  | "Security Questionnaire"
  | "Scope Change Request"
  | "Incident Escalation"
  | "Pricing & SOW"
  | "Timeline Update"
  | "General Advisory";

export type UrgencyLevel = "Low" | "Medium" | "High" | "Critical";
export type SentimentType = "Positive" | "Neutral" | "Concerned" | "Frustrated";
export type RiskLevel = "Low" | "Moderate" | "Elevated";
export type DraftStatus = "AI-Generated Draft" | "Human-Approved" | "Rejected" | "Escalated";

export interface EmailRecordItem {
  id: string;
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
  draftStatus: DraftStatus;
  draftSubject: string;
  draftBody: string;
  citations: CitationItem[];
  reviewedBy?: string;
  reviewedAt?: string;
  feedbackNotes?: string;
}

export interface EmailStats {
  totalProcessed: number;
  pendingReview: number;
  approvedCount: number;
  escalatedCount: number;
  consecutiveApprovals: number;
  consecutiveThreshold: number;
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
  priority: "Must" | "Should" | "Could";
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

export interface ScopeWorkspaceData {
  projectId: string;
  projectName: string;
  clientName: string;
  meetingDate: string;
  baselineLocked: boolean;
  baselineVersion: string;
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
  module: "Knowledge" | "Email" | "Scope" | "Eval";
  summary: string;
  timestamp: string;
  status: "success" | "warning" | "info";
}
