"use client";

import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Globe,
  RefreshCw,
  Play,
  Pause,
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  ScrollText,
  Plus,
  Search,
  PlugZap,
  BookOpen,
} from "lucide-react";
import { Badge, Button, Dialog, Input, Select, Tabs, useToast } from "@/components/ui";
import { apiClient, OfflineError } from "@/lib/api";
import { formatRelativeTime } from "@/lib/utils";
import type {
  CollectionItem,
  SitemapArticleItem,
  SitemapConnectionTestResult,
  SitemapSourceItem,
  SitemapSyncRunItem,
} from "@/lib/types";

export interface SitemapManagerDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  collections: CollectionItem[];
  onOpenSourceViewer?: (sourceId: string) => void;
  onSyncCompleted?: () => void;
}

const DEFAULT_BD_NAME = "Brilliant Directories Support";
const DEFAULT_BD_URL = "https://support.brilliantdirectories.com/support/sitemap.xml";

export function SitemapManagerDialog({
  open,
  onOpenChange,
  collections,
  onOpenSourceViewer,
  onSyncCompleted,
}: SitemapManagerDialogProps) {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  const [activeTab, setActiveTab] = React.useState<"overview" | "articles" | "logs">("overview");
  const [showAddForm, setShowAddForm] = React.useState(false);

  const [newName, setNewName] = React.useState(DEFAULT_BD_NAME);
  const [newUrl, setNewUrl] = React.useState(DEFAULT_BD_URL);
  const [newCollectionId, setNewCollectionId] = React.useState("");
  const [batchLimit, setBatchLimit] = React.useState<string>("50");

  const [articleStatusFilter, setArticleStatusFilter] = React.useState<string>("");
  const [articleSearch, setArticleSearch] = React.useState("");

  const [actionBusy, setActionBusy] = React.useState<string | null>(null);
  const [testResult, setTestResult] = React.useState<SitemapConnectionTestResult | null>(null);

  React.useEffect(() => {
    if (!newCollectionId && collections.length > 0) {
      const def = collections.find((c) => c.isDefault) ?? collections[0];
      setNewCollectionId(def.id);
    }
  }, [collections, newCollectionId]);

  const sitemapsQuery = useQuery({
    queryKey: ["knowledge-sitemaps"],
    queryFn: () => apiClient.getSitemaps(),
    enabled: open,
    refetchInterval: (q) => {
      const list = q.state.data?.data ?? [];
      const activeRunning = list.some(
        (s) => s.lastSyncStatus === "running" || s.lastSyncStatus === "queued"
      );
      return activeRunning ? 3000 : false;
    },
  });

  const sitemaps = React.useMemo(
    () => sitemapsQuery.data?.data ?? [],
    [sitemapsQuery.data]
  );

  React.useEffect(() => {
    if (sitemaps.length > 0 && (!selectedId || !sitemaps.some((s) => s.id === selectedId))) {
      setSelectedId(sitemaps[0].id);
      setShowAddForm(false);
    } else if (open && !sitemapsQuery.isLoading && sitemaps.length === 0) {
      setShowAddForm(true);
    }
  }, [sitemaps, selectedId, open, sitemapsQuery.isLoading]);

  const activeSitemap: SitemapSourceItem | null =
    sitemaps.find((s) => s.id === selectedId) ?? sitemaps[0] ?? null;

  const articlesQuery = useQuery({
    queryKey: ["knowledge-sitemap-articles", activeSitemap?.id, articleStatusFilter, articleSearch],
    queryFn: () =>
      apiClient.getSitemapArticles(activeSitemap!.id, {
        status: articleStatusFilter || undefined,
        search: articleSearch.trim() || undefined,
        limit: 100,
      }),
    enabled: open && Boolean(activeSitemap) && activeTab === "articles",
  });

  const logsQuery = useQuery({
    queryKey: ["knowledge-sitemap-logs", activeSitemap?.id],
    queryFn: () => apiClient.getSitemapLogs(activeSitemap!.id, 20),
    enabled: open && Boolean(activeSitemap) && activeTab === "logs",
    refetchInterval:
      activeSitemap &&
      (activeSitemap.lastSyncStatus === "running" || activeSitemap.lastSyncStatus === "queued")
        ? 3000
        : false,
  });

  const refreshAll = async () => {
    await queryClient.invalidateQueries({ queryKey: ["knowledge-sitemaps"] });
    await queryClient.invalidateQueries({ queryKey: ["knowledge-sitemap-articles"] });
    await queryClient.invalidateQueries({ queryKey: ["knowledge-sitemap-logs"] });
    await queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
    onSyncCompleted?.();
  };

  const handleAddSource = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newUrl.trim()) return;
    setActionBusy("add");
    try {
      const created = await apiClient.createSitemap({
        name: newName.trim() || DEFAULT_BD_NAME,
        sitemap_url: newUrl.trim(),
        collection_id: newCollectionId || undefined,
        articles_only: true,
        max_concurrency: 5,
      });
      setSelectedId(created.id);
      setShowAddForm(false);
      await refreshAll();
      toast({
        title: "Sitemap source saved",
        description: `${created.name} is ready for connection testing and ingestion.`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Failed to add sitemap source",
        description:
          err instanceof OfflineError
            ? "Backend API is unreachable."
            : err instanceof Error
              ? err.message
              : "Unexpected error",
        variant: "error",
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handleTestConnection = async () => {
    if (!activeSitemap) return;
    setActionBusy("test");
    try {
      const res = await apiClient.testSitemapConnection(activeSitemap.id);
      setTestResult(res);
      await refreshAll();
      toast({
        title: res.reachable && res.xmlValid && res.robotsAllowed ? "Connection verified" : "Connection issue",
        description: res.error
          ? res.error
          : `Discovered ${res.articleUrlsDiscovered} support articles (${res.totalUrlsDiscovered} total URLs) in ${res.latencyMs}ms.`,
        variant: res.reachable && res.xmlValid && res.robotsAllowed ? "success" : "warning",
      });
    } catch (err) {
      toast({
        title: "Connection test failed",
        description: err instanceof Error ? err.message : "Error testing sitemap",
        variant: "error",
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handleSyncAction = async (action: "ingest" | "sync" | "retry-failed") => {
    if (!activeSitemap) return;
    setActionBusy(action);
    try {
      const parsedLimit =
        batchLimit === "all" ? undefined : Number.parseInt(batchLimit, 10) || undefined;
      const res = await apiClient.triggerSitemapSync(activeSitemap.id, action, {
        max_articles: parsedLimit,
        run_in_background: true,
      });
      await refreshAll();
      const label =
        action === "ingest"
          ? "Full ingestion started"
          : action === "sync"
            ? "Incremental sync started"
            : "Retry failed articles started";
      toast({
        title: label,
        description: res.queued
          ? "Running in background; progress updates automatically every 3 seconds."
          : `Status: ${res.status}`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Synchronization failed",
        description: err instanceof Error ? err.message : "Unable to start sync",
        variant: "error",
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handlePauseResume = async () => {
    if (!activeSitemap) return;
    setActionBusy("pause-resume");
    try {
      if (activeSitemap.isPaused) {
        await apiClient.resumeSitemap(activeSitemap.id);
        toast({ title: "Source resumed", variant: "success" });
      } else {
        await apiClient.pauseSitemap(activeSitemap.id);
        toast({ title: "Source paused", variant: "info" });
      }
      await refreshAll();
    } catch (err) {
      toast({
        title: "Status update failed",
        description: err instanceof Error ? err.message : "Unable to update source state",
        variant: "error",
      });
    } finally {
      setActionBusy(null);
    }
  };

  const connectionBadgeVariant = (status: string) => {
    if (status === "connected") return "success" as const;
    if (status === "error") return "error" as const;
    return "neutral" as const;
  };

  const syncBadgeVariant = (status: string) => {
    if (status === "completed") return "success" as const;
    if (status === "running" || status === "queued") return "warning" as const;
    if (status === "failed") return "error" as const;
    return "neutral" as const;
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Sitemap Knowledge Sources"
      description="Manage XML sitemap feeds, incremental article synchronization, failed URL retries, and crawl logs."
      maxWidthClass="max-w-4xl"
    >
      <div className="space-y-4">
        {/* Source Selector Bar + Add Source Button */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-3">
          <div className="flex flex-wrap items-center gap-2">
            {sitemaps.map((sm) => (
              <button
                key={sm.id}
                type="button"
                onClick={() => {
                  setSelectedId(sm.id);
                  setShowAddForm(false);
                }}
                className={`inline-flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
                  activeSitemap?.id === sm.id && !showAddForm
                    ? "border-[#2563EB] bg-[#EFF6FF] text-[#1D4ED8]"
                    : "border-[#E2E8F0] bg-[#FFFFFF] text-[#0F172A] hover:bg-[#F8FAFC]"
                }`}
              >
                <Globe className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>{sm.name}</span>
                {sm.isPaused && <Badge variant="warning">Paused</Badge>}
              </button>
            ))}
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowAddForm((prev) => !prev)}
          >
            <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>{showAddForm ? "Cancel Add" : "Add Source"}</span>
          </Button>
        </div>

        {/* Add Sitemap Source Form */}
        {showAddForm && (
          <form
            onSubmit={(e) => void handleAddSource(e)}
            className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold text-[#0F172A]">
                Configure XML Sitemap Source
              </h3>
              <button
                type="button"
                onClick={() => {
                  setNewName(DEFAULT_BD_NAME);
                  setNewUrl(DEFAULT_BD_URL);
                }}
                className="text-[11px] font-medium text-[#2563EB] hover:underline cursor-pointer"
              >
                Use Brilliant Directories Support preset
              </button>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Input
                label="Source Name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder={DEFAULT_BD_NAME}
                required
              />
              <Select
                label="Target Collection"
                value={newCollectionId}
                onChange={(e) => setNewCollectionId(e.target.value)}
                options={collections.map((c) => ({ value: c.id, label: c.name }))}
              />
            </div>

            <Input
              label="Sitemap URL"
              value={newUrl}
              onChange={(e) => setNewUrl(e.target.value)}
              placeholder={DEFAULT_BD_URL}
              required
            />

            <div className="flex items-center justify-end gap-2 pt-1">
              <Button type="submit" variant="primary" size="sm" loading={actionBusy === "add"}>
                <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Save Sitemap Source</span>
              </Button>
            </div>
          </form>
        )}

        {/* Active Sitemap Management Panel */}
        {activeSitemap && !showAddForm && (
          <div className="space-y-4">
            {/* Header Summary */}
            <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-[#0F172A]">
                      {activeSitemap.name}
                    </h3>
                    <Badge variant="neutral">{activeSitemap.sourceType}</Badge>
                    <Badge variant={connectionBadgeVariant(activeSitemap.connectionStatus)}>
                      Connection: {activeSitemap.connectionStatus}
                    </Badge>
                    <Badge variant={syncBadgeVariant(activeSitemap.lastSyncStatus)}>
                      Sync: {activeSitemap.lastSyncStatus}
                    </Badge>
                    {activeSitemap.isPaused && <Badge variant="warning">Paused</Badge>}
                  </div>
                  <a
                    href={activeSitemap.sitemapUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-[#2563EB] hover:underline break-all"
                  >
                    <span>{activeSitemap.sitemapUrl}</span>
                    <ExternalLink className="h-3 w-3 shrink-0" strokeWidth={1.5} />
                  </a>
                </div>

                <div className="text-right text-[11px] text-[#64748B]">
                  <div>Last synchronized</div>
                  <div className="font-mono text-[#0F172A]">
                    {activeSitemap.lastSyncedAt
                      ? formatRelativeTime(activeSitemap.lastSyncedAt)
                      : "Never"}
                  </div>
                </div>
              </div>

              {activeSitemap.lastError && (
                <div className="flex items-start gap-2 rounded border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#DC2626]">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.5} />
                  <span>{activeSitemap.lastError}</span>
                </div>
              )}

              {/* Metrics Strip */}
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5 pt-1">
                <div className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
                  <div className="text-[11px] text-[#64748B]">URLs Discovered</div>
                  <div className="mt-0.5 font-mono text-base font-semibold text-[#0F172A] tabular-nums">
                    {activeSitemap.totalUrlsDiscovered}
                  </div>
                </div>
                <div className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
                  <div className="text-[11px] text-[#64748B]">Indexed Articles</div>
                  <div className="mt-0.5 font-mono text-base font-semibold text-[#16A34A] tabular-nums">
                    {activeSitemap.ingestedCount}
                  </div>
                </div>
                <div className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
                  <div className="text-[11px] text-[#64748B]">Failed Articles</div>
                  <div className="mt-0.5 font-mono text-base font-semibold text-[#DC2626] tabular-nums">
                    {activeSitemap.failedCount}
                  </div>
                </div>
                <div className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
                  <div className="text-[11px] text-[#64748B]">Inactive / Removed</div>
                  <div className="mt-0.5 font-mono text-base font-semibold text-[#64748B] tabular-nums">
                    {activeSitemap.inactiveCount}
                  </div>
                </div>
                <div className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
                  <div className="text-[11px] text-[#64748B]">Indexed Chunks</div>
                  <div className="mt-0.5 font-mono text-base font-semibold text-[#2563EB] tabular-nums">
                    {activeSitemap.totalChunks}
                  </div>
                </div>
              </div>

              {/* Action Controls */}
              <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#E2E8F0]">
                <Button
                  variant="outline"
                  size="sm"
                  loading={actionBusy === "test"}
                  onClick={() => void handleTestConnection()}
                >
                  <PlugZap className="h-3.5 w-3.5" strokeWidth={1.5} />
                  <span>Test Connection</span>
                </Button>

                <Button
                  variant="primary"
                  size="sm"
                  disabled={activeSitemap.isPaused}
                  loading={actionBusy === "ingest"}
                  onClick={() => void handleSyncAction("ingest")}
                >
                  <Play className="h-3.5 w-3.5" strokeWidth={1.5} />
                  <span>Start Full Ingestion</span>
                </Button>

                <Button
                  variant="outline"
                  size="sm"
                  disabled={activeSitemap.isPaused}
                  loading={actionBusy === "sync"}
                  onClick={() => void handleSyncAction("sync")}
                >
                  <RefreshCw className="h-3.5 w-3.5" strokeWidth={1.5} />
                  <span>Sync Updates</span>
                </Button>

                <Button
                  variant="outline"
                  size="sm"
                  disabled={activeSitemap.isPaused || activeSitemap.failedCount === 0}
                  loading={actionBusy === "retry-failed"}
                  onClick={() => void handleSyncAction("retry-failed")}
                >
                  <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
                  <span>Retry Failed Articles</span>
                </Button>

                <Button
                  variant="outline"
                  size="sm"
                  loading={actionBusy === "pause-resume"}
                  onClick={() => void handlePauseResume()}
                >
                  {activeSitemap.isPaused ? (
                    <>
                      <Play className="h-3.5 w-3.5 text-[#16A34A]" strokeWidth={1.5} />
                      <span>Resume Source</span>
                    </>
                  ) : (
                    <>
                      <Pause className="h-3.5 w-3.5 text-[#D97706]" strokeWidth={1.5} />
                      <span>Pause Source</span>
                    </>
                  )}
                </Button>

                <div className="ml-auto flex items-center gap-1.5">
                  <span className="text-[11px] text-[#64748B]">Batch cap:</span>
                  <select
                    aria-label="Sync batch cap"
                    value={batchLimit}
                    onChange={(e) => setBatchLimit(e.target.value)}
                    className="h-7 rounded border border-[#E2E8F0] bg-[#FFFFFF] px-2 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                  >
                    <option value="25">25 articles</option>
                    <option value="50">50 articles</option>
                    <option value="200">200 articles</option>
                    <option value="all">All articles</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Sub-views: Overview / View Indexed Articles / View Ingestion Logs */}
            <Tabs
              value={activeTab}
              onChange={(v) => setActiveTab(v as "overview" | "articles" | "logs")}
              tabs={[
                { id: "overview", label: "Connection & Sync Details" },
                {
                  id: "articles",
                  label: "View Indexed Articles",
                  count: activeSitemap.ingestedCount + activeSitemap.failedCount,
                },
                { id: "logs", label: "View Ingestion Logs" },
              ]}
            />

            {activeTab === "overview" && (
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2 text-xs text-[#475569]">
                {testResult ? (
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2 font-semibold text-[#0F172A]">
                      <CheckCircle2
                        className={`h-4 w-4 ${
                          testResult.reachable && testResult.xmlValid && testResult.robotsAllowed
                            ? "text-[#16A34A]"
                            : "text-[#D97706]"
                        }`}
                        strokeWidth={1.5}
                      />
                      <span>Latest Live Connectivity Check</span>
                    </div>
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 pt-1">
                      <div>
                        <span className="text-[#64748B]">Reachable:</span>{" "}
                        <span className="font-mono text-[#0F172A]">
                          {testResult.reachable ? "Yes" : "No"}
                        </span>
                      </div>
                      <div>
                        <span className="text-[#64748B]">robots.txt:</span>{" "}
                        <span className="font-mono text-[#0F172A]">
                          {testResult.robotsAllowed ? "Allowed" : "Disallowed"}
                        </span>
                      </div>
                      <div>
                        <span className="text-[#64748B]">Article URLs:</span>{" "}
                        <span className="font-mono text-[#0F172A]">
                          {testResult.articleUrlsDiscovered}
                        </span>
                      </div>
                      <div>
                        <span className="text-[#64748B]">Latency:</span>{" "}
                        <span className="font-mono text-[#0F172A]">{testResult.latencyMs}ms</span>
                      </div>
                    </div>
                  </div>
                ) : (
                  <p>
                    Use <strong>Test Connection</strong> to validate sitemap XML and robots.txt rules, or switch to{" "}
                    <strong>View Indexed Articles</strong> and <strong>View Ingestion Logs</strong> above.
                  </p>
                )}
              </div>
            )}

            {activeTab === "articles" && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative flex-1 min-w-[200px]">
                    <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#64748B]" />
                    <input
                      type="text"
                      value={articleSearch}
                      onChange={(e) => setArticleSearch(e.target.value)}
                      placeholder="Filter articles by title or URL..."
                      className="h-8 w-full rounded border border-[#E2E8F0] bg-[#FFFFFF] pl-8 pr-3 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                    />
                  </div>
                  <select
                    aria-label="Filter article status"
                    value={articleStatusFilter}
                    onChange={(e) => setArticleStatusFilter(e.target.value)}
                    className="h-8 rounded border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                  >
                    <option value="">All statuses</option>
                    <option value="indexed">Indexed</option>
                    <option value="failed">Failed</option>
                    <option value="inactive">Inactive / Removed</option>
                  </select>
                </div>

                <div className="max-h-72 overflow-y-auto rounded-lg border border-[#E2E8F0] divide-y divide-[#E2E8F0]">
                  {articlesQuery.isLoading ? (
                    <div className="p-4 text-xs text-[#64748B]">Loading discovered articles...</div>
                  ) : (articlesQuery.data?.length ?? 0) === 0 ? (
                    <div className="p-6 text-center text-xs text-[#64748B]">
                      No articles found for this filter. Run <strong>Start Full Ingestion</strong> or{" "}
                      <strong>Sync Updates</strong> first.
                    </div>
                  ) : (
                    (articlesQuery.data as SitemapArticleItem[]).map((art) => (
                      <div
                        key={art.id}
                        className="flex items-start justify-between gap-3 px-3.5 py-2.5 text-xs hover:bg-[#F8FAFC]"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-[#0F172A] truncate">
                              {art.title}
                            </span>
                            <Badge
                              variant={
                                art.status === "indexed"
                                  ? "success"
                                  : art.status === "failed"
                                    ? "error"
                                    : "neutral"
                              }
                            >
                              {art.status}
                            </Badge>
                          </div>
                          <div className="flex items-center gap-3 text-[11px] text-[#64748B]">
                            <a
                              href={art.articleUrl}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-[#2563EB] hover:underline truncate max-w-md"
                            >
                              <span className="truncate">{art.articleUrl}</span>
                              <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                            </a>
                            <span className="font-mono">{art.chunkCount} chunks</span>
                          </div>
                          {art.errorMessage && (
                            <p className="text-[11px] text-[#DC2626]">{art.errorMessage}</p>
                          )}
                        </div>

                        {art.sourceId && art.isActive && onOpenSourceViewer && (
                          <Button
                            variant="outline"
                            size="xs"
                            onClick={() => {
                              onOpenSourceViewer(art.sourceId!);
                              onOpenChange(false);
                            }}
                          >
                            <BookOpen className="h-3 w-3" strokeWidth={1.5} />
                            <span>View</span>
                          </Button>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {activeTab === "logs" && (
              <div className="max-h-72 overflow-y-auto rounded-lg border border-[#E2E8F0] divide-y divide-[#E2E8F0]">
                {logsQuery.isLoading ? (
                  <div className="p-4 text-xs text-[#64748B]">Loading synchronization logs...</div>
                ) : (logsQuery.data?.length ?? 0) === 0 ? (
                  <div className="p-6 text-center text-xs text-[#64748B]">
                    No synchronization runs recorded yet.
                  </div>
                ) : (
                  (logsQuery.data as SitemapSyncRunItem[]).map((run) => (
                    <div key={run.id} className="p-3.5 text-xs space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <ScrollText className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
                          <span className="font-semibold text-[#0F172A] uppercase tracking-wide text-[11px]">
                            {run.runType}
                          </span>
                          <Badge variant={syncBadgeVariant(run.status)}>{run.status}</Badge>
                        </div>
                        <span className="font-mono text-[11px] text-[#64748B]">
                          {formatRelativeTime(run.startedAt)}
                        </span>
                      </div>

                      <div className="flex flex-wrap gap-3 font-mono text-[11px] text-[#475569]">
                        <span>discovered: {run.discoveredUrls}</span>
                        <span className="text-[#16A34A]">new: {run.newArticles}</span>
                        <span className="text-[#2563EB]">updated: {run.updatedArticles}</span>
                        <span>unchanged: {run.unchangedArticles}</span>
                        <span>inactive: {run.deactivatedArticles}</span>
                        <span className="text-[#DC2626]">failed: {run.failedArticles}</span>
                      </div>

                      {run.errorMessage && (
                        <p className="text-[11px] text-[#DC2626]">{run.errorMessage}</p>
                      )}

                      {run.logsJson.length > 0 && (
                        <div className="rounded border border-[#E2E8F0] bg-[#F8FAFC] p-2 space-y-1 font-mono text-[11px]">
                          {run.logsJson.slice(-6).map((entry, idx) => (
                            <div
                              key={idx}
                              className={
                                entry.level === "error"
                                  ? "text-[#DC2626]"
                                  : "text-[#475569]"
                              }
                            >
                              [{String(entry.level || "info")}]{" "}
                              {entry.url ? `${String(entry.url)} — ` : ""}
                              {String(entry.message || "")}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </Dialog>
  );
}
