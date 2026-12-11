"use client";

import * as React from "react";
import {
  Search,
  ZoomIn,
  ZoomOut,
  ChevronLeft,
  ChevronRight,
  X,
  FileText,
  ExternalLink,
  Download,
} from "lucide-react";
import { Badge, Skeleton, Tooltip, useToast } from "@/components/ui";
import { apiClient } from "@/lib/api";
import type { CitationItem, DocumentPageData, KnowledgeSource } from "@/lib/types";

export interface DocumentViewerPanelProps {
  source: KnowledgeSource;
  pages: DocumentPageData[];
  loadingPages?: boolean;
  currentPage: number;
  activeCitation: CitationItem | null;
  widthPercent: number;
  onWidthPercentChange: (pct: number) => void;
  onPageChange: (page: number) => void;
  onClose: () => void;
}

function escapeRegExp(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function renderHighlightedText(
  text: string,
  citationExcerpt: string | null,
  searchQuery: string
): React.ReactNode {
  const paragraphs = text.split(/\n\n+/);

  const highlightSegment = (segment: string, keyPrefix: string): React.ReactNode => {
    const cleanExcerpt = citationExcerpt?.trim();
    const cleanQuery = searchQuery.trim();

    if (cleanExcerpt && cleanExcerpt.length > 6) {
      const idx = segment.toLowerCase().indexOf(cleanExcerpt.toLowerCase());
      if (idx !== -1) {
        const before = segment.slice(0, idx);
        const match = segment.slice(idx, idx + cleanExcerpt.length);
        const after = segment.slice(idx + cleanExcerpt.length);
        return (
          <React.Fragment key={keyPrefix}>
            {before}
            <mark id="active-citation-mark" className="citation-highlight">
              {match}
            </mark>
            {after}
          </React.Fragment>
        );
      }

      const snippetToken = cleanExcerpt.slice(0, Math.min(48, cleanExcerpt.length));
      const tokenIdx = segment.toLowerCase().indexOf(snippetToken.toLowerCase());
      if (tokenIdx !== -1) {
        const before = segment.slice(0, tokenIdx);
        const match = segment.slice(tokenIdx);
        return (
          <React.Fragment key={keyPrefix}>
            {before}
            <mark id="active-citation-mark" className="citation-highlight">
              {match}
            </mark>
          </React.Fragment>
        );
      }
    }

    if (cleanQuery) {
      const regex = new RegExp(`(${escapeRegExp(cleanQuery)})`, "gi");
      const parts = segment.split(regex);
      if (parts.length > 1) {
        return parts.map((part, i) =>
          part.toLowerCase() === cleanQuery.toLowerCase() ? (
            <mark key={`${keyPrefix}-s-${i}`} className="search-highlight">
              {part}
            </mark>
          ) : (
            <React.Fragment key={`${keyPrefix}-t-${i}`}>{part}</React.Fragment>
          )
        );
      }
    }

    return segment;
  };

  return paragraphs.map((para, idx) => (
    <p key={`para-${idx}`} className="mb-4 last:mb-0 leading-relaxed whitespace-pre-wrap">
      {highlightSegment(para, `p-${idx}`)}
    </p>
  ));
}

export function DocumentViewerPanel({
  source,
  pages,
  loadingPages = false,
  currentPage,
  activeCitation,
  widthPercent,
  onWidthPercentChange,
  onPageChange,
  onClose,
}: DocumentViewerPanelProps) {
  const { toast } = useToast();
  const [zoom, setZoom] = React.useState(92);
  const [docSearchOpen, setDocSearchOpen] = React.useState(false);
  const [docSearchQuery, setDocSearchQuery] = React.useState("");
  const [pageInput, setPageInput] = React.useState(String(currentPage));

  const isDraggingRef = React.useRef(false);

  React.useEffect(() => {
    setPageInput(String(currentPage));
  }, [currentPage]);

  React.useEffect(() => {
    if (!activeCitation) return;
    const timer = window.setTimeout(() => {
      const mark = document.getElementById("active-citation-mark");
      mark?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, 80);
    return () => window.clearTimeout(timer);
  }, [activeCitation, currentPage, pages]);

  React.useEffect(() => {
    const onMouseMove = (e: MouseEvent) => {
      if (!isDraggingRef.current) return;
      const vw = window.innerWidth;
      const newPct = Math.round(((vw - e.clientX) / vw) * 100);
      onWidthPercentChange(Math.min(58, Math.max(28, newPct)));
    };
    const onMouseUp = () => {
      isDraggingRef.current = false;
    };
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, [onWidthPercentChange]);

  const effectivePages = pages.length > 0 ? pages : source.pages;
  const totalPages = Math.max(1, effectivePages.length || source.pagesCount || 1);
  const safePage = Math.min(totalPages, Math.max(1, currentPage));
  const pageData =
    effectivePages.find((p) => p.pageNumber === safePage) ?? effectivePages[0] ?? null;

  const matchingExcerpt =
    activeCitation &&
    activeCitation.sourceId === source.id &&
    activeCitation.pageNumber === safePage
      ? activeCitation.excerpt
      : null;

  const commitPageInput = () => {
    const parsed = Number.parseInt(pageInput, 10);
    if (!Number.isNaN(parsed)) {
      onPageChange(Math.min(totalPages, Math.max(1, parsed)));
    } else {
      setPageInput(String(safePage));
    }
  };

  const handleDownloadOriginal = async () => {
    try {
      await apiClient.downloadDocumentFile(
        source.id,
        source.originalFilename || `${source.title}.txt`
      );
    } catch (err) {
      toast({
        title: "Download unavailable",
        description:
          err instanceof Error
            ? err.message
            : "Original file download requires a live backend session.",
        variant: "warning",
      });
    }
  };

  return (
    <aside
      style={{ width: `${widthPercent}%` }}
      className="relative flex h-full shrink-0 flex-col border-l border-[#E2E8F0] bg-[#F1F5F9]"
    >
      {/* Drag Resize Handle */}
      <div
        onMouseDown={() => {
          isDraggingRef.current = true;
        }}
        title="Drag to resize document viewer"
        className="absolute left-0 top-0 bottom-0 w-1.5 -translate-x-1/2 cursor-col-resize hover:bg-[#2563EB]/30 z-20"
      />

      {/* Document Viewer Toolbar */}
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[#E2E8F0] bg-[#FFFFFF] px-3">
        <div className="flex items-center gap-2 min-w-0">
          <FileText className="h-4 w-4 shrink-0 text-[#2563EB]" strokeWidth={1.5} />
          <span className="truncate text-xs font-semibold text-[#0F172A]" title={source.title}>
            {source.title}
          </span>
          {source.sourceUrl && (
            <a
              href={source.sourceUrl}
              target="_blank"
              rel="noreferrer"
              className="text-[#64748B] hover:text-[#2563EB]"
              title="Open source URL"
            >
              <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.5} />
            </a>
          )}
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <Tooltip content="Download source file">
            <button
              type="button"
              onClick={() => void handleDownloadOriginal()}
              className="inline-flex h-7 w-7 items-center justify-center rounded text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
              aria-label="Download source file"
            >
              <Download className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </Tooltip>

          {/* In-Doc Search */}
          <Tooltip content="Search inside document">
            <button
              type="button"
              onClick={() => setDocSearchOpen((v) => !v)}
              className="inline-flex h-7 w-7 items-center justify-center rounded text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
              aria-label="In-document search"
            >
              <Search className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </Tooltip>

          {/* Zoom Controls */}
          <div className="hidden sm:flex items-center rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(70, z - 8))}
              className="p-1 text-[#64748B] hover:text-[#0F172A] cursor-pointer"
              aria-label="Zoom out"
            >
              <ZoomOut className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
            <span className="w-10 text-center font-mono text-[11px] text-[#0F172A] tabular-nums">
              {zoom}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(132, z + 8))}
              className="p-1 text-[#64748B] hover:text-[#0F172A] cursor-pointer"
              aria-label="Zoom in"
            >
              <ZoomIn className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </div>

          {/* Page Navigation */}
          <div className="flex items-center gap-1 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5">
            <button
              type="button"
              disabled={safePage <= 1}
              onClick={() => onPageChange(safePage - 1)}
              className="p-0.5 text-[#64748B] hover:text-[#0F172A] disabled:opacity-40 cursor-pointer"
              aria-label="Previous page"
            >
              <ChevronLeft className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
            <input
              type="text"
              value={pageInput}
              onChange={(e) => setPageInput(e.target.value)}
              onBlur={commitPageInput}
              onKeyDown={(e) => {
                if (e.key === "Enter") commitPageInput();
              }}
              aria-label="Current page number"
              className="w-7 rounded border border-[#E2E8F0] bg-[#FFFFFF] text-center font-mono text-[11px] text-[#0F172A] tabular-nums focus:border-[#2563EB] focus:outline-none"
            />
            <span className="font-mono text-[11px] text-[#64748B] tabular-nums">
              / {totalPages}
            </span>
            <button
              type="button"
              disabled={safePage >= totalPages}
              onClick={() => onPageChange(safePage + 1)}
              className="p-0.5 text-[#64748B] hover:text-[#0F172A] disabled:opacity-40 cursor-pointer"
              aria-label="Next page"
            >
              <ChevronRight className="h-3.5 w-3.5" strokeWidth={1.5} />
            </button>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-7 w-7 items-center justify-center rounded text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#0F172A] cursor-pointer"
            aria-label="Close document viewer"
          >
            <X className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </div>
      </div>

      {/* Optional In-Document Search Bar */}
      {docSearchOpen && (
        <div className="flex items-center gap-2 border-b border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
          <input
            type="text"
            value={docSearchQuery}
            onChange={(e) => setDocSearchQuery(e.target.value)}
            placeholder="Find text on this page..."
            className="h-7 flex-1 rounded border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 text-xs text-[#0F172A] placeholder:text-[#64748B] focus:border-[#2563EB] focus:outline-none"
            autoFocus
          />
          {docSearchQuery && (
            <button
              type="button"
              onClick={() => setDocSearchQuery("")}
              className="text-xs text-[#64748B] hover:text-[#0F172A] cursor-pointer"
            >
              Clear
            </button>
          )}
        </div>
      )}

      {/* Active Citation Banner */}
      {matchingExcerpt && activeCitation && (
        <div className="flex items-center justify-between gap-2 border-b border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2 text-[11px] text-[#92400E]">
          <div className="flex items-center gap-2 min-w-0">
            <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#2563EB] font-mono text-[10px] text-white">
              {activeCitation.index}
            </span>
            <span className="truncate font-medium">
              Highlighted passage from citation [{activeCitation.index}] · Page {safePage}
            </span>
          </div>
          <Badge variant="neutral" className="font-mono text-[10px] shrink-0">
            {(activeCitation.score * 100).toFixed(0)}% match
          </Badge>
        </div>
      )}

      {/* Crisp White Paper Sheet Canvas */}
      <div className="flex-1 overflow-y-auto p-5">
        <div
          className="mx-auto max-w-[680px] rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-8 shadow-sm transition-all"
          style={{ fontSize: `${Math.round((14 * zoom) / 100)}px` }}
        >
          <div className="mb-5 flex items-center justify-between border-b border-[#E2E8F0] pb-3 text-[11px] text-[#64748B]">
            <span className="font-medium text-[#0F172A]">{source.collectionName}</span>
            <span className="font-mono tabular-nums">
              Page {safePage} of {totalPages}
            </span>
          </div>

          {loadingPages ? (
            <div className="space-y-3">
              <Skeleton className="h-5 w-2/3" />
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-5/6" />
            </div>
          ) : pageData ? (
            <>
              <h3 className="mb-4 text-[1.05em] font-semibold text-[#0F172A]">
                {pageData.heading}
              </h3>
              <div className="text-[#1E293B]">
                {renderHighlightedText(pageData.content, matchingExcerpt, docSearchQuery)}
              </div>
            </>
          ) : (
            <p className="text-xs text-[#64748B]">No extracted text available for this page.</p>
          )}
        </div>
      </div>
    </aside>
  );
}
