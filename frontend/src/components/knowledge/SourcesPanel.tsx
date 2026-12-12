"use client";

import * as React from "react";
import {
  Search,
  Plus,
  Filter,
  FileText,
  FileSpreadsheet,
  Globe,
  Image as ImageIcon,
  FileCode,
  CheckSquare,
  Square,
  Trash2,
  X,
  RefreshCw,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button, Tooltip } from "@/components/ui";
import type { KnowledgeSource, SitemapSourceItem, SourceFileType, UsageTelemetry } from "@/lib/types";

export interface SourcesPanelProps {
  sources: KnowledgeSource[];
  sitemaps?: SitemapSourceItem[];
  selectedIds: string[];
  activeViewerSourceId: string | null;
  usage: UsageTelemetry;
  onToggleSelect: (id: string) => void;
  onSelectAllToggle: (visibleIds: string[]) => void;
  onOpenSourceViewer: (sourceId: string) => void;
  onRequestDeleteSource: (source: KnowledgeSource) => void;
  onRequestBulkDelete: (sourceIds: string[]) => void;
  onOpenAddSource: () => void;
  onOpenSitemapManager: () => void;
}

function FileTypeIcon({ type }: { type: SourceFileType }) {
  const cls = "h-4 w-4 shrink-0 text-[#64748B]";
  switch (type) {
    case "csv":
      return <FileSpreadsheet className={cls} strokeWidth={1.5} />;
    case "url":
      return <Globe className={cls} strokeWidth={1.5} />;
    case "image":
      return <ImageIcon className={cls} strokeWidth={1.5} />;
    case "txt":
      return <FileCode className={cls} strokeWidth={1.5} />;
    default:
      return <FileText className={cls} strokeWidth={1.5} />;
  }
}

export function SourcesPanel({
  sources,
  sitemaps = [],
  selectedIds,
  activeViewerSourceId,
  usage,
  onToggleSelect,
  onSelectAllToggle,
  onOpenSourceViewer,
  onRequestDeleteSource,
  onRequestBulkDelete,
  onOpenAddSource,
  onOpenSitemapManager,
}: SourcesPanelProps) {
  const [searchOpen, setSearchOpen] = React.useState(false);
  const [searchQuery, setSearchQuery] = React.useState("");
  const [filterOpen, setFilterOpen] = React.useState(false);
  const [typeFilter, setTypeFilter] = React.useState<string>("all");
  const [sidebarTab, setSidebarTab] = React.useState<"all" | "recent">("all");

  const sortedSources = React.useMemo(() => {
    return [...sources].sort((a, b) => {
      const ta = Date.parse(a.updatedAt) || 0;
      const tb = Date.parse(b.updatedAt) || 0;
      return tb - ta;
    });
  }, [sources]);

  const recentSources = React.useMemo(() => sortedSources.slice(0, 15), [sortedSources]);

  const filteredSources = React.useMemo(() => {
    const base = sidebarTab === "recent" ? recentSources : sortedSources;
    return base.filter((src) => {
      const matchesText =
        src.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
        src.collectionName.toLowerCase().includes(searchQuery.toLowerCase());
      const matchesType = typeFilter === "all" || src.fileType === typeFilter;
      return matchesText && matchesType;
    });
  }, [sidebarTab, recentSources, sortedSources, searchQuery, typeFilter]);

  const allSelected =
    filteredSources.length > 0 && filteredSources.every((s) => selectedIds.includes(s.id));

  const storagePct = Math.min(100, Math.round((usage.storageUsedMb / usage.storageLimitMb) * 100));
  const pagesPct = Math.min(100, Math.round((usage.pagesIndexed / usage.pagesLimit) * 100));
  const queriesPct = Math.min(100, Math.round((usage.queriesUsed / usage.queriesLimit) * 100));

  return (
    <aside className="flex h-full w-[268px] shrink-0 flex-col border-r border-[#E2E8F0] bg-[#FFFFFF]">
      {/* Header */}
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-[#E2E8F0] px-3">
        <div className="flex items-center gap-1.5">
          <span className="text-[13px] font-semibold text-[#0F172A]">Sources</span>
          <span className="rounded bg-[#F1F5F9] px-1.5 py-0.5 font-mono text-[11px] text-[#64748B] tabular-nums">
            {sources.length}
          </span>
        </div>

        <div className="flex items-center gap-1">
          <Tooltip content="Search sources">
            <button
              type="button"
              onClick={() => setSearchOpen((v) => !v)}
              className={cn(
                "inline-flex h-7 w-7 items-center justify-center rounded text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer",
                searchOpen && "bg-[#EFF6FF] text-[#2563EB]"
              )}
              aria-label="Search sources"
            >
              <Search className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </Tooltip>

          <Tooltip content="Filter by file type">
            <button
              type="button"
              onClick={() => setFilterOpen((v) => !v)}
              className={cn(
                "inline-flex h-7 w-7 items-center justify-center rounded text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer",
                (filterOpen || typeFilter !== "all") && "bg-[#EFF6FF] text-[#2563EB]"
              )}
              aria-label="Filter sources"
            >
              <Filter className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </Tooltip>

          <Button variant="primary" size="xs" onClick={onOpenAddSource} className="ml-0.5">
            <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Add</span>
          </Button>
        </div>
      </div>

      {/* Inline Search Input */}
      {searchOpen && (
        <div className="border-b border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
          <div className="relative">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter by title or collection..."
              className="h-7 w-full rounded border border-[#E2E8F0] bg-[#FFFFFF] pl-2.5 pr-7 text-xs text-[#0F172A] placeholder:text-[#64748B] focus:border-[#2563EB] focus:outline-none"
              autoFocus
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-1.5 top-1/2 -translate-y-1/2 text-[#64748B] hover:text-[#0F172A] cursor-pointer"
                aria-label="Clear filter"
              >
                <X className="h-3 w-3" strokeWidth={1.5} />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Filter Pills */}
      {filterOpen && (
        <div className="flex flex-wrap gap-1 border-b border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
          {["all", "pdf", "docx", "url", "csv", "txt", "image"].map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTypeFilter(t)}
              className={cn(
                "rounded px-2 py-0.5 text-[11px] font-medium uppercase cursor-pointer border",
                typeFilter === t
                  ? "border-[#2563EB] bg-[#EFF6FF] text-[#2563EB]"
                  : "border-[#E2E8F0] bg-[#FFFFFF] text-[#64748B] hover:text-[#0F172A]"
              )}
            >
              {t}
            </button>
          ))}
        </div>
      )}

      {/* All / Recent Tabs */}
      <div className="flex items-center gap-1 border-b border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5">
        <button
          type="button"
          onClick={() => setSidebarTab("all")}
          className={cn(
            "flex-1 rounded px-2 py-1 text-[11px] font-medium cursor-pointer transition-colors",
            sidebarTab === "all"
              ? "bg-[#FFFFFF] text-[#0F172A] shadow-xs border border-[#E2E8F0]"
              : "text-[#64748B] hover:text-[#0F172A]"
          )}
        >
          All ({sources.length})
        </button>
        <button
          type="button"
          onClick={() => setSidebarTab("recent")}
          className={cn(
            "flex-1 rounded px-2 py-1 text-[11px] font-medium cursor-pointer transition-colors",
            sidebarTab === "recent"
              ? "bg-[#FFFFFF] text-[#0F172A] shadow-xs border border-[#E2E8F0]"
              : "text-[#64748B] hover:text-[#0F172A]"
          )}
        >
          Recent ({recentSources.length})
        </button>
      </div>

      {/* Managed Sitemaps Quick Card */}
      <div className="border-b border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5 space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <Globe className="h-3.5 w-3.5 shrink-0 text-[#2563EB]" strokeWidth={1.5} />
            <span className="truncate text-[11px] font-semibold text-[#0F172A]">
              {sitemaps[0]?.name ?? "Brilliant Directories Support"}
            </span>
          </div>
          <Button variant="outline" size="xs" onClick={onOpenSitemapManager}>
            <RefreshCw className="h-3 w-3" strokeWidth={1.5} />
            <span>Manage</span>
          </Button>
        </div>

        {sitemaps.length > 0 ? (
          <div className="flex items-center justify-between font-mono text-[10px] text-[#64748B]">
            <span>
              {sitemaps[0].ingestedCount}/{sitemaps[0].totalUrlsDiscovered} indexed
            </span>
            <span>
              {sitemaps[0].totalChunks} chunks · {sitemaps[0].lastSyncStatus}
            </span>
          </div>
        ) : (
          <p className="text-[11px] text-[#64748B]">
            Connect sitemap XML feed to index support docs.
          </p>
        )}
      </div>

      {/* Select / Deselect All & Bulk Delete Bar */}
      <div className="flex items-center justify-between gap-2 border-b border-[#E2E8F0] px-3 py-2 text-xs">
        <button
          type="button"
          onClick={() => onSelectAllToggle(filteredSources.map((s) => s.id))}
          disabled={filteredSources.length === 0}
          className="inline-flex items-center gap-1.5 font-medium text-[#475569] hover:text-[#0F172A] disabled:opacity-50 cursor-pointer"
        >
          {allSelected ? (
            <CheckSquare className="h-3.5 w-3.5 text-[#2563EB]" strokeWidth={1.5} />
          ) : (
            <Square className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
          )}
          <span>{allSelected ? "Deselect all" : "Select all"}</span>
        </button>

        <div className="flex items-center gap-1.5">
          <span className="font-mono text-[11px] text-[#64748B] tabular-nums">
            {selectedIds.length} active
          </span>
          {selectedIds.length > 0 && (
            <button
              type="button"
              onClick={() => onRequestBulkDelete(selectedIds)}
              className="inline-flex items-center gap-1 rounded border border-[#FECACA] bg-[#FEF2F2] px-1.5 py-0.5 text-[11px] font-medium text-[#DC2626] hover:bg-[#FEE2E2] cursor-pointer transition-colors"
              aria-label={`Delete ${selectedIds.length} selected sources`}
              title={`Delete ${selectedIds.length} selected sources`}
            >
              <Trash2 className="h-3 w-3" strokeWidth={1.5} />
              <span>Delete ({selectedIds.length})</span>
            </button>
          )}
        </div>
      </div>

      {/* Scrollable Source List */}
      <div className="flex-1 overflow-y-auto divide-y divide-[#E2E8F0]/60">
        {filteredSources.length === 0 ? (
          <div className="px-4 py-8 text-center text-xs text-[#64748B] space-y-2">
            <p>No sources indexed yet.</p>
            <Button variant="outline" size="xs" onClick={onOpenAddSource}>
              <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Add first source</span>
            </Button>
          </div>
        ) : (
          filteredSources.map((src) => {
            const checked = selectedIds.includes(src.id);
            const isViewing = activeViewerSourceId === src.id;
            const statusColor =
              src.status === "indexed"
                ? "bg-[#16A34A]"
                : src.status === "processing"
                  ? "bg-[#D97706]"
                  : "bg-[#DC2626]";

            return (
              <div
                key={src.id}
                className={cn(
                  "group flex items-start gap-2 px-3 py-2.5 transition-colors",
                  isViewing ? "bg-[#EFF6FF]/60" : "hover:bg-[#F8FAFC]"
                )}
              >
                <button
                  type="button"
                  onClick={() => onToggleSelect(src.id)}
                  className="mt-0.5 shrink-0 cursor-pointer"
                  aria-label={checked ? `Exclude ${src.title}` : `Include ${src.title}`}
                >
                  {checked ? (
                    <CheckSquare className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
                  ) : (
                    <Square className="h-4 w-4 text-[#CBD5E1] hover:text-[#64748B]" strokeWidth={1.5} />
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => onOpenSourceViewer(src.id)}
                  className="flex flex-1 items-start gap-2 min-w-0 text-left cursor-pointer"
                >
                  <div className="mt-0.5">
                    <FileTypeIcon type={src.fileType} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p
                      className={cn(
                        "truncate text-[12px] font-medium leading-snug",
                        isViewing ? "text-[#2563EB]" : "text-[#0F172A]"
                      )}
                      title={src.title}
                    >
                      {src.title}
                    </p>
                    <div className="mt-1 flex items-center gap-1.5 text-[11px] text-[#64748B]">
                      <span
                        className={cn("h-1.5 w-1.5 rounded-full shrink-0", statusColor)}
                        title={`Status: ${src.status}`}
                      />
                      <span className="truncate">{src.collectionName}</span>
                      <span className="ml-auto shrink-0 font-mono text-[10px] tabular-nums">
                        {src.chunksCount}c · {src.pagesCount}p
                      </span>
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => onRequestDeleteSource(src)}
                  className="mt-0.5 hidden group-hover:inline-flex h-6 w-6 shrink-0 items-center justify-center rounded text-[#64748B] hover:bg-[#FEF2F2] hover:text-[#DC2626] cursor-pointer"
                  aria-label={`Delete ${src.title}`}
                  title="Delete source"
                >
                  <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                </button>
              </div>
            );
          })
        )}
      </div>

      {/* Bottom Usage Telemetry */}
      <div className="shrink-0 border-t border-[#E2E8F0] bg-[#F8FAFC] px-3 py-3 space-y-2.5">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
          Workspace usage
        </p>

        <div className="space-y-1">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#64748B]">Storage</span>
            <span className="font-mono text-[#0F172A] tabular-nums">
              {usage.storageUsedMb.toFixed(1)} / {usage.storageLimitMb} MB
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
            <div className="h-full bg-[#2563EB]" style={{ width: `${storagePct}%` }} />
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#64748B]">Pages</span>
            <span className="font-mono text-[#0F172A] tabular-nums">
              {usage.pagesIndexed} / {usage.pagesLimit}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
            <div className="h-full bg-[#2563EB]" style={{ width: `${pagesPct}%` }} />
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#64748B]">Queries</span>
            <span className="font-mono text-[#0F172A] tabular-nums">
              {usage.queriesUsed} / {usage.queriesLimit}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
            <div className="h-full bg-[#16A34A]" style={{ width: `${queriesPct}%` }} />
          </div>
        </div>
      </div>
    </aside>
  );
}
