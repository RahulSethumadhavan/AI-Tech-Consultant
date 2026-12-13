"use client";

import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { SourcesPanel } from "@/components/knowledge/SourcesPanel";
import { ChatPanel } from "@/components/knowledge/ChatPanel";
import { DocumentViewerPanel } from "@/components/knowledge/DocumentViewerPanel";
import { AddSourceDialog } from "@/components/knowledge/AddSourceDialog";
import { SitemapManagerDialog } from "@/components/knowledge/SitemapManagerDialog";
import { Button, ConfirmDialog, ErrorBanner, Input, useToast } from "@/components/ui";
import {
  DEFAULT_LOGIN_EMAIL,
  DEFAULT_LOGIN_PASSWORD,
  useAuth,
} from "@/components/providers/AppProviders";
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
  SitemapSourceItem,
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
  const { isAuthenticated, login, devLogin } = useAuth();
  const [loginEmail, setLoginEmail] = React.useState(DEFAULT_LOGIN_EMAIL);
  const [loginPassword, setLoginPassword] = React.useState(DEFAULT_LOGIN_PASSWORD);
  const [signingIn, setSigningIn] = React.useState(false);

  const [isOfflineMode, setIsOfflineMode] = React.useState(false);
  const [authRequired, setAuthRequired] = React.useState(false);

  const sitemapsQuery = useQuery({
    queryKey: ["knowledge-sitemaps", isAuthenticated],
    queryFn: async () => {
      try {
        return await apiClient.getSitemaps();
      } catch {
        return { data: [] as SitemapSourceItem[], isOffline: false };
      }
    },
    refetchInterval: (q) => {
      const list = q.state.data?.data ?? [];
      const active = list.some(
        (s) => s.lastSyncStatus === "running" || s.lastSyncStatus === "queued"
      );
      return active ? 3000 : false;
    },
  });

  const isSitemapSyncActive = React.useMemo(
    () =>
      (sitemapsQuery.data?.data ?? []).some(
        (s) => s.lastSyncStatus === "running" || s.lastSyncStatus === "queued"
      ),
    [sitemapsQuery.data]
  );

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
    refetchInterval: isSitemapSyncActive ? 3000 : false,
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
    refetchInterval: isSitemapSyncActive ? 3000 : false,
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
  const [sitemapManagerOpen, setSitemapManagerOpen] = React.useState(false);
  const [deleteTarget, setDeleteTarget] = React.useState<KnowledgeSource | null>(null);
  const [bulkDeleteIds, setBulkDeleteIds] = React.useState<string[]>([]);
  const [deleteThreadIds, setDeleteThreadIds] = React.useState<string[]>([]);
  const [deleting, setDeleting] = React.useState(false);

  const offlineViewerInitializedRef = React.useRef(false);
  const knownSourceIdsRef = React.useRef<Set<string> | null>(null);
  const autoStartedBdRef = React.useRef(false);

  React.useEffect(() => {
    if (!sourcesQuery.data) return;
    const list = sourcesQuery.data.data;
    setSources(list);
    setSelectedSourceIds((prev) => {
      if (knownSourceIdsRef.current === null) {
        knownSourceIdsRef.current = new Set(list.map((s) => s.id));
        return list.map((s) => s.id);
      }
      const prevKnown = knownSourceIdsRef.current;
      const newIds = list.filter((s) => !prevKnown.has(s.id)).map((s) => s.id);
      knownSourceIdsRef.current = new Set(list.map((s) => s.id));
      const existingSet = new Set(list.map((s) => s.id));
      const kept = prev.filter((id) => existingSet.has(id));
      return Array.from(new Set([...newIds, ...kept]));
    });
    if (sourcesQuery.data.isOffline && list.length > 0 && !offlineViewerInitializedRef.current) {
      offlineViewerInitializedRef.current = true;
      setViewerSourceId(list[0].id);
      setViewerPages(list[0].pages);
      setViewerOpen(true);
    }
  }, [sourcesQuery.data]);

  const ensureBrilliantDirectoriesIngestion = React.useCallback(async () => {
    if (autoStartedBdRef.current || isOfflineMode || authRequired) return;
    if (!sitemapsQuery.data || sitemapsQuery.data.isOffline) return;

    const list = sitemapsQuery.data.data;
    const primary = list[0];

    // Only auto-start if no sitemap exists yet, or if the primary sitemap is idle with 0 ingested articles
    const shouldCreateAndStart = list.length === 0;
    const shouldStartExisting =
      Boolean(primary) &&
      !primary.isPaused &&
      primary.lastSyncStatus === "idle" &&
      primary.ingestedCount === 0;

    if (!shouldCreateAndStart && !shouldStartExisting) {
      autoStartedBdRef.current = true;
      return;
    }

    autoStartedBdRef.current = true;
    try {
      const targetSitemap = shouldCreateAndStart
        ? await apiClient.createSitemap({
            name: "Brilliant Directories Support",
            sitemap_url: "https://support.brilliantdirectories.com/support/sitemap.xml",
            articles_only: true,
            max_concurrency: 5,
          })
        : primary;

      await apiClient.triggerSitemapSync(targetSitemap.id, "ingest", {
        max_articles: 10,
        run_in_background: true,
      });

      await queryClient.invalidateQueries({ queryKey: ["knowledge-sitemaps"] });
      await queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
      await queryClient.invalidateQueries({ queryKey: ["knowledge-ingestion-status"] });

      toast({
        title: "Brilliant Directories ingestion started",
        description: "Indexing Brilliant Directories Support docs in the background.",
        variant: "info",
      });
    } catch {
      // Allow manual retry via Manage Sitemaps if auto-start fails
    }
  }, [isOfflineMode, authRequired, sitemapsQuery.data, queryClient, toast]);

  React.useEffect(() => {
    if (!sitemapsQuery.data || sitemapsQuery.data.isOffline || authRequired) return;
    void ensureBrilliantDirectoriesIngestion();
  }, [sitemapsQuery.data, authRequired, ensureBrilliantDirectoriesIngestion]);

  React.useEffect(() => {
    if (collectionsQuery.data) setCollections(collectionsQuery.data.data);
  }, [collectionsQuery.data]);

  React.useEffect(() => {
    if (!conversationsQuery.data) return;
    if (conversationsQuery.data.isOffline) {
      setThreads(DEMO_CHAT_THREADS);
      setActiveThreadId((prev) => {
        if (!prev && DEMO_CHAT_THREADS[0]) {
          setActiveCitation(DEMO_CHAT_THREADS[0].messages[1]?.citations?.[0] ?? null);
          return DEMO_CHAT_THREADS[0].id;
        }
        return prev;
      });
    } else {
      const incoming = conversationsQuery.data.data;
      setThreads((prev) => {
        const msgById = new Map(prev.map((t) => [t.id, t.messages]));
        const incomingIds = new Set(incoming.map((t) => t.id));
        const merged = incoming.map((t) => ({
          ...t,
          messages: t.messages.length > 0 ? t.messages : (msgById.get(t.id) ?? []),
        }));
        const extra = prev.filter((t) => !incomingIds.has(t.id) && t.messages.length > 0);
        return [...extra, ...merged];
      });
    }
  }, [conversationsQuery.data]);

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

  const handleSelectAllToggle = (visibleIds: string[]) => {
    if (visibleIds.length === 0) return;
    setSelectedSourceIds((prev) => {
      const allVisibleSelected = visibleIds.every((id) => prev.includes(id));
      if (allVisibleSelected) {
        const visSet = new Set(visibleIds);
        return prev.filter((id) => !visSet.has(id));
      }
      return Array.from(new Set([...prev, ...visibleIds]));
    });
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
      let modelUsed = apiRes.data.modelUsed || "Grounded";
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
        modelUsed = "Offline preview";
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

  const handleSourceAdded = (added: KnowledgeSource | KnowledgeSource[]) => {
    const addedList = Array.isArray(added) ? added : [added];
    if (addedList.length === 0) return;

    const addedIds = addedList.map((s) => s.id);
    const addedIdSet = new Set(addedIds);
    if (knownSourceIdsRef.current) {
      addedIds.forEach((id) => knownSourceIdsRef.current?.add(id));
    }

    setSources((prev) => [...addedList, ...prev.filter((s) => !addedIdSet.has(s.id))]);
    setSelectedSourceIds((prev) => Array.from(new Set([...addedIds, ...prev])));
    handleOpenSourceViewer(addedList[0].id);

    void queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
    void queryClient.invalidateQueries({ queryKey: ["knowledge-ingestion-status"] });
    void queryClient.invalidateQueries({ queryKey: ["knowledge-collections"] });
    void ensureBrilliantDirectoriesIngestion();

    toast({
      title: addedList.length === 1 ? "Source indexed" : `${addedList.length} sources indexed`,
      description:
        addedList.length === 1
          ? `${addedList[0].title} added to Knowledge Brain scope.`
          : `Added ${addedList.length} sources to Knowledge Brain scope.`,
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
      void queryClient.invalidateQueries({ queryKey: ["knowledge-sitemaps"] });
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

  const handleConfirmBulkDeleteSources = async () => {
    if (bulkDeleteIds.length === 0) return;
    setDeleting(true);
    const idSet = new Set(bulkDeleteIds);
    try {
      if (!isOfflineMode) {
        await apiClient.bulkDeleteSources(bulkDeleteIds);
      }
      setSources((prev) => prev.filter((s) => !idSet.has(s.id)));
      setSelectedSourceIds((prev) => prev.filter((id) => !idSet.has(id)));
      if (viewerSourceId && idSet.has(viewerSourceId)) {
        setViewerOpen(false);
        setViewerSourceId(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["knowledge-sitemaps"] });
      void queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
      toast({
        title: "Selected sources deleted",
        description: `Removed ${bulkDeleteIds.length} knowledge sources.`,
        variant: "info",
      });
    } catch (err) {
      if (err instanceof OfflineError) {
        setSources((prev) => prev.filter((s) => !idSet.has(s.id)));
        setSelectedSourceIds((prev) => prev.filter((id) => !idSet.has(id)));
      } else {
        toast({
          title: "Bulk delete failed",
          description: err instanceof Error ? err.message : "Unable to delete selected sources",
          variant: "error",
        });
      }
    } finally {
      setDeleting(false);
      setBulkDeleteIds([]);
    }
  };

  const handleConfirmDeleteThreads = async () => {
    if (deleteThreadIds.length === 0) return;
    setDeleting(true);
    const idSet = new Set(deleteThreadIds);
    const backendIds = deleteThreadIds.filter((id) => !id.startsWith("temp-"));
    try {
      if (!isOfflineMode && backendIds.length > 0) {
        await apiClient.bulkDeleteConversations(backendIds);
      }
      setThreads((prev) => prev.filter((t) => !idSet.has(t.id)));
      if (activeThreadId && idSet.has(activeThreadId)) {
        setActiveThreadId(null);
        setActiveCitation(null);
      }
      toast({
        title: deleteThreadIds.length === 1 ? "Conversation deleted" : "Conversations deleted",
        description: `Removed ${deleteThreadIds.length} recent chat${deleteThreadIds.length === 1 ? "" : "s"}.`,
        variant: "info",
      });
    } catch (err) {
      toast({
        title: "Failed to delete conversations",
        description: err instanceof Error ? err.message : "Unable to delete conversations",
        variant: "error",
      });
    } finally {
      setDeleting(false);
      setDeleteThreadIds([]);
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
      setAuthRequired(false);
      await queryClient.invalidateQueries();
      toast({ title: "Authenticated via Dev Login", variant: "success" });
    } catch (err) {
      toast({
        title: "Dev login failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    }
  };

  const handleInlineLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!loginEmail.trim() || !loginPassword) return;
    setSigningIn(true);
    try {
      await login(loginEmail.trim(), loginPassword);
      setAuthRequired(false);
      await queryClient.invalidateQueries();
      toast({ title: "Signed in", variant: "success" });
    } catch (err) {
      toast({
        title: "Sign in failed",
        description: err instanceof Error ? err.message : "Invalid credentials",
        variant: "error",
      });
    } finally {
      setSigningIn(false);
    }
  };

  if (authRequired) {
    return (
      <div className="flex h-full items-center justify-center p-6 bg-[#F8FAFC]">
        <div className="max-w-md w-full rounded-xl border border-[#E2E8F0] bg-[#FFFFFF] p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#EFF6FF] text-[#2563EB]">
              <KeyRound className="h-4 w-4" strokeWidth={1.5} />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Sign in to Knowledge Brain
              </h2>
              <p className="text-xs text-[#64748B]">
                Authenticate with your consultant account to access sources and RAG Q&amp;A.
              </p>
            </div>
          </div>

          <form onSubmit={(e) => void handleInlineLogin(e)} className="space-y-3">
            <Input
              label="Consultant email"
              type="email"
              placeholder="admin@aitechconsultant.com"
              value={loginEmail}
              onChange={(e) => setLoginEmail(e.target.value)}
              required
            />
            <Input
              label="Password"
              type="password"
              placeholder="Enter your password"
              value={loginPassword}
              onChange={(e) => setLoginPassword(e.target.value)}
              required
            />
            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={() => void handleQuickDevLogin()}
                className="text-xs text-[#64748B] hover:text-[#0F172A] underline cursor-pointer"
              >
                Use local dev session
              </button>
              <Button type="submit" variant="primary" size="sm" loading={signingIn}>
                Sign in
              </Button>
            </div>
          </form>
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
            sitemaps={sitemapsQuery.data?.data ?? []}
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
            onRequestBulkDelete={(ids) => setBulkDeleteIds(ids)}
            onOpenAddSource={() => setAddSourceOpen(true)}
            onOpenSitemapManager={() => setSitemapManagerOpen(true)}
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
          onRequestDeleteThreads={(ids) => setDeleteThreadIds(ids)}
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

      <SitemapManagerDialog
        open={sitemapManagerOpen}
        onOpenChange={setSitemapManagerOpen}
        collections={collections}
        onOpenSourceViewer={(sourceId) => void handleOpenSourceViewer(sourceId)}
        onSyncCompleted={() => {
          void queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
        }}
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

      <ConfirmDialog
        open={bulkDeleteIds.length > 0}
        onOpenChange={(open) => {
          if (!open) setBulkDeleteIds([]);
        }}
        title={`Delete ${bulkDeleteIds.length} selected source${bulkDeleteIds.length === 1 ? "" : "s"}?`}
        description={`Permanently delete ${bulkDeleteIds.length} selected knowledge source${bulkDeleteIds.length === 1 ? "" : "s"} along with their pages, chunks, and vector embeddings?`}
        confirmLabel={`Delete (${bulkDeleteIds.length})`}
        destructive
        loading={deleting}
        onConfirm={() => void handleConfirmBulkDeleteSources()}
      />

      <ConfirmDialog
        open={deleteThreadIds.length > 0}
        onOpenChange={(open) => {
          if (!open) setDeleteThreadIds([]);
        }}
        title={`Delete ${deleteThreadIds.length} recent conversation${deleteThreadIds.length === 1 ? "" : "s"}?`}
        description={`Permanently delete ${deleteThreadIds.length} selected conversation${deleteThreadIds.length === 1 ? "" : "s"} and associated message history?`}
        confirmLabel={`Delete (${deleteThreadIds.length})`}
        destructive
        loading={deleting}
        onConfirm={() => void handleConfirmDeleteThreads()}
      />
    </div>
  );
}
