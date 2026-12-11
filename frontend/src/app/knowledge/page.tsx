"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { SourcesPanel } from "@/components/knowledge/SourcesPanel";
import { ChatPanel } from "@/components/knowledge/ChatPanel";
import { DocumentViewerPanel } from "@/components/knowledge/DocumentViewerPanel";
import { AddSourceDialog } from "@/components/knowledge/AddSourceDialog";
import { useToast } from "@/components/ui";
import { apiClient } from "@/lib/api";
import { DEMO_CHAT_THREADS, DEMO_SOURCES, DEMO_USAGE_TELEMETRY } from "@/lib/mock-data";
import type { ChatMessage, ChatThread, CitationItem, KnowledgeSource } from "@/lib/types";

function buildGroundedDemoReply(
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
    answer: `Based on the selected Knowledge Brain sources, here are the grounded findings:\n\n${bullets}\n\nClick any inline citation badge above to inspect and highlight the exact passage in the Document Viewer.`,
    citations,
  };
}

export default function KnowledgeBrainPage() {
  const { toast } = useToast();

  const { data: sourcesResult } = useQuery({
    queryKey: ["knowledge-sources"],
    queryFn: () => apiClient.getSources(),
  });

  const [sources, setSources] = React.useState<KnowledgeSource[]>(DEMO_SOURCES);
  React.useEffect(() => {
    if (sourcesResult?.data?.length) {
      setSources(sourcesResult.data);
    }
  }, [sourcesResult]);

  const [selectedSourceIds, setSelectedSourceIds] = React.useState<string[]>(() =>
    DEMO_SOURCES.map((s) => s.id)
  );
  const [sourcesCollapsed, setSourcesCollapsed] = React.useState(false);

  const [threads, setThreads] = React.useState<ChatThread[]>(DEMO_CHAT_THREADS);
  const [activeThreadId, setActiveThreadId] = React.useState<string | null>(
    DEMO_CHAT_THREADS[0]?.id ?? null
  );
  const [isGenerating, setIsGenerating] = React.useState(false);

  // Right Document Viewer State (open by default on desktop showing the first cited page)
  const [viewerOpen, setViewerOpen] = React.useState(true);
  const [viewerWidthPct, setViewerWidthPct] = React.useState(42);
  const [viewerSourceId, setViewerSourceId] = React.useState<string>(DEMO_SOURCES[0].id);
  const [viewerPage, setViewerPage] = React.useState<number>(1);
  const [activeCitation, setActiveCitation] = React.useState<CitationItem | null>(
    DEMO_CHAT_THREADS[0]?.messages[1]?.citations?.[0] ?? null
  );

  const [addSourceOpen, setAddSourceOpen] = React.useState(false);

  const activeThread = React.useMemo(
    () => threads.find((t) => t.id === activeThreadId) ?? null,
    [threads, activeThreadId]
  );

  const activeMessages = activeThread?.messages ?? [];

  const viewerSource =
    sources.find((s) => s.id === viewerSourceId) ?? sources[0] ?? DEMO_SOURCES[0];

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
  };

  const handleCitationClick = (citation: CitationItem) => {
    setActiveCitation(citation);
    setViewerSourceId(citation.sourceId);
    setViewerPage(citation.pageNumber);
    setViewerOpen(true);
  };

  const handleNewChat = () => {
    const newId = `thread-${Date.now()}`;
    const newThread: ChatThread = {
      id: newId,
      title: "New consultation query",
      updatedAt: new Date().toISOString(),
      messages: [],
    };
    setThreads((prev) => [newThread, ...prev]);
    setActiveThreadId(newId);
  };

  const handleSendMessage = async (question: string) => {
    let targetThreadId = activeThreadId;
    if (!targetThreadId) {
      targetThreadId = `thread-${Date.now()}`;
      const created: ChatThread = {
        id: targetThreadId,
        title: question.slice(0, 48),
        updatedAt: new Date().toISOString(),
        messages: [],
      };
      setThreads((prev) => [created, ...prev]);
      setActiveThreadId(targetThreadId);
    }

    const userMsg: ChatMessage = {
      id: `msg-u-${Date.now()}`,
      role: "user",
      content: question,
      createdAt: new Date().toISOString(),
    };

    setThreads((prev) =>
      prev.map((t) =>
        t.id === targetThreadId
          ? {
              ...t,
              title: t.messages.length === 0 ? question.slice(0, 48) : t.title,
              updatedAt: new Date().toISOString(),
              messages: [...t.messages, userMsg],
            }
          : t
      )
    );

    setIsGenerating(true);

    const scopedIds =
      selectedSourceIds.length > 0 ? selectedSourceIds : sources.map((s) => s.id);
    const apiRes = await apiClient.queryKnowledge({ question, sourceIds: scopedIds });

    let answerText = apiRes.data.answer;
    let citations = apiRes.data.citations;
    let modelUsed = apiRes.data.modelUsed || "gemini-2.5-flash";

    if (apiRes.isDemoFallback || !answerText) {
      const scopedSources = sources.filter((s) => scopedIds.includes(s.id));
      const localResult = buildGroundedDemoReply(question, scopedSources);
      answerText = localResult.answer;
      citations = localResult.citations;
      modelUsed = "gemini-2.5-flash (demo)";
    }

    const assistantMsg: ChatMessage = {
      id: `msg-a-${Date.now()}`,
      role: "assistant",
      content: answerText,
      createdAt: new Date().toISOString(),
      modelUsed,
      citations,
      feedback: null,
    };

    setThreads((prev) =>
      prev.map((t) =>
        t.id === targetThreadId
          ? {
              ...t,
              updatedAt: new Date().toISOString(),
              messages: [...t.messages, assistantMsg],
            }
          : t
      )
    );

    if (citations[0]) {
      setActiveCitation(citations[0]);
      setViewerSourceId(citations[0].sourceId);
      setViewerPage(citations[0].pageNumber);
      setViewerOpen(true);
    }

    setIsGenerating(false);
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

  const handleFeedback = (assistantMessageId: string, vote: "up" | "down") => {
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
    toast({
      title: vote === "up" ? "Marked response helpful" : "Feedback recorded for evaluation",
      variant: "info",
    });
  };

  const handleAddSource = (newSource: KnowledgeSource) => {
    setSources((prev) => [newSource, ...prev]);
    setSelectedSourceIds((prev) => [newSource.id, ...prev]);
    setViewerSourceId(newSource.id);
    setViewerPage(1);
    setActiveCitation(null);
    setViewerOpen(true);
    toast({
      title: "Source indexed",
      description: `${newSource.title} added to Knowledge Brain scope.`,
      variant: "success",
    });
  };

  return (
    <div className="flex h-full w-full overflow-hidden bg-[#FFFFFF]">
      {/* Left Panel: Sources */}
      {!sourcesCollapsed && (
        <SourcesPanel
          sources={sources}
          selectedIds={selectedSourceIds}
          activeViewerSourceId={viewerOpen ? viewerSource.id : null}
          usage={{
            ...DEMO_USAGE_TELEMETRY,
            pagesIndexed: sources.reduce((acc, s) => acc + s.pagesCount, 134),
          }}
          onToggleSelect={handleToggleSelect}
          onSelectAllToggle={handleSelectAllToggle}
          onOpenSourceViewer={handleOpenSourceViewer}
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
        onSelectThread={(id) => setActiveThreadId(id)}
        onNewChat={handleNewChat}
        onSendMessage={(q) => void handleSendMessage(q)}
        onRegenerate={handleRegenerate}
        onFeedback={handleFeedback}
        onCitationClick={handleCitationClick}
      />

      {/* Right Panel: Collapsible & Resizable Document Viewer */}
      {viewerOpen && viewerSource && (
        <DocumentViewerPanel
          source={viewerSource}
          currentPage={viewerPage}
          activeCitation={activeCitation}
          widthPercent={viewerWidthPct}
          onWidthPercentChange={setViewerWidthPct}
          onPageChange={setViewerPage}
          onClose={() => setViewerOpen(false)}
        />
      )}

      <AddSourceDialog
        open={addSourceOpen}
        onOpenChange={setAddSourceOpen}
        onAddSource={handleAddSource}
      />
    </div>
  );
}
