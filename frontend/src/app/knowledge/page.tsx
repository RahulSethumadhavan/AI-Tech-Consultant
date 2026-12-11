"use client";

import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { SourcesPanel } from "@/components/knowledge/SourcesPanel";
import { ChatPanel } from "@/components/knowledge/ChatPanel";
import { DocumentViewerPanel } from "@/components/knowledge/DocumentViewerPanel";
import { AddSourceDialog } from "@/components/knowledge/AddSourceDialog";
import { Button, ConfirmDialog, EmptyState, ErrorBanner, useToast } from "@/components/ui";
import { useAuth } from "@/components/providers/AppProviders";
import { ApiError, OfflineError, apiClient } from "@/lib/api";
import { DEMO_CHAT_THREADS, DEMO_USAGE_TELEMETRY } from "@/lib/mock-data";
import type {
  ChatMessage,
  ChatThread,
  CitationItem,
  CollectionItem,
  DocumentPageData,
  EscalationItem,
  IngestionStatusSummary,
  KnowledgeSource,
} from "@/lib/types";

function buildGroundedOfflineReply(
  question: string,
  scopedSources: KnowledgeSource[]
): { answer: string; citations: CitationItem[] } {
  const terms = question
    .toLowerCase()
    .split(/\W+/)
    .filter((w) => w.length > 3);

  interface ScoredPage {
    source: KnowledgeSource;
    pageNumber: number;
    heading: string;
    content: string;
    score: number;
  }

  const candidates: ScoredPage[] = [];
  for (const src of scopedSources) {
    for (const page of src.pages) {
      const hay = `${src.title} ${page.heading} ${page.content}`.toLowerCase();
      let hits = 0;
      for (const t of terms) {
        if (hay.includes(t)) hits += 1;
      }
      if (hits > 0) {
        candidates.push({
          source: src,
          pageNumber: page.pageNumber,
          heading: page.heading,
          content: page.content,
          score: Math.min(0.96, 0.72 + hits * 0.05),
        });
      }
    }
  }

  candidates.sort((a, b) => b.score - a.score);
  const top = candidates.slice(0, 2);

  if (top.length === 0 && scopedSources.length > 0) {
    const fallbackSource = scopedSources[0];
    const firstPage = fallbackSource.pages[0];
    if (firstPage) {
      top.push({
        source: fallbackSource,
        pageNumber: firstPage.pageNumber,
        heading: firstPage.heading,
        content: firstPage.content,
        score: 0.74,
      });
    }
  }

  if (top.length === 0) {
    return {
      answer:
        "No indexed sources are currently selected in scope. Select at least one source from the left panel to run grounded retrieval.",
      citations: [],
    };
  }

  const citations: CitationItem[] = top.map((item, idx) => {
    const firstSentence =
      item.content.split(/(?<=\.)\s+/)[0]?.slice(0, 180) || item.content.slice(0, 180);
    return {
      index: idx + 1,
      sourceId: item.source.id,
      sourceTitle: item.source.title,
      pageNumber: item.pageNumber,
      chunkId: `chk-${item.source.id}-p${item.pageNumber}`,
      score: item.score,
      excerpt: firstSentence,
    };
  });

  const bullets = top
    .map((item, idx) => {
      const summary = item.content.split("\n\n")[0]?.slice(0, 220) ?? item.content;
      return `- **${item.heading}:** ${summary} [${idx + 1}]`;
    })
    .join("\n");

  return {
    answer: `Based on the selected Knowledge Brain sources (Offline Preview Mode), here are the grounded findings:\n\n${bullets}\n\nClick any inline citation badge above to inspect and highlight the exact passage in the Document Viewer.`,
    citations,
  };
}

export default function KnowledgeBrainPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const { isAuthenticated, devLogin } = useAuth();

  const [isOfflineMode, setIsOfflineMode] = React.useState(false);
  const [authRequired, setAuthRequired] = React.useState(false);

  const sourcesQuery = useQuery({
    queryKey: ["knowledge-sources", isAuthenticated],
    queryFn: async () => {
      try {
        const res = await apiClient.getSources();
        setAuthRequired(false);
        setIsOfflineMode(res.isOffline);
        return res;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          setAuthRequired(true);
          setIsOfflineMode(false);
          return { data: [] as KnowledgeSource[], isOffline: false };
        }
        throw err;
      }
    },
  });

  const collectionsQuery = useQuery({
    queryKey: ["knowledge-collections", isAuthenticated],
    queryFn: async () => {
      try {
        return await apiClient.getCollections();
      } catch {
        return { data: [] as CollectionItem[], isOffline: false };
      }
    },
  });

  const conversationsQuery = useQuery({
    queryKey: ["knowledge-conversations", isAuthenticated],
    queryFn: async () => {
      try {
        return await apiClient.getConversations();
      } catch {
        return { data: [] as ChatThread[], isOffline: false };
      }
    },
  });

  const escalationsQuery = useQuery({
    queryKey: ["knowledge-escalations", isAuthenticated],
    queryFn: async () => {
      try {
        return await apiClient.getEscalations();
      } catch {
        return { data: [] as EscalationItem[], isOffline: false };
      }
    },
  });

  const ingestionQuery = useQuery({
    queryKey: ["knowledge-ingestion-status", isAuthenticated],
    queryFn: async () => {
      try {
        return await apiClient.getIngestionStatus();
      } catch {
        return {
          data: {
            jobs: [],
            summary: { total: 0, queued: 0, running: 0, completed: 0, skipped: 0, failed: 0 },
          } as IngestionStatusSummary,
          isOffline: false,
        };
      }
    },
  });

  const [sources, setSources] = React.useState<KnowledgeSource[]>([]);
  const [collections, setCollections] = React.useState<CollectionItem[]>([]);
  const [selectedSourceIds, setSelectedSourceIds] = React.useState<string[]>([]);
  const [sourcesCollapsed, setSourcesCollapsed] = React.useState(false);

  const [threads, setThreads] = React.useState<ChatThread[]>([]);
  const [activeThreadId, setActiveThreadId] = React.useState<string | null>(null);
  const [isGenerating, setIsGenerating] = React.useState(false);

  // Right Document Viewer State
  const [viewerOpen, setViewerOpen] = React.useState(false);
  const [viewerWidthPct, setViewerWidthPct] = React.useState(42);
  const [viewerSourceId, setViewerSourceId] = React.useState<string | null>(null);
  const [viewerPage, setViewerPage] = React.useState<number>(1);
  const [viewerPages, setViewerPages] = React.useState<DocumentPageData[]>([]);
  const [loadingPages, setLoadingPages] = React.useState(false);
  const [activeCitation, setActiveCitation] = React.useState<CitationItem | null>(null);

  const [addSourceOpen, setAddSourceOpen] = React.useState(false);
  const [deleteTarget, setDeleteTarget] = React.useState<KnowledgeSource | null>(null);
  const [deleting, setDeleting] = React.useState(false);

  React.useEffect(() => {
    if (!sourcesQuery.data) return;
    const list = sourcesQuery.data.data;
    setSources(list);
    setSelectedSourceIds(list.map((s) => s.id));
    if (sourcesQuery.data.isOffline && list.length > 0 && !viewerSourceId) {
      setViewerSourceId(list[0].id);
      setViewerPages(list[0].pages);
      setViewerOpen(true);
    }
  }, [sourcesQuery.data, viewerSourceId]);

  React.useEffect(() => {
    if (collectionsQuery.data) setCollections(collectionsQuery.data.data);
  }, [collectionsQuery.data]);

  React.useEffect(() => {
    if (!conversationsQuery.data) return;
    if (conversationsQuery.data.isOffline) {
      setThreads(DEMO_CHAT_THREADS);
      if (!activeThreadId && DEMO_CHAT_THREADS[0]) {
        setActiveThreadId(DEMO_CHAT_THREADS[0].id);
        setActiveCitation(DEMO_CHAT_THREADS[0].messages[1]?.citations?.[0] ?? null);
      }
    } else {
      setThreads(conversationsQuery.data.data);
    }
  }, [conversationsQuery.data, activeThreadId]);

  const activeThread = React.useMemo(
    () => threads.find((t) => t.id === activeThreadId) ?? null,
    [threads, activeThreadId]
  );
  const activeMessages = activeThread?.messages ?? [];
  const viewerSource = sources.find((s) => s.id === viewerSourceId) ?? null;

  const loadDocumentPages = React.useCallback(async (sourceId: string) => {
    setLoadingPages(true);
    try {
      const res = await apiClient.getDocumentPages(sourceId);
      setViewerPages(res.data);
    } catch {
      const local = sources.find((s) => s.id === sourceId)?.pages ?? [];
      setViewerPages(local);
    } finally {
      setLoadingPages(false);
    }
  }, [sources]);

  const handleToggleSelect = (id: string) => {
    setSelectedSourceIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSelectAllToggle = () => {
    setSelectedSourceIds((prev) =>
      prev.length === sources.length ? [] : sources.map((s) => s.id)
    );
  };

  const handleOpenSourceViewer = (sourceId: string) => {
    setViewerSourceId(sourceId);
    setViewerPage(1);
    setActiveCitation(null);
    setViewerOpen(true);
    void loadDocumentPages(sourceId);
  };

  const handleCitationClick = (citation: CitationItem) => {
    setActiveCitation(citation);
    setViewerSourceId(citation.sourceId);
    setViewerPage(citation.pageNumber || 1);
    setViewerOpen(true);
    void loadDocumentPages(citation.sourceId);
  };

  const handleSelectThread = async (threadId: string) => {
    setActiveThreadId(threadId);
    if (isOfflineMode) return;
    try {
      const msgs = await apiClient.getConversationMessages(threadId);
      setThreads((prev) =>
        prev.map((t) => (t.id === threadId ? { ...t, messages: msgs } : t))
      );
    } catch (err) {
      toast({
        title: "Unable to load messages",
        description: err instanceof Error ? err.message : "Error fetching conversation",
        variant: "error",
      });
    }
  };

  const handleNewChat = () => {
    setActiveThreadId(null);
    setActiveCitation(null);
  };

  const handleSendMessage = async (question: string) => {
    const tempThreadId = activeThreadId ?? `temp-${Date.now()}`;
    const isExistingBackendConv =
      Boolean(activeThreadId) && !activeThreadId?.startsWith("temp-") && !isOfflineMode;

    const userMsg: ChatMessage = {
      id: `msg-u-${Date.now()}`,
      role: "user",
      content: question,
      createdAt: new Date().toISOString(),
    };

    if (!activeThreadId) {
      setThreads((prev) => [
        {
          id: tempThreadId,
          title: question.slice(0, 48),
          updatedAt: new Date().toISOString(),
          messages: [userMsg],
        },
        ...prev,
      ]);
      setActiveThreadId(tempThreadId);
    } else {
      setThreads((prev) =>
        prev.map((t) =>
          t.id === activeThreadId
            ? {
                ...t,
                updatedAt: new Date().toISOString(),
                messages: [...t.messages, userMsg],
              }
            : t
        )
      );
    }

    setIsGenerating(true);

    try {
      const scopedIds =
        selectedSourceIds.length > 0 && selectedSourceIds.length < sources.length
          ? selectedSourceIds
          : undefined;

      const apiRes = await apiClient.queryKnowledge({
        query: question,
        conversation_id: isExistingBackendConv ? activeThreadId : undefined,
        source_ids: scopedIds,
        top_k: 6,
      });

      let answerText = apiRes.data.answer;
      let citations = apiRes.data.citations;
      let modelUsed = apiRes.data.modelUsed || "gemini-3.5-flash";
      let resolvedThreadId = apiRes.data.conversationId || tempThreadId;
      let assistantMsgId = apiRes.data.assistantMessageId || `msg-a-${Date.now()}`;
      let insufficientEvidence = apiRes.data.insufficientEvidence;
      let fallbackUsed = apiRes.data.fallbackUsed;

      if (apiRes.isOffline) {
        const effectiveScoped =
          selectedSourceIds.length > 0
            ? sources.filter((s) => selectedSourceIds.includes(s.id))
            : sources;
        const localResult = buildGroundedOfflineReply(question, effectiveScoped);
        answerText = localResult.answer;
        citations = localResult.citations;
        modelUsed = "gemini-3.5-flash (offline preview)";
        resolvedThreadId = tempThreadId;
        assistantMsgId = `msg-a-${Date.now()}`;
        insufficientEvidence = false;
        fallbackUsed = false;
      }

      const assistantMsg: ChatMessage = {
        id: assistantMsgId,
        role: "assistant",
        content: answerText,
        createdAt: new Date().toISOString(),
        modelUsed,
        providerUsed: apiRes.data.providerUsed,
        fallbackUsed,
        insufficientEvidence,
        escalationId: apiRes.data.escalationId,
        citations,
        feedback: null,
      };

      setThreads((prev) =>
        prev.map((t) =>
          t.id === tempThreadId || t.id === resolvedThreadId
            ? {
                ...t,
                id: resolvedThreadId,
                updatedAt: new Date().toISOString(),
                messages: [...t.messages, assistantMsg],
              }
            : t
        )
      );
      setActiveThreadId(resolvedThreadId);

      if (citations[0]) {
        handleCitationClick(citations[0]);
      }

      if (insufficientEvidence) {
        void escalationsQuery.refetch();
      }
    } catch (err) {
      toast({
        title: "Query failed",
        description: err instanceof Error ? err.message : "Unable to query Knowledge Brain",
        variant: "error",
      });
    } finally {
      setIsGenerating(false);
    }
  };

  const handleRegenerate = (assistantMessageId: string) => {
    const idx = activeMessages.findIndex((m) => m.id === assistantMessageId);
    if (idx <= 0) return;
    const precedingUser = [...activeMessages.slice(0, idx)]
      .reverse()
      .find((m) => m.role === "user");
    if (!precedingUser) return;
    void handleSendMessage(precedingUser.content);
  };

  const handleFeedback = async (assistantMessageId: string, vote: "up" | "down") => {
    setThreads((prev) =>
      prev.map((t) =>
        t.id === activeThreadId
          ? {
              ...t,
              messages: t.messages.map((m) =>
                m.id === assistantMessageId
                  ? { ...m, feedback: m.feedback === vote ? null : vote }
                  : m
              ),
            }
          : t
      )
    );

    if (!isOfflineMode && !assistantMessageId.startsWith("msg-")) {
      try {
        await apiClient.submitMessageFeedback(assistantMessageId, vote);
      } catch {
        // ignore feedback error if offline
      }
    }

    toast({
      title: vote === "up" ? "Marked response helpful" : "Feedback recorded",
      variant: "info",
    });
  };

  const handleCreateCollection = async (name: string): Promise<CollectionItem | null> => {
    try {
      const created = await apiClient.createCollection(name);
      setCollections((prev) => [...prev, created]);
      toast({ title: "Collection created", description: created.name, variant: "success" });
      return created;
    } catch (err) {
      if (err instanceof OfflineError) {
        const local: CollectionItem = {
          id: `col-${Date.now()}`,
          name,
          isDefault: false,
        };
        setCollections((prev) => [...prev, local]);
        return local;
      }
      toast({
        title: "Unable to create collection",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
      return null;
    }
  };

  const handleSourceAdded = (newSource: KnowledgeSource) => {
    setSources((prev) => [newSource, ...prev.filter((s) => s.id !== newSource.id)]);
    setSelectedSourceIds((prev) =>
      prev.includes(newSource.id) ? prev : [newSource.id, ...prev]
    );
    handleOpenSourceViewer(newSource.id);
    void ingestionQuery.refetch();
    toast({
      title: "Source indexed",
      description: `${newSource.title} added to Knowledge Brain scope.`,
      variant: "success",
    });
  };

  const handleConfirmDeleteSource = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      if (!isOfflineMode) {
        await apiClient.deleteSource(deleteTarget.id);
      }
      setSources((prev) => prev.filter((s) => s.id !== deleteTarget.id));
      setSelectedSourceIds((prev) => prev.filter((id) => id !== deleteTarget.id));
      if (viewerSourceId === deleteTarget.id) {
        setViewerOpen(false);
        setViewerSourceId(null);
      }
      toast({ title: "Source deleted", description: deleteTarget.title, variant: "info" });
    } catch (err) {
      if (err instanceof OfflineError) {
        setSources((prev) => prev.filter((s) => s.id !== deleteTarget.id));
      } else {
        toast({
          title: "Delete failed",
          description: err instanceof Error ? err.message : "Unable to delete source",
          variant: "error",
        });
      }
    } finally {
      setDeleting(false);
      setDeleteTarget(null);
    }
  };

  const handleResolveEscalation = async (escalationId: string) => {
    try {
      await apiClient.resolveEscalation(escalationId, "Reviewed in Knowledge Brain workspace");
      await escalationsQuery.refetch();
      toast({ title: "Escalation resolved", variant: "success" });
    } catch (err) {
      toast({
        title: "Resolve failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    }
  };

  const handleQuickDevLogin = async () => {
    try {
      await devLogin();
      await queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
      toast({ title: "Authenticated via Dev Login", variant: "success" });
    } catch (err) {
      toast({
        title: "Dev login failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    }
  };

  if (authRequired) {
    return (
      <div className="flex h-full items-center justify-center p-6 bg-[#F8FAFC]">
        <div className="max-w-md w-full">
          <EmptyState
            icon={<KeyRound className="h-5 w-5" strokeWidth={1.5} />}
            title="Authentication required for Knowledge Brain"
            description="The live backend requires a consultant JWT token to access private Knowledge Brain sources and conversations."
            action={
              <Button variant="primary" size="sm" onClick={() => void handleQuickDevLogin()}>
                Activate local dev session
              </Button>
            }
          />
        </div>
      </div>
    );
  }

  const totalPages = sources.reduce((acc, s) => acc + s.pagesCount, 0);

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-[#FFFFFF]">
      {isOfflineMode && (
        <div className="shrink-0 border-b border-[#E2E8F0] bg-[#FFFBEB] px-4 py-1.5">
          <ErrorBanner
            variant="warning"
            className="border-0 bg-transparent p-0"
            title="Offline Preview Mode — Backend unreachable"
            description={`Showing local sample documents until ${apiClient.baseUrl} is available.`}
          />
        </div>
      )}

      <div className="flex flex-1 min-h-0 w-full overflow-hidden">
        {/* Left Panel: Sources */}
        {!sourcesCollapsed && (
          <SourcesPanel
            sources={sources}
            selectedIds={selectedSourceIds}
            activeViewerSourceId={viewerOpen && viewerSource ? viewerSource.id : null}
            usage={{
              storageUsedMb: isOfflineMode ? DEMO_USAGE_TELEMETRY.storageUsedMb : Number((sources.length * 0.4).toFixed(1)),
              storageLimitMb: DEMO_USAGE_TELEMETRY.storageLimitMb,
              pagesIndexed: totalPages,
              pagesLimit: DEMO_USAGE_TELEMETRY.pagesLimit,
              queriesUsed: isOfflineMode
                ? DEMO_USAGE_TELEMETRY.queriesUsed
                : threads.length,
              queriesLimit: DEMO_USAGE_TELEMETRY.queriesLimit,
            }}
            onToggleSelect={handleToggleSelect}
            onSelectAllToggle={handleSelectAllToggle}
            onOpenSourceViewer={handleOpenSourceViewer}
            onRequestDeleteSource={(src) => setDeleteTarget(src)}
            onOpenAddSource={() => setAddSourceOpen(true)}
          />
        )}

        {/* Center Panel: Chat & Utility Rail */}
        <ChatPanel
          sourcesCollapsed={sourcesCollapsed}
          onToggleSources={() => setSourcesCollapsed((c) => !c)}
          threads={threads}
          activeThreadId={activeThreadId}
          messages={activeMessages}
          selectedSourceIds={selectedSourceIds}
          allSources={sources}
          activeCitation={activeCitation}
          isGenerating={isGenerating}
          escalations={escalationsQuery.data?.data ?? []}
          ingestionStatus={ingestionQuery.data?.data ?? null}
          onSelectThread={(id) => void handleSelectThread(id)}
          onNewChat={handleNewChat}
          onSendMessage={(q) => void handleSendMessage(q)}
          onRegenerate={handleRegenerate}
          onFeedback={(id, v) => void handleFeedback(id, v)}
          onCitationClick={handleCitationClick}
          onResolveEscalation={(id) => void handleResolveEscalation(id)}
        />

        {/* Right Panel: Collapsible & Resizable Document Viewer */}
        {viewerOpen && viewerSource && (
          <DocumentViewerPanel
            source={viewerSource}
            pages={viewerPages}
            loadingPages={loadingPages}
            currentPage={viewerPage}
            activeCitation={activeCitation}
            widthPercent={viewerWidthPct}
            onWidthPercentChange={setViewerWidthPct}
            onPageChange={setViewerPage}
            onClose={() => setViewerOpen(false)}
          />
        )}
      </div>

      <AddSourceDialog
        open={addSourceOpen}
        onOpenChange={setAddSourceOpen}
        collections={collections}
        onCreateCollection={handleCreateCollection}
        onSourceAdded={handleSourceAdded}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title="Delete knowledge source?"
        description={
          deleteTarget
            ? `Permanently delete "${deleteTarget.title}" along with its pages, chunks, and vector embeddings?`
            : ""
        }
        confirmLabel="Delete source"
        destructive
        loading={deleting}
        onConfirm={() => void handleConfirmDeleteSource()}
      />
    </div>
  );
}
