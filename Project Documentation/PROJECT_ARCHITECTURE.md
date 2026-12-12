# Project Architecture

## 1. Overall Application Architecture

```mermaid
flowchart TD
    User["User Browser"] -->|"Opens Web App"| Frontend["Next.js 15 Frontend (Port 3000)"]
    GHA["GitHub Actions Daily Timer"] -->|"Triggers Crawl with Crawl Token"| Backend["FastAPI Backend Server (/api/v1, Port 8000)"]
    Frontend -->|"Sends API Requests + Login Token"| Backend

    subgraph CoreBackend["Inside the FastAPI Backend"]
        Backend --> Security["Security Layer (Login JWT, Password Hash, Safe URL Check)"]
        Backend --> Task1["Task 1: Knowledge Brain (Docs, Search & Q&A)"]
        Backend --> Task2["Task 2: Email Assistant (Sort, Draft & Human Review)"]
        Backend --> Task3["Task 3: Meeting to Scope (Requirements, Estimates & Proposals)"]
        Backend --> Admin["Dashboard, Evaluations & Settings"]

        Task1 --> SharedSearch["Shared Knowledge Search Engine (Meaning + Keywords)"]
        Task2 --> SharedSearch
        Task3 --> SharedSearch

        Task1 --> AIRouter["Smart AI Router (Retries + Automatic Backup)"]
        Task2 --> AIRouter
        Task3 --> AIRouter
        Task1 --> Embedder["Local Text-to-Numbers Engine (BAAI/bge-small-en-v1.5)"]
    end

    AIRouter -->|"Main: RAG, Image Reading, Scope | Backup: Email"| Gemini["Google Gemini AI (gemini-3.5-flash)"]
    AIRouter -->|"Main: Fast Email Sort & Draft | Backup: RAG, Scope"| Groq["Groq AI (llama-3.3-70b-versatile)"]
    Task1 -->|"Safe Web Crawl"| Websites["Public Websites & XML Sitemaps"]
    Task1 -->|"Saves Uploaded Files"| Disk["Local Disk Storage (backend/storage/knowledge)"]
    SharedSearch --> DB[("PostgreSQL 16 + pgvector Database (Port 5432)")]
    CoreBackend --> DB
```

## 2. Frontend and Backend Communication

```mermaid
flowchart LR
    UI["App Pages (Dashboard, Knowledge, Emails, Scope, Evals, Settings)"] --> Cache["TanStack React Query (Loads & Caches Data)"]
    Cache --> Client["API Helper (frontend/src/lib/api.ts)"]
    Client --> HasToken{"Login Token Saved in Browser?"}
    HasToken -->|"Yes"| AddAuth["Attach Bearer Login Token"]
    HasToken -->|"No"| NoAuth["Send Request Without Token"]
    AddAuth --> SendReq["Send HTTP Request to /api/v1"]
    NoAuth --> SendReq

    SendReq -->|"Backend Online"| Gate["FastAPI Checks Allowed Origin (CORS) & Adds Request ID"]
    Gate --> Router["Match Endpoint Route"]
    Router --> CheckAuth{"Permission Valid?"}
    CheckAuth -->|"No"| Error401["Return Error 401 / 403"]
    CheckAuth -->|"Yes"| RunLogic["Run Python Service & Query PostgreSQL"]
    RunLogic -->|"Success (JSON or DOCX/PDF File)"| FormatData["Convert Data Format for UI"]
    FormatData --> UI

    SendReq -->|"Backend Offline"| OfflineMode["Switch to Offline Preview Mode (Sample Data + Warning Banner)"]
    OfflineMode --> UI
```

## 3. Task 1 – Knowledge Brain Workflow

```mermaid
flowchart TD
    subgraph StepA["Part A: Adding & Indexing Knowledge"]
        Upload["Upload File (PDF, Word, Text, CSV, Image) OR Enter Website / Sitemap URL"] --> SafeCheck["Check File Size/Type & Block Unsafe Internal URLs"]
        SafeCheck --> DupCheck["Check File Fingerprint (SHA-256) to Skip Duplicates"]
        DupCheck -->|"New or Updated"| Extract["Extract Clean Text (PDF Pages, HTML, or Gemini Vision for Images)"]
        Extract --> SavePages["Save Exact Pages (Used Later for Citation Jumping)"]
        SavePages --> Split["Split Text into Overlapping Chunks (1000 Chars, 150 Overlap)"]
        Split --> MakeVec["Turn Chunks into 384-Number Vectors Locally"]
        MakeVec --> SaveDB[("Save Chunks, Vectors & Keyword Index in PostgreSQL")]
    end

    subgraph StepB["Part B: Asking Questions & Verifying Answers"]
        Ask["User Asks a Question"] --> SaveQ["Save Question in Chat History"]
        SaveQ --> Search["Search Chunks by Meaning (pgvector) + Keywords (tsvector)"]
        Search --> Enough{"Relevant Evidence Found?"}
        Enough -->|"No"| Escalate["Refuse to Guess + Create Escalation Ticket for Human Review"]
        Enough -->|"Yes"| Wrap["Wrap Evidence in Safety Tags (Prevents Prompt Injection)"]
        Wrap --> AskAI["Ask Gemini (or Groq Backup) to Answer Using ONLY This Evidence"]
        AskAI --> CheckCite{"Do Citations Match Real Chunks?"}
        CheckCite -->|"No or Empty"| Escalate
        CheckCite -->|"Yes"| SaveAns["Save Answer + Verified Citations [1], [2]"]
        SaveAns --> ShowUI["User Clicks [1] to Jump & Highlight Exact Source Page"]
    end
```

## 4. Task 2 – Email Assistant Workflow

```mermaid
flowchart TD
    InEmail["Client Email Arrives (Form Input OR .eml/.txt Upload)"] --> ReadEmail["Parse Sender, Subject & Clean Message Body"]
    ReadEmail --> SaveEmail["Save Email in Database (Status: New)"]
    SaveEmail --> SafeWrap["Wrap Email Text in Safety Tags"]
    SafeWrap --> SortAI["AI Sorter (Groq Main, Gemini Backup)"]
    SortAI --> SaveSort["Save Category (8 Types), Urgency, Sentiment & Risk Level"]

    SaveSort --> FindDocs["Search Shared Knowledge Brain for Matching Answers (Top 6)"]
    FindDocs --> WriteAI["AI Writer (Groq Main, Gemini Backup) Drafts Cited Reply"]
    WriteAI --> CheckDraft["Safety Check: Verify Citations & Flag Unauthorized Promises"]
    CheckDraft --> SaveDraft["Save AI Draft v1 (Never Sent Automatically)"]
    SaveDraft --> AgentScreen["Support Agent Reviews in Email Workspace (/emails)"]

    AgentScreen --> Edit["Edit & Save Draft"]
    AgentScreen --> Regen["Regenerate Fresh Draft"]
    AgentScreen --> Feedback["Record Quality Feedback"]
    AgentScreen --> Reject["Reject Draft (Resets Approval Streak to 0)"]
    AgentScreen --> Escalate["Escalate to Specialist (Creates Escalation Ticket)"]
    AgentScreen --> Approve["Approve Draft (Human-Approved, +1 to Category Streak)"]

    Edit --> AgentScreen
    Regen --> AgentScreen
    Approve --> FinalState["Audit Saved (External Auto-Send Always Disabled)"]
```

## 5. Task 3 – Meeting to Scope Workflow

```mermaid
flowchart TD
    CallNotes["Discovery Call Transcript (Paste Text OR Upload .txt/.md/.docx/.pdf)"] --> SplitLines["Split Transcript into Speaker Turns"]
    SplitLines --> Project["Create or Open Consulting Project"]
    Project --> ExtractAI["AI Architect (Gemini Main, Groq Backup) Analyzes Call"]
    ExtractAI --> FourBuckets["Sort Requirements by Certainty: Confirmed | AI Interpretation | Assumption | Missing Info"]
    FourBuckets --> SaveMeeting["Save Meeting Summary & Transcript"]

    SaveMeeting --> CheckKB["Check Each Requirement Against Shared Knowledge Brain"]
    CheckKB --> FeasAI["AI Checks If Feature Is Supported (Gemini Main, Groq Backup)"]
    FeasAI --> EmptyRule{"Were Search Results Empty?"}
    EmptyRule -->|"Yes"| MarkClarify["Force Status: Needs Clarification (Never Assume Impossible)"]
    EmptyRule -->|"No"| SetStatus["Label: Out-of-the-Box | Partial with Limits | Custom Dev | Needs Clarification"]

    MarkClarify --> SaveReq["Save Requirements & Supporting Citations"]
    SetStatus --> SaveReq

    SaveReq --> Estimate["Calculate 3-Point PERT Hours: (Optimistic + 4 x Likely + Pessimistic) / 6"]
    Estimate --> WriteProp["AI Writes Proposal Document (Labeled AI-Assisted)"]
    WriteProp --> SaveVer["Save Draft Scope Version (v1.0-draft)"]

    SaveVer --> UserChoice["Consultant Actions (/scope)"]
    UserChoice --> Lock["Lock Approved Baseline (Prevents Accidental Overwrites)"]
    UserChoice --> Diff["Compare Follow-Up Call (Shows Added, Modified, Removed & Hour Delta)"]
    UserChoice --> Export["Download Formatted Word (.docx) or PDF (.pdf) Proposal"]
```

## 6. Shared Knowledge Brain API Architecture

```mermaid
flowchart LR
    Task1["Task 1: Knowledge Brain Q&A"] -->|"Asks Question"| Engine["Shared Retrieval Engine (retrieve_evidence)"]
    Task2["Task 2: Email Assistant"] -->|"Looks Up Policy & How-To Docs"| Engine
    Task3["Task 3: Meeting to Scope"] -->|"Checks Feature Feasibility"| Engine

    Engine --> VecQuery["Turn Query into Numbers Locally"]
    Engine --> WordQuery["Turn Query into Search Words"]

    VecQuery --> VecSearch["Meaning Search (pgvector Cosine Distance)"]
    WordQuery --> KwSearch["Keyword Search (PostgreSQL Full-Text)"]

    VecSearch --> Combine["Combine & Rank Both Lists (Reciprocal Rank Fusion)"]
    KwSearch --> Combine
    Combine --> TitleBoost["Boost Results Whose Title or Heading Matches Query"]
    TitleBoost --> Return["Return Top Matching Chunks (Text, Source Title, Page Number, URL, Score)"]

    Return --> Task1
    Return --> Task2
    Return --> Task3
```

## 7. Database and External Service Connections

```mermaid
flowchart TD
    API["FastAPI Backend Services"] --> AsyncDB["Async Database Driver (asyncpg)"]
    Migrations["Alembic Schema Migrations"] --> SyncDB["Sync Database Driver (psycopg)"]

    AsyncDB --> Postgres[("PostgreSQL 16 + pgvector Database")]
    SyncDB --> Postgres

    subgraph StoredData["26 Database Tables Organized by Module"]
        D1["Users & Collections: users, collections"]
        D2["Knowledge Documents: sources, document_pages, document_chunks, ingestion_jobs"]
        D3["Sitemap Sync: sitemap_sources, sitemap_articles, sitemap_sync_runs"]
        D4["Chat & Escalations: conversations, messages, citations, escalations"]
        D5["Email Workflow: email_records, email_classifications, email_drafts, email_approvals, email_feedback"]
        D6["Project Scoping: projects, meetings, requirements, estimates, scope_versions, scope_changes"]
        D7["Monitoring & Tests: ai_usage_logs, evaluation_runs"]
    end

    Postgres --- StoredData

    API -->|"Deep Reasoning & Vision OCR"| GeminiAPI["External Service: Google Gemini API"]
    API -->|"Fast Email Sorting & Drafting"| GroqAPI["External Service: Groq API"]
    API -->|"Safe Web Crawling (httpx)"| WebSites["External Websites & XML Sitemaps"]
    API -->|"Local Vector Embeddings"| ModelCache["Local Model Cache (BAAI/bge-small-en-v1.5)"]
    API -->|"Read & Save Uploaded Files"| LocalStorage["Local Folder (backend/storage/knowledge)"]
```
