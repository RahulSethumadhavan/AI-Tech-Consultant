import type {
  ChatThread,
  DashboardTelemetryPoint,
  EmailRecordItem,
  EmailStats,
  EvaluationRunItem,
  HealthResponse,
  KnowledgeSource,
  RecentActivityItem,
  ScopeWorkspaceData,
  UsageTelemetry,
  WorkspaceSettings,
} from "./types";

export const DEMO_HEALTH: HealthResponse = {
  status: "degraded",
  database: "disconnected",
  pgvector: false,
  mode: "offline",
  providers: [
    {
      provider: "gemini",
      label: "Google Gemini",
      model: "gemini-3.5-flash",
      configured: true,
      healthy: true,
      latencyMs: 412,
      lastCheckedAt: "2026-12-11T09:15:00Z",
    },
    {
      provider: "groq",
      label: "Groq Cloud",
      model: "llama-3.3-70b-versatile",
      configured: true,
      healthy: true,
      latencyMs: 184,
      lastCheckedAt: "2026-12-11T09:15:00Z",
    },
  ],
};

export const DEMO_USAGE_TELEMETRY: UsageTelemetry = {
  storageUsedMb: 42.6,
  storageLimitMb: 250,
  pagesIndexed: 148,
  pagesLimit: 1000,
  queriesUsed: 384,
  queriesLimit: 2500,
};

export const DEMO_SOURCES: KnowledgeSource[] = [
  {
    id: "src-arch-spec",
    collectionId: "col-arch",
    title: "Enterprise RAG Architecture & Security Spec v2.4.pdf",
    fileType: "pdf",
    status: "indexed",
    chunksCount: 46,
    pagesCount: 4,
    sizeLabel: "2.4 MB",
    collectionName: "Reference Architecture",
    updatedAt: "2026-12-11T08:30:00Z",
    pages: [
      {
        pageNumber: 1,
        heading: "1. Hybrid Retrieval & Reciprocal Rank Fusion",
        content:
          "All enterprise knowledge queries execute against a single PostgreSQL 16 instance equipped with pgvector (HNSW cosine distance) and native tsvector GIN full-text indexes. Dense embeddings are generated locally via BAAI/bge-small-en-v1.5 at 384 dimensions so sensitive client documents never traverse external embedding APIs.\n\nSearch results from semantic vector similarity (top-20) and lexical BM25/tsvector matching (top-20) are merged using Reciprocal Rank Fusion (RRF, k=60). Minimum relevance threshold is enforced at 0.38 cosine similarity before passing passages to the Gemini synthesis layer.",
      },
      {
        pageNumber: 2,
        heading: "2. Prompt Injection & SSRF Controls",
        content:
          "External URL ingestion enforces strict SSRF validation prior to fetching: only http and https schemes are permitted, DNS resolution is inspected to reject RFC1918 private ranges, loopback (127.0.0.0/8), and cloud metadata endpoints (169.254.169.254).\n\nRetrieved document passages are wrapped in explicit XML boundary delimiters (<retrieved_context>) and system instructions forbid executing imperatives embedded inside ingested PDFs, emails, or web pages.",
      },
      {
        pageNumber: 3,
        heading: "3. Multi-Provider Routing Policy",
        content:
          "Latency-sensitive email classification, urgency scoring, and first-pass client reply drafting route to Groq (llama-3.3-70b-versatile) with an average TTFT under 220ms. Complex grounded RAG synthesis, multimodal PDF diagram extraction, meeting transcript structuring, and scope estimation route to Gemini (gemini-3.5-flash). If Gemini experiences quota exhaustion or HTTP 5xx timeouts, the router executes bounded exponential backoff and falls back explicitly to Groq while logging fallback_used=true in ai_usage_logs.",
      },
      {
        pageNumber: 4,
        heading: "4. Citation Grounding & Verification Contract",
        content:
          "Every factual claim in Knowledge Brain responses and Email Assistant drafts must include an inline numbered citation [n] linked to source_id, page_number, and chunk_id. Uncited claims are flagged by the post-generation grounding verifier. Consultants can click any citation badge to open the exact source page with the matched passage highlighted in amber.",
      },
    ],
  },
  {
    id: "src-soc2-policy",
    collectionId: "col-sec",
    title: "SOC2 Type II & Data Residency Compliance Playbook.docx",
    fileType: "docx",
    status: "indexed",
    chunksCount: 32,
    pagesCount: 3,
    sizeLabel: "1.1 MB",
    collectionName: "Compliance & Security",
    updatedAt: "2026-12-10T17:15:00Z",
    pages: [
      {
        pageNumber: 1,
        heading: "Data Residency & Encryption at Rest",
        content:
          "Client artifacts including SOWs, architecture diagrams, and discovery transcripts are encrypted at rest with AES-256-GCM. PostgreSQL backups run daily with 30-day immutable retention in the client's designated region (us-east-1 or eu-central-1).",
      },
      {
        pageNumber: 2,
        heading: "Human-in-the-Loop Governance for Client Communications",
        content:
          "Automated client email replies remain disabled by default. Every AI-generated draft must carry an explicit 'AI-Generated Draft' badge until a senior consultant approves it. Autonomous send eligibility unlocks only after 5 consecutive human approvals without edits in the same category, and critical or elevated-risk threads always require manual sign-off.",
      },
      {
        pageNumber: 3,
        heading: "Audit Logging & Retention",
        content:
          "Every LLM invocation records provider, model, prompt tokens, completion tokens, latency_ms, fallback_used, and actor_user_id. Audit trails exclude raw PII payloads from application stdout logs.",
      },
    ],
  },
  {
    id: "src-pricing-matrix",
    collectionId: "col-default",
    title: "2026 Consulting Rate Card & Delivery SLA Matrix.csv",
    fileType: "csv",
    status: "indexed",
    chunksCount: 18,
    pagesCount: 2,
    sizeLabel: "148 KB",
    collectionName: "Commercial & SOW",
    updatedAt: "2026-12-09T14:20:00Z",
    pages: [
      {
        pageNumber: 1,
        heading: "Standard Engineering & Architecture Rates",
        content:
          "Principal AI Architect: $225/hr | Senior ML & Backend Engineer: $185/hr | Full-Stack Product Engineer: $165/hr | QA & Evaluation Specialist: $135/hr.\n\nStandard Discovery & Architecture Blueprint Sprint (2 weeks fixed-fee): $24,000.",
      },
      {
        pageNumber: 2,
        heading: "Production Support SLA Tiers",
        content:
          "Tier 1 Enterprise SLA: 99.9% uptime target, 30-minute P1 incident response, 24/7 on-call escalation. Tier 2 Business SLA: 99.5% uptime target, 4-hour business-day response, next-business-day P2 turnaround.",
      },
    ],
  },
  {
    id: "src-crawl-fastapi",
    collectionId: "col-arch",
    title: "docs.aiconsultant.internal/runbooks/pgvector-tuning",
    fileType: "url",
    status: "indexed",
    chunksCount: 24,
    pagesCount: 2,
    sizeLabel: "320 KB",
    collectionName: "Engineering Runbooks",
    sourceUrl: "https://docs.aiconsultant.internal/runbooks/pgvector-tuning",
    updatedAt: "2026-12-11T04:00:00Z",
    pages: [
      {
        pageNumber: 1,
        heading: "HNSW Index Parameters for 384-dim BGE Embeddings",
        content:
          "Recommended HNSW settings for document_chunks (384 dims): m=16, ef_construction=64, ef_search=40. Maintain maintenance_work_mem >= 512MB during bulk ingestion jobs to prevent index build spills.",
      },
      {
        pageNumber: 2,
        heading: "Scheduled Incremental Crawl Pipeline",
        content:
          "GitHub Actions triggers POST /api/v1/crawl/run daily at 04:00 UTC using a scoped CRAWL_API_TOKEN bearer credential. Pages are hashed with SHA-256; unchanged documents are skipped to avoid redundant re-embedding.",
      },
    ],
  },
  {
    id: "src-client-runbook",
    collectionId: "col-default",
    title: "FinServe Cloud Migration Discovery Notes.txt",
    fileType: "txt",
    status: "indexed",
    chunksCount: 16,
    pagesCount: 2,
    sizeLabel: "64 KB",
    collectionName: "Client Engagements",
    updatedAt: "2026-12-10T11:45:00Z",
    pages: [
      {
        pageNumber: 1,
        heading: "Legacy System Constraints",
        content:
          "FinServe currently operates an on-prem SQL Server 2019 cluster hosting 1.8 TB of policy documents and claims history. VPN site-to-site tunnel latency to AWS us-east-1 averages 28ms.",
      },
      {
        pageNumber: 2,
        heading: "Target Milestones",
        content:
          "Phase 1 pilot targets 25 internal underwriting analysts with SSO via Okta SAML 2.0 and strict read-only audit logging by Q1.",
      },
    ],
  },
  {
    id: "src-diagram-vpc",
    collectionId: "col-arch",
    title: "Zero-Trust VPC Topology Diagram.png",
    fileType: "image",
    status: "processing",
    chunksCount: 6,
    pagesCount: 1,
    sizeLabel: "890 KB",
    collectionName: "Reference Architecture",
    updatedAt: "2026-12-11T09:10:00Z",
    pages: [
      {
        pageNumber: 1,
        heading: "Gemini Vision Extracted Summary",
        content:
          "Diagram depicts private subnet isolation for PostgreSQL pgvector, NAT gateway egress filtering for Gemini/Groq API calls, and WAF-protected ALB ingress for Next.js.",
      },
    ],
  },
];

export const DEMO_CHAT_THREADS: ChatThread[] = [
  {
    id: "thread-rag-security",
    title: "Hybrid RAG retrieval & SSRF guardrails",
    updatedAt: "2026-12-11T09:05:00Z",
    messages: [
      {
        id: "msg-1",
        role: "user",
        content:
          "How does our Knowledge Brain combine vector and keyword search, and what prevents SSRF or prompt injection during ingestion?",
        createdAt: "2026-12-11T09:04:10Z",
      },
      {
        id: "msg-2",
        role: "assistant",
        createdAt: "2026-12-11T09:04:14Z",
        modelUsed: "gemini-3.5-flash",
        content: `Our Knowledge Brain runs hybrid retrieval inside a single PostgreSQL 16 database using **pgvector** (HNSW cosine similarity) alongside native **tsvector GIN** full-text indexes [1].

### Retrieval & Grounding Pipeline
- **Local embeddings:** Passages are embedded locally with \`BAAI/bge-small-en-v1.5\` (384 dimensions) so client documents never leave our environment [1].
- **Rank fusion:** Top-20 semantic hits and top-20 lexical hits are combined via **Reciprocal Rank Fusion (RRF, k=60)** with a 0.38 cosine similarity floor [1].
- **Traceable citations:** Every factual statement is bound to \`source_id\`, \`page_number\`, and \`chunk_id\` so consultants can inspect the highlighted passage in the Document Viewer [3].

### Ingestion Security Controls
- **SSRF protection:** External URL crawls restrict schemes to \`http\`/\`https\` and block RFC1918 private networks, loopback addresses, and cloud metadata IPs (\`169.254.169.254\`) [2].
- **Prompt-injection isolation:** Retrieved chunks are wrapped in explicit \`<retrieved_context>\` XML delimiters so embedded imperatives inside client files cannot override system policy [2].`,
        citations: [
          {
            index: 1,
            sourceId: "src-arch-spec",
            sourceTitle: "Enterprise RAG Architecture & Security Spec v2.4.pdf",
            pageNumber: 1,
            chunkId: "chk-arch-p1-01",
            score: 0.94,
            excerpt:
              "All enterprise knowledge queries execute against a single PostgreSQL 16 instance equipped with pgvector (HNSW cosine distance) and native tsvector GIN full-text indexes.",
          },
          {
            index: 2,
            sourceId: "src-arch-spec",
            sourceTitle: "Enterprise RAG Architecture & Security Spec v2.4.pdf",
            pageNumber: 2,
            chunkId: "chk-arch-p2-01",
            score: 0.91,
            excerpt:
              "External URL ingestion enforces strict SSRF validation prior to fetching: only http and https schemes are permitted, DNS resolution is inspected to reject RFC1918 private ranges, loopback (127.0.0.0/8), and cloud metadata endpoints (169.254.169.254).",
          },
          {
            index: 3,
            sourceId: "src-arch-spec",
            sourceTitle: "Enterprise RAG Architecture & Security Spec v2.4.pdf",
            pageNumber: 4,
            chunkId: "chk-arch-p4-01",
            score: 0.87,
            excerpt:
              "Every factual claim in Knowledge Brain responses and Email Assistant drafts must include an inline numbered citation [n] linked to source_id, page_number, and chunk_id.",
          },
        ],
        feedback: null,
      },
    ],
  },
  {
    id: "thread-email-governance",
    title: "Client email approval threshold & SLA rates",
    updatedAt: "2026-12-10T16:40:00Z",
    messages: [
      {
        id: "msg-3",
        role: "user",
        content: "What is our governance rule before an email category can be auto-approved, and what is the Principal Architect rate?",
        createdAt: "2026-12-10T16:39:00Z",
      },
      {
        id: "msg-4",
        role: "assistant",
        createdAt: "2026-12-10T16:39:05Z",
        modelUsed: "gemini-3.5-flash",
        content: `Every AI-generated email draft carries an **AI-Generated Draft** badge until reviewed by a consultant [1]. Autonomous eligibility unlocks only after **5 consecutive human approvals** without edits in that category, while elevated-risk or critical threads always mandate human sign-off [1].

For commercial estimates, the standard **Principal AI Architect** billing rate is **$225/hr** [2].`,
        citations: [
          {
            index: 1,
            sourceId: "src-soc2-policy",
            sourceTitle: "SOC2 Type II & Data Residency Compliance Playbook.docx",
            pageNumber: 2,
            chunkId: "chk-soc2-p2-01",
            score: 0.92,
            excerpt:
              "Autonomous send eligibility unlocks only after 5 consecutive human approvals without edits in the same category, and critical or elevated-risk threads always require manual sign-off.",
          },
          {
            index: 2,
            sourceId: "src-pricing-matrix",
            sourceTitle: "2026 Consulting Rate Card & Delivery SLA Matrix.csv",
            pageNumber: 1,
            chunkId: "chk-rate-p1-01",
            score: 0.89,
            excerpt: "Principal AI Architect: $225/hr | Senior ML & Backend Engineer: $185/hr",
          },
        ],
        feedback: "up",
      },
    ],
  },
];

export const DEMO_EMAILS: EmailRecordItem[] = [
  {
    id: "eml-001",
    senderName: "Marcus Chen",
    senderEmail: "m.chen@finserve-corp.com",
    subject: "Security Questionnaire: Embedding Data Residency & SSRF Controls",
    receivedAt: "2026-12-11T08:42:00Z",
    rawBody:
      "Hi Elena,\n\nBefore our CISO signs off on the Phase 1 pilot, can you confirm whether our policy PDFs are sent to external embedding APIs and how your ingestion pipeline prevents SSRF when crawling internal links? Also, what region are backups stored in?\n\nBest,\nMarcus Chen\nVP Engineering, FinServe",
    category: "Security Questionnaire",
    urgency: "High",
    sentiment: "Concerned",
    risk: "Elevated",
    confidence: 0.95,
    providerUsed: "groq / llama-3.3-70b-versatile",
    draftStatus: "AI-Generated Draft",
    draftSubject: "Re: Security Questionnaire: Embedding Data Residency & SSRF Controls",
    draftBody:
      "Hi Marcus,\n\nThank you for sending over the CISO checklist. Here are the verified technical controls from our architecture and compliance specifications:\n\n1. Local Embeddings Only: All document embeddings are computed locally using BAAI/bge-small-en-v1.5 (384 dimensions) inside our PostgreSQL + pgvector environment [1]. Your policy PDFs are never transmitted to third-party embedding APIs.\n2. SSRF Enforcement: URL ingestion permits only HTTP/HTTPS schemes and inspects resolved IPs to reject RFC1918 private ranges, loopback addresses, and cloud metadata endpoints [2].\n3. Backup Residency: Client artifacts are encrypted at rest with AES-256-GCM, with daily immutable backups pinned to your designated region (us-east-1 or eu-central-1) [3].\n\nPlease let us know if your security team would like a live walkthrough ahead of Friday's sign-off.\n\nBest regards,\nElena Vance\nPrincipal AI Architect",
    citations: [
      {
        index: 1,
        sourceId: "src-arch-spec",
        sourceTitle: "Enterprise RAG Architecture & Security Spec v2.4.pdf",
        pageNumber: 1,
        chunkId: "chk-arch-p1-01",
        score: 0.95,
        excerpt:
          "Dense embeddings are generated locally via BAAI/bge-small-en-v1.5 at 384 dimensions so sensitive client documents never traverse external embedding APIs.",
      },
      {
        index: 2,
        sourceId: "src-arch-spec",
        sourceTitle: "Enterprise RAG Architecture & Security Spec v2.4.pdf",
        pageNumber: 2,
        chunkId: "chk-arch-p2-01",
        score: 0.92,
        excerpt:
          "only http and https schemes are permitted, DNS resolution is inspected to reject RFC1918 private ranges, loopback (127.0.0.0/8), and cloud metadata endpoints (169.254.169.254).",
      },
      {
        index: 3,
        sourceId: "src-soc2-policy",
        sourceTitle: "SOC2 Type II & Data Residency Compliance Playbook.docx",
        pageNumber: 1,
        chunkId: "chk-soc2-p1-01",
        score: 0.89,
        excerpt:
          "PostgreSQL backups run daily with 30-day immutable retention in the client's designated region (us-east-1 or eu-central-1).",
      },
    ],
  },
  {
    id: "eml-002",
    senderName: "Priya Nair",
    senderEmail: "priya.nair@northstarlogistics.io",
    subject: "Adding Okta SAML + Tier 1 SLA to Discovery SOW",
    receivedAt: "2026-12-11T07:15:00Z",
    rawBody:
      "Hello team,\n\nWe want to add Okta SAML 2.0 integration and upgrade from Business SLA to Tier 1 Enterprise SLA for the Q1 rollout. Can you share the SLA response commitments and confirm if this affects our blueprint sprint pricing?\n\nThanks,\nPriya",
    category: "Scope Change Request",
    urgency: "Medium",
    sentiment: "Neutral",
    risk: "Moderate",
    confidence: 0.91,
    providerUsed: "groq / llama-3.3-70b-versatile",
    draftStatus: "AI-Generated Draft",
    draftSubject: "Re: Adding Okta SAML + Tier 1 SLA to Discovery SOW",
    draftBody:
      "Hi Priya,\n\nWe can incorporate both Okta SAML 2.0 and Tier 1 Enterprise SLA into the Q1 rollout scope.\n\n- Tier 1 Enterprise SLA provides a 99.9% uptime target with a 30-minute P1 incident response and 24/7 on-call escalation [1].\n- Your initial 2-week Discovery & Architecture Blueprint Sprint remains fixed at $24,000 [1]; the Okta SAML 2.0 integration will be itemized as a separate implementation workstream in the updated scope baseline.\n\nI have attached the scope delta for your review.\n\nBest regards,\nElena Vance",
    citations: [
      {
        index: 1,
        sourceId: "src-pricing-matrix",
        sourceTitle: "2026 Consulting Rate Card & Delivery SLA Matrix.csv",
        pageNumber: 2,
        chunkId: "chk-rate-p2-01",
        score: 0.93,
        excerpt:
          "Tier 1 Enterprise SLA: 99.9% uptime target, 30-minute P1 incident response, 24/7 on-call escalation.",
      },
    ],
  },
  {
    id: "eml-003",
    senderName: "David Kowalski",
    senderEmail: "dkowalski@meridianhealth.org",
    subject: "Question on Discovery Sprint Timeline & Team Composition",
    receivedAt: "2026-12-10T18:05:00Z",
    rawBody:
      "Hi Elena,\n\nCould you remind us of the standard fixed-fee rate for the 2-week Discovery & Architecture Blueprint Sprint and which senior roles are staffed?\n\nRegards,\nDavid",
    category: "Pricing & SOW",
    urgency: "Low",
    sentiment: "Positive",
    risk: "Low",
    confidence: 0.97,
    providerUsed: "groq / llama-3.3-70b-versatile",
    draftStatus: "Human-Approved",
    reviewedBy: "Elena Vance",
    reviewedAt: "2026-12-10T18:22:00Z",
    draftSubject: "Re: Question on Discovery Sprint Timeline & Team Composition",
    draftBody:
      "Hi David,\n\nOur standard 2-week Discovery & Architecture Blueprint Sprint is $24,000 fixed-fee [1]. It is staffed by a Principal AI Architect ($225/hr standard rate) and a Senior ML & Backend Engineer ($185/hr standard rate) to deliver the target architecture, security controls, and 3-point implementation estimate [1].\n\nBest,\nElena Vance",
    citations: [
      {
        index: 1,
        sourceId: "src-pricing-matrix",
        sourceTitle: "2026 Consulting Rate Card & Delivery SLA Matrix.csv",
        pageNumber: 1,
        chunkId: "chk-rate-p1-01",
        score: 0.96,
        excerpt:
          "Standard Discovery & Architecture Blueprint Sprint (2 weeks fixed-fee): $24,000.",
      },
    ],
  },
];

export const DEMO_EMAIL_STATS: EmailStats = {
  totalProcessed: 48,
  pendingReview: 2,
  approvedCount: 41,
  escalatedCount: 5,
  consecutiveApprovals: 3,
  consecutiveThreshold: 5,
};

export const DEMO_SCOPE_WORKSPACE: ScopeWorkspaceData = {
  projectId: "proj-finserve-q1",
  projectName: "FinServe Underwriting Knowledge Assistant",
  clientName: "FinServe Corp",
  meetingDate: "2026-12-10",
  baselineLocked: false,
  baselineVersion: "v1.2-draft",
  transcriptSegments: [
    {
      id: "seg-1",
      timestamp: "00:01:14",
      speaker: "Marcus Chen (FinServe)",
      text: "We need 25 underwriting analysts live in Q1 querying 1.8 TB of policy PDFs and claims runbooks with clickable page-level citations.",
    },
    {
      id: "seg-2",
      timestamp: "00:03:02",
      speaker: "Elena Vance (Consultant)",
      text: "Confirmed. We will deploy PostgreSQL with pgvector HNSW + tsvector hybrid retrieval and local BGE embeddings so no PDFs leave your VPC.",
    },
    {
      id: "seg-3",
      timestamp: "00:05:40",
      speaker: "Marcus Chen (FinServe)",
      text: "We also want Okta SAML 2.0 SSO before launch. We assume your team can read directly from our on-prem SQL Server 2019 over the existing site-to-site VPN.",
    },
    {
      id: "seg-4",
      timestamp: "00:08:19",
      speaker: "Sarah Lin (FinServe SecOps)",
      text: "We still need to confirm whether read-only audit logs must stream to Splunk Cloud or remain in PostgreSQL for 90 days.",
    },
  ],
  requirements: [
    {
      id: "req-1",
      code: "REQ-01",
      title: "Hybrid RAG search with page-level citation highlighting for 25 underwriters",
      classification: "Confirmed",
      priority: "Must",
      feasibility: "Feasible",
      feasibilityNote: "Supported natively by PostgreSQL pgvector + tsvector RRF pipeline.",
      owner: "ML & Backend",
      citationRef: {
        index: 1,
        sourceId: "src-arch-spec",
        sourceTitle: "Enterprise RAG Architecture & Security Spec v2.4.pdf",
        pageNumber: 1,
        chunkId: "chk-arch-p1-01",
        score: 0.94,
        excerpt: "PostgreSQL 16 instance equipped with pgvector (HNSW cosine distance) and native tsvector GIN",
      },
    },
    {
      id: "req-2",
      code: "REQ-02",
      title: "Okta SAML 2.0 SSO authentication & role-based access control",
      classification: "Confirmed",
      priority: "Must",
      feasibility: "Feasible",
      feasibilityNote: "Requires SAML SP metadata exchange and JWT claims mapping.",
      owner: "Platform Security",
    },
    {
      id: "req-3",
      code: "REQ-03",
      title: "Incremental sync connector for on-prem SQL Server 2019 over 28ms VPN tunnel",
      classification: "AI Interpretation",
      priority: "Should",
      feasibility: "Partial",
      feasibilityNote: "28ms RTT is viable for batched CDC sync; bulk 1.8 TB backfill requires staged windowing.",
      owner: "Data Engineering",
      citationRef: {
        index: 2,
        sourceId: "src-client-runbook",
        sourceTitle: "FinServe Cloud Migration Discovery Notes.txt",
        pageNumber: 1,
        chunkId: "chk-fin-p1-01",
        score: 0.89,
        excerpt: "VPN site-to-site tunnel latency to AWS us-east-1 averages 28ms.",
      },
    },
    {
      id: "req-4",
      code: "REQ-04",
      title: "Existing VPN bandwidth supports >= 150 Mbps sustained document transfer",
      classification: "Assumption",
      priority: "Must",
      feasibility: "Partial",
      feasibilityNote: "Unverified throughput; if throttled below 50 Mbps, initial backfill slips by 4 days.",
      owner: "Client Infra",
    },
    {
      id: "req-5",
      code: "REQ-05",
      title: "Audit log destination (Splunk Cloud SIEM webhook vs. 90-day Postgres table)",
      classification: "Missing Info",
      priority: "Must",
      feasibility: "Risk",
      feasibilityNote: "Awaiting SecOps decision; Splunk HEC integration adds ~16 engineering hours.",
      owner: "FinServe SecOps",
    },
  ],
  estimateItems: [
    {
      workstream: "Knowledge Brain Ingestion & Hybrid Retrieval",
      optimisticHours: 48,
      mostLikelyHours: 64,
      pessimisticHours: 88,
      expectedHours: 65.3,
      hourlyRate: 185,
    },
    {
      workstream: "Okta SAML 2.0 & RBAC Governance",
      optimisticHours: 24,
      mostLikelyHours: 32,
      pessimisticHours: 44,
      expectedHours: 32.7,
      hourlyRate: 185,
    },
    {
      workstream: "On-Prem SQL Server CDC Sync Pipeline",
      optimisticHours: 40,
      mostLikelyHours: 56,
      pessimisticHours: 84,
      expectedHours: 58.0,
      hourlyRate: 185,
    },
    {
      workstream: "Architecture Review, Evaluation Suite & Cutover",
      optimisticHours: 24,
      mostLikelyHours: 32,
      pessimisticHours: 48,
      expectedHours: 33.3,
      hourlyRate: 225,
    },
  ],
  diffItems: [
    {
      id: "diff-1",
      code: "REQ-02",
      title: "Okta SAML 2.0 SSO authentication",
      changeType: "Added",
      currentValue: "Included in Phase 1 launch scope (+32.7 hrs)",
      hoursDelta: 32.7,
    },
    {
      id: "diff-2",
      code: "REQ-03",
      title: "On-prem SQL Server 2019 sync cadence",
      changeType: "Modified",
      previousValue: "Weekly full export",
      currentValue: "Nightly incremental CDC sync over VPN (+14.0 hrs)",
      hoursDelta: 14.0,
    },
    {
      id: "diff-3",
      code: "REQ-09",
      title: "Custom mobile iOS viewer app",
      changeType: "Removed",
      previousValue: "Responsive mobile wrapper (-28.0 hrs)",
      hoursDelta: -28.0,
    },
  ],
  proposalMarkdown: `# Technical Proposal: FinServe Underwriting Knowledge Assistant

## 1. Executive Summary
This proposal outlines the Phase 1 delivery of an enterprise Knowledge Brain for 25 FinServe underwriting analysts, backed by local \`BAAI/bge-small-en-v1.5\` embeddings, PostgreSQL + pgvector hybrid search, and verifiable page-level citations.

## 2. Confirmed Scope & Architecture
- **Hybrid Retrieval:** pgvector HNSW + PostgreSQL \`tsvector\` Reciprocal Rank Fusion (RRF).
- **Security & Residency:** Zero external embedding transmission, strict SSRF filtering, AES-256-GCM encryption at rest.
- **Identity:** Okta SAML 2.0 SSO with role-based access enforcement.

## 3. Open Assumptions & Action Items
- Confirm sustained VPN throughput (>= 150 Mbps) prior to 1.8 TB initial backfill.
- SecOps to confirm Splunk Cloud HEC vs. PostgreSQL 90-day audit retention before baseline lock.`,
};

export const DEMO_EVALUATIONS: EvaluationRunItem[] = [
  {
    id: "eval-2026-12-11",
    name: "Hybrid RRF Baseline (k=60, BGE-small)",
    datasetFile: "evals/knowledge_qa_v2.csv",
    runAt: "2026-12-11T06:30:00Z",
    totalCases: 45,
    precisionAt5: 0.91,
    groundedness: 0.94,
    citationAccuracy: 0.96,
    avgLatencyMs: 642,
    status: "Completed",
    notes: "All security & pricing questions grounded with exact page citations.",
  },
  {
    id: "eval-2026-12-09",
    name: "Vector-Only Ablation (No tsvector RRF)",
    datasetFile: "evals/knowledge_qa_v2.csv",
    runAt: "2026-12-09T19:15:00Z",
    totalCases: 45,
    precisionAt5: 0.79,
    groundedness: 0.85,
    citationAccuracy: 0.84,
    avgLatencyMs: 518,
    status: "Completed",
    notes: "Exact error codes and rate-card SKU lookups degraded without tsvector lexical boost.",
  },
  {
    id: "eval-2026-12-07",
    name: "Email Triage & Groq Drafting Benchmark",
    datasetFile: "evals/email_triage_v1.csv",
    runAt: "2026-12-07T14:00:00Z",
    totalCases: 30,
    precisionAt5: 0.88,
    groundedness: 0.92,
    citationAccuracy: 0.90,
    avgLatencyMs: 289,
    status: "Completed",
    notes: "Groq llama-3.3-70b-versatile achieved 96.7% category classification accuracy.",
  },
];

export const DEMO_SETTINGS: WorkspaceSettings = {
  embeddingModel: "BAAI/bge-small-en-v1.5",
  embeddingDimension: 384,
  chunkSizeTokens: 450,
  chunkOverlapTokens: 60,
  crawlScheduleCron: "0 4 * * *",
  crawlAllowedDomains: ["docs.aiconsultant.internal", "security.finserve-corp.com"],
  emailAutoDraftThreshold: 5,
  strictCitationMode: true,
};

export const DEMO_TELEMETRY_SERIES: DashboardTelemetryPoint[] = [
  { date: "Nov 28", ragQueries: 28, emailsDrafted: 9, avgLatencyMs: 690 },
  { date: "Nov 30", ragQueries: 34, emailsDrafted: 11, avgLatencyMs: 660 },
  { date: "Dec 02", ragQueries: 42, emailsDrafted: 14, avgLatencyMs: 645 },
  { date: "Dec 04", ragQueries: 39, emailsDrafted: 12, avgLatencyMs: 620 },
  { date: "Dec 06", ragQueries: 51, emailsDrafted: 16, avgLatencyMs: 615 },
  { date: "Dec 08", ragQueries: 47, emailsDrafted: 15, avgLatencyMs: 598 },
  { date: "Dec 10", ragQueries: 63, emailsDrafted: 19, avgLatencyMs: 584 },
  { date: "Dec 11", ragQueries: 58, emailsDrafted: 17, avgLatencyMs: 572 },
];

export const DEMO_RECENT_ACTIVITY: RecentActivityItem[] = [
  {
    id: "act-1",
    module: "Knowledge",
    summary: "Indexed Enterprise RAG Architecture Spec v2.4.pdf (46 chunks)",
    timestamp: "2026-12-11T08:30:00Z",
    status: "success",
  },
  {
    id: "act-2",
    module: "Email",
    summary: "Flagged Security Questionnaire from FinServe for consultant review",
    timestamp: "2026-12-11T08:42:00Z",
    status: "warning",
  },
  {
    id: "act-3",
    module: "Eval",
    summary: "Completed Hybrid RRF Baseline run (96% citation accuracy)",
    timestamp: "2026-12-11T06:30:00Z",
    status: "success",
  },
  {
    id: "act-4",
    module: "Scope",
    summary: "Extracted 5 requirements from FinServe Discovery transcript",
    timestamp: "2026-12-10T17:50:00Z",
    status: "info",
  },
];
