"use client";

import * as React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  PanelLeftClose,
  PanelLeftOpen,
  SquarePen,
  History,
  Send,
  Copy,
  ThumbsUp,
  ThumbsDown,
  RotateCcw,
  ArrowDown,
  BookOpen,
  FileText,
  AlertTriangle,
  Activity,
  CheckCircle2,
  X,
  ExternalLink,
  CheckSquare,
  Square,
  Trash2,
} from "lucide-react";
import { cn, formatRelativeTime } from "@/lib/utils";
import { Badge, Button, Tooltip, useToast } from "@/components/ui";
import type {
  ChatMessage,
  ChatThread,
  CitationItem,
  EscalationItem,
  IngestionStatusSummary,
  KnowledgeSource,
} from "@/lib/types";

export interface ChatPanelProps {
  sourcesCollapsed: boolean;
  onToggleSources: () => void;
  threads: ChatThread[];
  activeThreadId: string | null;
  messages: ChatMessage[];
  selectedSourceIds: string[];
  allSources: KnowledgeSource[];
  activeCitation: CitationItem | null;
  isGenerating: boolean;
  escalations: EscalationItem[];
  ingestionStatus: IngestionStatusSummary | null;
  onSelectThread: (threadId: string) => void;
  onNewChat: () => void;
  onSendMessage: (question: string) => void;
  onRegenerate: (assistantMessageId: string) => void;
  onFeedback: (assistantMessageId: string, vote: "up" | "down") => void;
  onCitationClick: (citation: CitationItem) => void;
  onResolveEscalation: (escalationId: string) => void;
  onRequestDeleteThreads?: (threadIds: string[]) => void;
}

const STARTER_PROMPTS = [
  "How does hybrid retrieval combine pgvector and tsvector with RRF?",
  "What SSRF and prompt-injection safeguards protect URL ingestion?",
  "What are our consulting billing rates and Tier 1 SLA targets?",
  "Explain the 5-approval governance threshold for automated emails.",
];

function injectCitationLinks(markdown: string): string {
  return markdown.replace(/\[(\d+)\](?!\()/g, "[$1](#cite-$1)");
}

export function ChatPanel({
  sourcesCollapsed,
  onToggleSources,
  threads,
  activeThreadId,
  messages,
  selectedSourceIds,
  allSources,
  activeCitation,
  isGenerating,
  escalations,
  ingestionStatus,
  onSelectThread,
  onNewChat,
  onSendMessage,
  onRegenerate,
  onFeedback,
  onCitationClick,
  onResolveEscalation,
  onRequestDeleteThreads,
}: ChatPanelProps) {
  const { toast } = useToast();
  const [composerText, setComposerText] = React.useState("");
  const [drawerMode, setDrawerMode] = React.useState<"history" | "ops" | null>(null);
  const [historySearch, setHistorySearch] = React.useState("");
  const [selectedThreadIds, setSelectedThreadIds] = React.useState<string[]>([]);
  const [showScrollBottom, setShowScrollBottom] = React.useState(false);
  const [scopeMenuOpen, setScopeMenuOpen] = React.useState(false);

  const scrollContainerRef = React.useRef<HTMLDivElement | null>(null);

  const scrollToBottom = React.useCallback(() => {
    const el = scrollContainerRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, []);

  React.useEffect(() => {
    const el = scrollContainerRef.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
  }, [messages.length, isGenerating]);

  const handleScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    setShowScrollBottom(distFromBottom > 120);
  };

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = composerText.trim();
    if (!trimmed || isGenerating) return;
    onSendMessage(trimmed);
    setComposerText("");
  };

  const handleCopy = async (content: string) => {
    try {
      await navigator.clipboard.writeText(content);
      toast({ title: "Copied response to clipboard", variant: "success" });
    } catch {
      toast({ title: "Clipboard unavailable", variant: "warning" });
    }
  };

  const scopeLabel =
    selectedSourceIds.length === 0 || selectedSourceIds.length === allSources.length
      ? "All sources"
      : `${selectedSourceIds.length} selected`;

  const filteredThreads = threads.filter((t) =>
    t.title.toLowerCase().includes(historySearch.toLowerCase())
  );

  const openEscalations = escalations.filter((e) => e.status === "open");

  return (
    <section className="relative flex flex-1 min-w-0 h-full bg-[#FFFFFF]">
      {/* Slim Left Vertical Utility Rail */}
      <div className="flex w-11 shrink-0 flex-col items-center border-r border-[#E2E8F0] bg-[#F8FAFC] py-2.5 gap-2">
        <Tooltip
          content={sourcesCollapsed ? "Expand sources panel" : "Collapse sources panel"}
          side="right"
        >
          <button
            type="button"
            onClick={onToggleSources}
            className="flex h-8 w-8 items-center justify-center rounded-md text-[#64748B] hover:bg-[#FFFFFF] hover:text-[#0F172A] hover:border hover:border-[#E2E8F0] cursor-pointer"
            aria-label={sourcesCollapsed ? "Expand sources" : "Collapse sources"}
          >
            {sourcesCollapsed ? (
              <PanelLeftOpen className="h-4 w-4" strokeWidth={1.5} />
            ) : (
              <PanelLeftClose className="h-4 w-4" strokeWidth={1.5} />
            )}
          </button>
        </Tooltip>

        <Tooltip content="New chat" side="right">
          <button
            type="button"
            onClick={onNewChat}
            className="flex h-8 w-8 items-center justify-center rounded-md text-[#64748B] hover:bg-[#FFFFFF] hover:text-[#0F172A] hover:border hover:border-[#E2E8F0] cursor-pointer"
            aria-label="New chat"
          >
            <SquarePen className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </Tooltip>

        <Tooltip content="Search chat history" side="right">
          <button
            type="button"
            onClick={() => setDrawerMode((m) => (m === "history" ? null : "history"))}
            className={cn(
              "flex h-8 w-8 items-center justify-center rounded-md cursor-pointer",
              drawerMode === "history"
                ? "bg-[#EFF6FF] text-[#2563EB] border border-[#BFDBFE]"
                : "text-[#64748B] hover:bg-[#FFFFFF] hover:text-[#0F172A] hover:border hover:border-[#E2E8F0]"
            )}
            aria-label="Chat history"
          >
            <History className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </Tooltip>

        <Tooltip content="Escalations & ingestion jobs" side="right">
          <button
            type="button"
            onClick={() => setDrawerMode((m) => (m === "ops" ? null : "ops"))}
            className={cn(
              "relative flex h-8 w-8 items-center justify-center rounded-md cursor-pointer",
              drawerMode === "ops"
                ? "bg-[#EFF6FF] text-[#2563EB] border border-[#BFDBFE]"
                : "text-[#64748B] hover:bg-[#FFFFFF] hover:text-[#0F172A] hover:border hover:border-[#E2E8F0]"
            )}
            aria-label="Escalations and ingestion status"
          >
            <Activity className="h-4 w-4" strokeWidth={1.5} />
            {openEscalations.length > 0 && (
              <span className="absolute right-0.5 top-0.5 h-2 w-2 rounded-full bg-[#DC2626]" />
            )}
          </button>
        </Tooltip>
      </div>

      {/* Chat History Popover Drawer */}
      {drawerMode === "history" && (
        <div className="absolute left-11 top-0 bottom-0 z-30 w-72 border-r border-[#E2E8F0] bg-[#FFFFFF] shadow-md flex flex-col">
          <div className="flex h-12 items-center justify-between border-b border-[#E2E8F0] px-3">
            <span className="text-xs font-semibold text-[#0F172A]">Chat history</span>
            <button
              type="button"
              onClick={() => setDrawerMode(null)}
              className="rounded p-1 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
              aria-label="Close history"
            >
              <X className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </div>
          <div className="p-2.5 border-b border-[#E2E8F0] space-y-2">
            <input
              type="text"
              value={historySearch}
              onChange={(e) => setHistorySearch(e.target.value)}
              placeholder="Search past conversations..."
              className="h-7 w-full rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 text-xs text-[#0F172A] placeholder:text-[#64748B] focus:border-[#2563EB] focus:bg-[#FFFFFF] focus:outline-none"
            />
            {filteredThreads.length > 0 && onRequestDeleteThreads && (
              <div className="flex items-center justify-between text-[11px]">
                <button
                  type="button"
                  onClick={() => {
                    const visibleIds = filteredThreads.map((t) => t.id);
                    const allChecked = visibleIds.every((id) => selectedThreadIds.includes(id));
                    setSelectedThreadIds((prev) =>
                      allChecked
                        ? prev.filter((id) => !visibleIds.includes(id))
                        : Array.from(new Set([...prev, ...visibleIds]))
                    );
                  }}
                  className="inline-flex items-center gap-1.5 font-medium text-[#475569] hover:text-[#0F172A] cursor-pointer"
                >
                  {filteredThreads.every((t) => selectedThreadIds.includes(t.id)) ? (
                    <CheckSquare className="h-3.5 w-3.5 text-[#2563EB]" strokeWidth={1.5} />
                  ) : (
                    <Square className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
                  )}
                  <span>
                    {filteredThreads.every((t) => selectedThreadIds.includes(t.id))
                      ? "Deselect all"
                      : "Select all"}
                  </span>
                </button>
                {selectedThreadIds.length > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      onRequestDeleteThreads(selectedThreadIds);
                      setSelectedThreadIds([]);
                    }}
                    className="inline-flex items-center gap-1 rounded border border-[#FECACA] bg-[#FEF2F2] px-1.5 py-0.5 text-[11px] font-medium text-[#DC2626] hover:bg-[#FEE2E2] cursor-pointer"
                  >
                    <Trash2 className="h-3 w-3" strokeWidth={1.5} />
                    <span>Delete ({selectedThreadIds.length})</span>
                  </button>
                )}
              </div>
            )}
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-[#E2E8F0]/60">
            {filteredThreads.length === 0 ? (
              <p className="p-4 text-xs text-[#64748B]">No conversations recorded yet.</p>
            ) : (
              filteredThreads.map((t) => {
                const isChecked = selectedThreadIds.includes(t.id);
                return (
                  <div
                    key={t.id}
                    className={cn(
                      "group flex items-start gap-2 px-3 py-2.5 hover:bg-[#F8FAFC]",
                      activeThreadId === t.id && "bg-[#EFF6FF]/60"
                    )}
                  >
                    {onRequestDeleteThreads && (
                      <button
                        type="button"
                        onClick={() =>
                          setSelectedThreadIds((prev) =>
                            prev.includes(t.id) ? prev.filter((id) => id !== t.id) : [...prev, t.id]
                          )
                        }
                        className="mt-0.5 shrink-0 cursor-pointer"
                        aria-label={isChecked ? `Deselect ${t.title}` : `Select ${t.title}`}
                      >
                        {isChecked ? (
                          <CheckSquare className="h-3.5 w-3.5 text-[#2563EB]" strokeWidth={1.5} />
                        ) : (
                          <Square className="h-3.5 w-3.5 text-[#CBD5E1] hover:text-[#64748B]" strokeWidth={1.5} />
                        )}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        onSelectThread(t.id);
                        setDrawerMode(null);
                      }}
                      className="flex-1 min-w-0 text-left cursor-pointer"
                    >
                      <p className="truncate text-xs font-medium text-[#0F172A]">{t.title}</p>
                      <p className="mt-0.5 text-[11px] text-[#64748B]">
                        {formatRelativeTime(t.updatedAt)}
                      </p>
                    </button>
                    {onRequestDeleteThreads && (
                      <button
                        type="button"
                        onClick={() => onRequestDeleteThreads([t.id])}
                        className="mt-0.5 hidden group-hover:inline-flex h-5 w-5 shrink-0 items-center justify-center rounded text-[#64748B] hover:bg-[#FEF2F2] hover:text-[#DC2626] cursor-pointer"
                        aria-label={`Delete conversation ${t.title}`}
                        title="Delete conversation"
                      >
                        <Trash2 className="h-3 w-3" strokeWidth={1.5} />
                      </button>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* Escalations & Ingestion Status Drawer */}
      {drawerMode === "ops" && (
        <div className="absolute left-11 top-0 bottom-0 z-30 w-80 border-r border-[#E2E8F0] bg-[#FFFFFF] shadow-md flex flex-col">
          <div className="flex h-12 items-center justify-between border-b border-[#E2E8F0] px-3">
            <span className="text-xs font-semibold text-[#0F172A]">
              Escalations & ingestion jobs
            </span>
            <button
              type="button"
              onClick={() => setDrawerMode(null)}
              className="rounded p-1 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
              aria-label="Close panel"
            >
              <X className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-3 space-y-4">
            {/* Open Escalations */}
            <div className="space-y-2">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                Open escalations ({openEscalations.length})
              </p>
              {openEscalations.length === 0 ? (
                <p className="text-xs text-[#64748B]">No open Knowledge Brain escalations.</p>
              ) : (
                openEscalations.map((esc) => (
                  <div
                    key={esc.id}
                    className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] p-2.5 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="warning">{esc.severity}</Badge>
                      <span className="font-mono text-[10px] text-[#64748B]">
                        {formatRelativeTime(esc.createdAt)}
                      </span>
                    </div>
                    <p className="text-[#0F172A] leading-relaxed">{esc.reason}</p>
                    <Button
                      variant="outline"
                      size="xs"
                      onClick={() => onResolveEscalation(esc.id)}
                    >
                      <CheckCircle2 className="h-3 w-3 text-[#16A34A]" strokeWidth={1.5} />
                      <span>Resolve</span>
                    </Button>
                  </div>
                ))
              )}
            </div>

            {/* Ingestion Jobs */}
            <div className="space-y-2 pt-2 border-t border-[#E2E8F0]">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                Recent ingestion jobs ({ingestionStatus?.summary.total ?? 0})
              </p>
              {!ingestionStatus || ingestionStatus.jobs.length === 0 ? (
                <p className="text-xs text-[#64748B]">No ingestion jobs recorded yet.</p>
              ) : (
                <div className="space-y-1.5">
                  {ingestionStatus.jobs.slice(0, 8).map((job) => (
                    <div
                      key={job.id}
                      className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-2 text-[11px]"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-[#0F172A]">{job.jobType}</span>
                        <Badge
                          variant={
                            job.status === "completed"
                              ? "success"
                              : job.status === "failed"
                                ? "error"
                                : "neutral"
                          }
                        >
                          {job.status}
                        </Badge>
                      </div>
                      <p className="mt-1 font-mono text-[10px] text-[#64748B]">
                        Steps {job.completedSteps}/{job.totalSteps} · {formatRelativeTime(job.createdAt)}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Main Conversation Stream + Composer */}
      <div className="relative flex flex-1 flex-col min-w-0 h-full">
        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          className="flex-1 overflow-y-auto px-5 py-5 space-y-5"
        >
          {messages.length === 0 ? (
            <div className="mx-auto max-w-xl mt-6 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-6 shadow-xs">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#EFF6FF] text-[#2563EB] border border-[#BFDBFE]">
                  <BookOpen className="h-4 w-4" strokeWidth={1.5} />
                </div>
                <div>
                  <h2 className="text-sm font-semibold text-[#0F172A]">
                    Knowledge Brain Assistant
                  </h2>
                  <p className="text-xs text-[#64748B]">
                    Grounded responses with clickable page-level source citations
                  </p>
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-2">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => onSendMessage(prompt)}
                    className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-left text-xs text-[#0F172A] hover:border-[#2563EB] hover:bg-[#EFF6FF]/40 transition-colors cursor-pointer leading-relaxed"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-3xl space-y-5">
              {messages.map((msg) => {
                if (msg.role === "user") {
                  return (
                    <div key={msg.id} className="flex justify-end">
                      <div className="max-w-[82%] rounded-xl rounded-br-xs bg-[#2563EB] px-4 py-2.5 text-[13px] leading-relaxed text-white shadow-xs">
                        {msg.content}
                      </div>
                    </div>
                  );
                }

                const citations = msg.citations ?? [];
                const processedMarkdown = injectCitationLinks(msg.content);

                return (
                  <div key={msg.id} className="flex flex-col items-start gap-2">
                    <div className="w-full rounded-xl rounded-tl-xs border border-[#E2E8F0] bg-[#F1F5F9] px-4 py-3.5 text-[13px] text-[#0F172A] leading-relaxed">
                      {msg.insufficientEvidence && (
                        <div className="mb-3 flex items-center gap-2 rounded border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs text-[#92400E]">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-[#D97706]" strokeWidth={1.5} />
                          <span>
                            Insufficient grounded evidence in selected sources — escalation logged for consultant review.
                          </span>
                        </div>
                      )}

                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={{
                          h3: ({ children }) => (
                            <h3 className="mt-3 mb-1.5 text-[13px] font-semibold text-[#0F172A] first:mt-0">
                              {children}
                            </h3>
                          ),
                          p: ({ children }) => <p className="mb-2.5 last:mb-0">{children}</p>,
                          ul: ({ children }) => (
                            <ul className="mb-2.5 list-disc pl-5 space-y-1 last:mb-0">{children}</ul>
                          ),
                          ol: ({ children }) => (
                            <ol className="mb-2.5 list-decimal pl-5 space-y-1 last:mb-0">{children}</ol>
                          ),
                          code: ({ children }) => (
                            <code className="rounded bg-[#FFFFFF] px-1.5 py-0.5 font-mono text-[11px] text-[#0F172A] border border-[#E2E8F0]">
                              {children}
                            </code>
                          ),
                          a: ({ href, children }) => {
                            if (href?.startsWith("#cite-")) {
                              const num = Number(href.replace("#cite-", ""));
                              const matched = citations.find((c) => c.index === num);
                              const isActive =
                                matched &&
                                activeCitation?.sourceId === matched.sourceId &&
                                activeCitation?.pageNumber === matched.pageNumber &&
                                activeCitation?.index === matched.index;

                              return (
                                <button
                                  type="button"
                                  onClick={() => {
                                    if (matched) onCitationClick(matched);
                                  }}
                                  title={
                                    matched
                                      ? `${matched.sourceTitle} (Page ${matched.pageNumber})`
                                      : `Citation ${num}`
                                  }
                                  className={cn(
                                    "inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-1 mx-0.5 align-middle font-mono text-[10px] font-medium transition-colors cursor-pointer",
                                    isActive
                                      ? "bg-[#1D4ED8] text-white ring-2 ring-[#FEF08A]"
                                      : "bg-[#2563EB] text-white hover:bg-[#1D4ED8]"
                                  )}
                                >
                                  {children}
                                </button>
                              );
                            }
                            return (
                              <a
                                href={href}
                                target="_blank"
                                rel="noreferrer"
                                className="text-[#2563EB] underline hover:text-[#1D4ED8]"
                              >
                                {children}
                              </a>
                            );
                          },
                        }}
                      >
                        {processedMarkdown}
                      </ReactMarkdown>

                      {/* Supporting Citations Strip */}
                      {citations.length > 0 && (
                        <div className="mt-3 pt-2.5 border-t border-[#E2E8F0] flex flex-wrap gap-1.5">
                          {citations.map((cit) => {
                            const selected =
                              activeCitation?.sourceId === cit.sourceId &&
                              activeCitation?.pageNumber === cit.pageNumber &&
                              activeCitation?.index === cit.index;
                            return (
                              <div
                                key={`${msg.id}-cit-${cit.index}-${cit.chunkId}`}
                                className={cn(
                                  "inline-flex items-center rounded border text-[11px] transition-colors",
                                  selected
                                    ? "border-[#2563EB] bg-[#EFF6FF] text-[#1D4ED8]"
                                    : "border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:border-[#2563EB]/60 hover:text-[#0F172A]"
                                )}
                              >
                                <button
                                  type="button"
                                  onClick={() => onCitationClick(cit)}
                                  className="inline-flex items-center gap-1.5 px-2 py-1 cursor-pointer"
                                >
                                  <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-[#2563EB] font-mono text-[10px] text-white">
                                    {cit.index}
                                  </span>
                                  <FileText className="h-3 w-3 text-[#64748B]" strokeWidth={1.5} />
                                  <span className="max-w-[180px] truncate font-medium">
                                    {cit.sourceTitle}
                                  </span>
                                  <span className="font-mono text-[10px] text-[#64748B]">
                                    p.{cit.pageNumber}
                                  </span>
                                </button>
                                {cit.sourceUrl && (
                                  <a
                                    href={cit.sourceUrl}
                                    target="_blank"
                                    rel="noreferrer"
                                    title={`Open official documentation: ${cit.sourceUrl}`}
                                    aria-label={`Open official documentation for ${cit.sourceTitle}`}
                                    className="border-l border-[#E2E8F0] px-1.5 py-1 text-[#64748B] hover:text-[#2563EB]"
                                  >
                                    <ExternalLink className="h-3 w-3" strokeWidth={1.5} />
                                  </a>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    {/* Message Actions */}
                    <div className="flex items-center gap-1 px-1">
                      <Tooltip content="Copy response">
                        <button
                          type="button"
                          onClick={() => void handleCopy(msg.content)}
                          className="rounded p-1.5 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
                          aria-label="Copy response"
                        >
                          <Copy className="h-3.5 w-3.5" strokeWidth={1.5} />
                        </button>
                      </Tooltip>

                      <Tooltip content="Helpful">
                        <button
                          type="button"
                          onClick={() => onFeedback(msg.id, "up")}
                          className={cn(
                            "rounded p-1.5 cursor-pointer",
                            msg.feedback === "up"
                              ? "bg-[#F0FDF4] text-[#16A34A]"
                              : "text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
                          )}
                          aria-label="Thumbs up"
                        >
                          <ThumbsUp className="h-3.5 w-3.5" strokeWidth={1.5} />
                        </button>
                      </Tooltip>

                      <Tooltip content="Needs improvement">
                        <button
                          type="button"
                          onClick={() => onFeedback(msg.id, "down")}
                          className={cn(
                            "rounded p-1.5 cursor-pointer",
                            msg.feedback === "down"
                              ? "bg-[#FEF2F2] text-[#DC2626]"
                              : "text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
                          )}
                          aria-label="Thumbs down"
                        >
                          <ThumbsDown className="h-3.5 w-3.5" strokeWidth={1.5} />
                        </button>
                      </Tooltip>

                      <Tooltip content="Regenerate response">
                        <button
                          type="button"
                          onClick={() => onRegenerate(msg.id)}
                          className="rounded p-1.5 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
                          aria-label="Regenerate response"
                        >
                          <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
                        </button>
                      </Tooltip>

                      {msg.citations && msg.citations.length > 0 && (
                        <Badge variant="neutral" className="ml-1 font-mono text-[10px]">
                          Grounded
                        </Badge>
                      )}
                      {msg.fallbackUsed && (
                        <Badge variant="warning" className="font-mono text-[10px]">
                          Fallback used
                        </Badge>
                      )}
                    </div>
                  </div>
                );
              })}

              {isGenerating && (
                <div className="rounded-xl rounded-tl-xs border border-[#E2E8F0] bg-[#F1F5F9] px-4 py-3 text-xs text-[#64748B]">
                  Retrieving top passages via pgvector + tsvector RRF and grounding response...
                </div>
              )}
            </div>
          )}
        </div>

        {/* Scroll to Bottom Button */}
        {showScrollBottom && (
          <button
            type="button"
            onClick={scrollToBottom}
            className="absolute bottom-28 right-6 z-20 inline-flex h-8 w-8 items-center justify-center rounded-full border border-[#E2E8F0] bg-[#FFFFFF] text-[#0F172A] shadow-md hover:bg-[#F8FAFC] cursor-pointer"
            aria-label="Scroll to bottom"
          >
            <ArrowDown className="h-4 w-4" strokeWidth={1.5} />
          </button>
        )}

        {/* Bottom Composer */}
        <div className="shrink-0 border-t border-[#E2E8F0] bg-[#FFFFFF] px-5 py-3">
          <form
            onSubmit={handleSubmit}
            className="mx-auto max-w-3xl rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-2.5 focus-within:border-[#2563EB] focus-within:ring-2 focus-within:ring-[#2563EB]/10"
          >
            <textarea
              rows={2}
              value={composerText}
              onChange={(e) => setComposerText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSubmit();
                }
              }}
              placeholder="Ask a question across your indexed architecture specs, SLAs, and client notes..."
              className="w-full resize-none bg-transparent text-[13px] text-[#0F172A] placeholder:text-[#64748B] focus:outline-none"
            />
            <div className="mt-2 flex items-center justify-between gap-2 pt-2 border-t border-[#E2E8F0]/70">
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setScopeMenuOpen((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-[11px] font-medium text-[#475569] hover:text-[#0F172A] cursor-pointer"
                >
                  <FileText className="h-3 w-3 text-[#2563EB]" strokeWidth={1.5} />
                  <span>Scope: {scopeLabel}</span>
                </button>
                {scopeMenuOpen && (
                  <div className="absolute bottom-full left-0 mb-1.5 w-64 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-2.5 shadow-lg z-30 text-xs">
                    <p className="font-medium text-[#0F172A]">Retrieval scope</p>
                    <p className="mt-1 text-[11px] text-[#64748B]">
                      Use checkboxes in the Sources panel to restrict retrieval to specific documents.
                    </p>
                    <div className="mt-2 flex justify-end">
                      <Button variant="ghost" size="xs" onClick={() => setScopeMenuOpen(false)}>
                        Close
                      </Button>
                    </div>
                  </div>
                )}
              </div>

              <div className="flex items-center gap-2">
                <span className="hidden sm:inline text-[11px] text-[#64748B]">
                  Enter to send · Shift+Enter newline
                </span>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={!composerText.trim() || isGenerating}
                  loading={isGenerating}
                >
                  <Send className="h-3.5 w-3.5" strokeWidth={1.5} />
                  <span>Send</span>
                </Button>
              </div>
            </div>
          </form>
        </div>
      </div>
    </section>
  );
}
