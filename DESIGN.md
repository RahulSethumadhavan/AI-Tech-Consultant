# Design System — AI Tech Consultant

**Design Direction:** Enterprise B2B SaaS (**Unslop Discipline** + **Denser AI Knowledge Base 3-Panel Layout**)  
**Target:** High-density, verifiable operational workspace for technical consultants.

---

## 1. Design Philosophy: Unslop + Denser AI

1. **Strict Visual Restraint ("Unslop"):**
   - **Zero** decorative purple gradients, glowing cards, blurred ambient blobs, or glassmorphic marketing hero panels.
   - **Zero** emojis used as UI icons. Use **Lucide React** icons exclusively (`16px` or `18px`, stroke width `1.5`).
   - **Zero** hype copy, exclamation marks in operational chrome, or inflated typography weights (`700`/`800`/`900`). Only weights `400`, `500`, and `600` are permitted.
   - **Sentence case** everywhere across navigation, headings, buttons, table headers, and status pills.
   - **Hairline crispness:** Separation comes from `1px solid #E2E8F0` borders and intentional `#F8FAFC` vs `#FFFFFF` elevation shifts rather than heavy drop shadows.
2. **Evidence-First Workspace (Denser AI Reference):**
   - Every AI output must remain visually anchored to verifiable evidence: numbered `[n]` citations in Knowledge Brain, supporting KB citations and explicit `"AI-Generated Draft"` vs `"Human-Approved"` state pills in Email Assistant, and `Confirmed` / `AI Interpretation` / `Assumption` / `Missing Info` provenance tags in Meeting & Scope.

---

## 2. Color Tokens

### 2.1 Core Palette (Required Tokens)

| Token Name | Hex | Role & Usage Rules |
| --- | --- | --- |
| `primary` | `#2563EB` | Primary CTA buttons, active sidebar indicator, user chat bubble fill, inline citation badge fill, active tab underline |
| `primary-hover` | `#1D4ED8` | Hover/pressed state for `#2563EB` primary buttons and interactive links |
| `background` | `#F8FAFC` | Application canvas background, Document Viewer outer frame, muted table header fill |
| `surface` | `#FFFFFF` | Elevated cards, left/right side panels, modals, inputs, Document Viewer paper sheet |
| `text-primary` | `#0F172A` | Primary headings, body copy, table cell values, paper sheet text |
| `text-secondary` | `#64748B` | Captions, metadata labels, secondary navigation items, chunk/page telemetry |
| `border` | `#E2E8F0` | `1px` hairline dividers between panels, cards, table rows, inputs, and toolbars |
| `success` | `#16A34A` | Ready/indexed source dots, `Human-Approved` state, `Confirmed` requirement badge, healthy provider status |
| `warning` | `#D97706` | Processing/re-indexing dots, `Assumption` badge, medium/high urgency alerts, fallback-active indicator |
| `error` | `#DC2626` | Failed ingestion dots, `Missing Info` badge, critical urgency/risk flags, SSRF/validation errors |

### 2.2 Supporting Surface & Evidence Tokens

| Token Name | Hex | Role & Usage Rules |
| --- | --- | --- |
| `assistant-surface` | `#F1F5F9` | Knowledge Brain assistant markdown response card background |
| `citation-highlight` | `#FEF08A` | Amber passage highlight inside the Document Viewer white paper sheet (`#FFFFFF`) on citation click |

---

## 3. Typography

### 3.1 Font Families

- **UI & Long-Form Prose:** `Inter` (`sans-serif`) — clean legibility at dense B2B data sizes.
- **Numeric Telemetry, Metadata & Code:** `JetBrains Mono` (`monospace`) with `font-variant-numeric: tabular-nums` on all KPIs, page counters, chunk counts, confidence percentages, latency metrics, cost/hour estimates, and timestamps.

### 3.2 Type Ramp & Weights

Only weights **`400` (Regular)**, **`500` (Medium)**, and **`600` (Semibold)** are used. All headings use **sentence case**.

| Role | Font | Size / Line Height | Weight | Tracking |
| --- | --- | --- | --- | --- |
| Page Title (Header) | Inter | `18px / 24px` | `600` | `-0.01em` |
| Section Heading | Inter | `15px / 22px` | `600` | `-0.005em` |
| Card / Panel Title | Inter | `14px / 20px` | `600` | `0` |
| Body / Chat Message | Inter | `14px / 22px` | `400` | `0` |
| UI Control / Label | Inter | `13px / 18px` | `500` | `0` |
| Table Cell / Secondary Meta | Inter | `12px / 16px` | `400` / `500` | `0` |
| KPI Figure | JetBrains Mono | `24px / 32px` | `600` | `tabular-nums` |
| Mono Meta / Page Counter / Code | JetBrains Mono | `12px / 16px` | `400` / `500` | `tabular-nums` |

---

## 4. Spacing Scale (Strict 4px Grid)

Every margin, padding, gap, and structural offset must resolve to a multiple of **`4px`**.

| Token | Value | Primary Application |
| --- | --- | --- |
| `space-1` | `4px` | Icon-to-label tight gaps, inline badge padding, citation pill spacing |
| `space-2` | `8px` | Compact button groups, source row vertical padding, form label-to-input gap |
| `space-3` | `12px` | Table cell padding, panel toolbar padding, chat action bar spacing |
| `space-4` | `16px` | Standard card padding, panel internal gutter, grid gap between KPI cards |
| `space-5` | `20px` | Dialog body padding, viewer sheet horizontal margin |
| `space-6` | `24px` | Route section vertical spacing, wide card internal padding |
| `space-8` | `32px` | Document paper sheet internal padding, empty state vertical rhythm |
| `space-10` | `40px` | Slim vertical utility rail width (`40px`), standard top bar height step |
| `space-12` | `48px` | App shell header height (`48px`–`56px`), major section separation |
| `space-16` | `64px` | Collapsed sidebar width (`64px`) |

---

## 5. Nested Border Radii

Radii follow strict concentric nesting (`innerRadius = outerRadius - padding`) so nested elements never look bulbous or mismatched:

| Layer | Radius | Examples |
| --- | --- | --- |
| **Outer Containers & Modals** | `12px` | Dialogs, assistant welcome card, primary Dashboard chart container, Document Viewer paper frame |
| **Cards & Panels** | `8px` | KPI stat cards, `#F1F5F9` assistant message cards, `#2563EB` user bubbles, email queue items, composer box |
| **Interactive Controls & Inputs** | `6px` | Buttons, text inputs, selects, source list rows, table filter pills, tooltips |
| **Compact Tags & Checkboxes** | `4px` | Status/category badges, checkboxes, code spans, `#FEF08A` passage highlight spans |
| **Circular Indicators ONLY** | `9999px` | Source status dots (`8px`), inline citation badges (`[1]`, `[2]` at `18px–20px`) |

---

## 6. Three-Panel Knowledge Brain Interaction Model (`/knowledge`)

The `/knowledge` workspace is the highest-priority view, modeled directly after the **Denser AI** 3-panel Knowledge Base Chatbot layout:

```text
+--------------------+----+-------------------------------------+-------------------------------+
| LEFT PANEL (~260px)|RAIL| CENTER PANEL (Fluid)                | RIGHT PANEL (~42%, Collapsible|
| Collapsible        |40px|                                     | & Resizable)                  |
+--------------------+----+-------------------------------------+-------------------------------+
| Sources [Search]   | [] | Welcome Card / Message Stream       | Document Viewer Toolbar       |
| [+ Add] [Filter]   | +  |                                     | [Find] [- 92% +] [< 3 / 14 >] |
| [x] Select all     | Q  |  User Bubble (#2563EB, white text)  | [X Close]                     |
|--------------------|    |                                     |-------------------------------+
| [x] PDF Title      |    |  Assistant Card (#F1F5F9)           |  Crisp White Paper Sheet      |
|     ● 12p · 48ch   |    |  Markdown + inline clickable [1][2] |  (#FFFFFF on #F8FAFC frame)   |
| [x] URL Docs       |    |  [Copy] [Up] [Down] [Regenerate]    |                               |
|     ● 6p · 22ch    |    |                            [v Down] |  ...exact page text with      |
|--------------------|    +-------------------------------------+  #FEF08A amber highlight      |
| Usage Telemetry    |    | Composer: [Scope: All sources v]    |  on cited passage...          |
| Storage / Pages /  |    | [Ask across selected sources...] [>]|                               |
| Queries (mono)     |    |                                     |                               |
+--------------------+----+-------------------------------------+-------------------------------+
```

### 6.1 Left Panel — Source Library (`~260px`, Collapsible)
- **Header:** Compact title (`Sources`) with Lucide icon triggers for **Search**, **Add Source** (`+`), and **Filter** (status / collection).
- **Bulk Scope Control:** `Select all` / `Deselect all` checkbox toggle with live selected count.
- **Scrollable Source List:** Each item renders:
  - Selection checkbox (`4px` radius)
  - File/source type Lucide icon (`FileText`, `Globe`, `FileSpreadsheet`, `Mail`)
  - Truncated source title (`13px`, `#0F172A`)
  - Status dot (`#16A34A` ready, `#D97706` processing, `#DC2626` failed)
  - Monospace chunk & page count (`12p · 48ch`, `JetBrains Mono` `tabular-nums`, `#64748B`)
- **Footer Telemetry:** Compact pinned summary showing **Storage**, **Pages**, and **Queries** in `JetBrains Mono`.

### 6.2 Center Panel — Utility Rail, Conversation Stream & Composer (`Fluid`)
- **Left Utility Rail (`40px`):** Vertical icon rail containing **Toggle Sources Panel**, **New Chat**, and **Search History**.
- **Message Stream:**
  - Empty state displays a clean **Welcome Card** (`#FFFFFF`, `1px solid #E2E8F0`) with concise starter prompts (no hype copy).
  - **User Bubbles:** Right-aligned `#2563EB` fill with `#FFFFFF` text (`8px` radius).
  - **Assistant Cards:** Left-aligned `#F1F5F9` markdown cards (`1px solid #E2E8F0`, `8px` radius) rendering structured React Markdown + clickable inline `#2563EB` circular citation badges (`[1]`, `[2]`).
  - **Card Action Row:** Subtle Lucide icon actions (`Copy`, `ThumbsUp`, `ThumbsDown`, `RotateCcw` Regenerate, plus `Escalate` when low-confidence).
  - **Scroll-to-Bottom Trigger:** Floating `32px` circular `#FFFFFF` button (`1px solid #E2E8F0`) appearing when scrolled above the bottom anchor.
- **Bottom Composer:**
  - Scope pill selector showing `"All sources"` or `"N selected"` synchronized directly with Left Panel checkboxes.
  - Multiline input (`Enter` to send, `Shift+Enter` newline) and `#2563EB` send trigger.

### 6.3 Right Panel — Document Viewer (`~42%`, Collapsible & Resizable)
- **Toolbar (`44px`):**
  - In-document search input/toggle
  - Zoom controls (`-` / `92%` / `+` in `JetBrains Mono`)
  - Page navigation (`<` + numeric page input + `/ total` + `>`)
  - Close (`X`) button to collapse the viewer and give Center Panel full width
- **Paper Canvas (`#F8FAFC` frame + `#FFFFFF` sheet):**
  - Renders the exact extracted text of `DocumentPage` (`page_number`) inside a crisp `#FFFFFF` paper sheet with `1px solid #E2E8F0` border.
  - **Citation Activation Contract:** Clicking any `[n]` badge in the Center Panel automatically:
    1. Opens the Right Panel if collapsed.
    2. Loads the cited `source_id` and jumps directly to `citation.page_number`.
    3. Highlights the matched `quote_snippet` / character span in `#FEF08A` (amber) and scrolls it into view.

---

## 7. Shared Module Layout Rules

- **App Shell:** Collapsible left navigation (`Dashboard`, `Knowledge Brain`, `Email Assistant`, `Meeting & Scope`, `Evaluations`, `Settings`) + `48px–56px` top header containing current route title, global search trigger, escalation count badge, provider health indicator (`Gemini` / `Groq`), and Auth/JWT status dialog.
- **Dashboard (`/`):** Strictly **4 compact KPI stat cards** (`JetBrains Mono` `tabular-nums`, **no sparklines**) above **1 wide Recharts telemetry chart** paired with **1 narrow recent activity / provider status list**.
- **Email Assistant (`/emails`):** Split triage queue + workspace showing Groq classification/urgency/sentiment/risk badges, clickable supporting KB citations, explicit `"AI-Generated Draft"` vs `"Human-Approved"` indicator, inline editor, Approve/Reject/Regenerate/Escalate/Feedback actions, and consecutive approval streak counter.
- **Meeting & Scope (`/scope`):** Transcript upload & viewer, grouped requirements table (`Confirmed` `#16A34A`, `AI Interpretation` `#2563EB`, `Assumption` `#D97706`, `Missing Info` `#DC2626`), KB feasibility badges, 3-point estimate card (`tabular-nums`), proposal preview & Markdown/PDF export, and Baseline Lock + Scope Comparison (`Added` / `Modified` / `Removed`) tab.
