"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Upload,
  Lock,
  Unlock,
  Download,
  FileText,
  Calculator,
  GitCompare,
  MessageSquareText,
  Plus,
  Share2,
  Copy,
  Trash2,
  ExternalLink,
} from "lucide-react";
import { OfflineError, apiClient } from "@/lib/api";
import { DEMO_SCOPE_WORKSPACE } from "@/lib/mock-data";
import type {
  RequirementClassification,
  ScopeShareLinkItem,
  ScopeWorkspaceData,
} from "@/lib/types";
import {
  Badge,
  Button,
  ConfirmDialog,
  Dialog,
  EmptyState,
  ErrorBanner,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tabs,
  useToast,
} from "@/components/ui";
import { formatCurrency } from "@/lib/utils";

const CLASSIFICATION_GROUPS: ("All" | RequirementClassification)[] = [
  "All",
  "Confirmed",
  "AI Interpretation",
  "Assumption",
  "Missing Info",
];

const EMPTY_WORKSPACE: ScopeWorkspaceData = {
  projectId: "",
  projectName: "No Active Scope Project",
  clientName: "",
  meetingDate: new Date().toISOString().slice(0, 10),
  baselineLocked: false,
  baselineVersion: "v0.0-empty",
  transcriptSegments: [],
  requirements: [],
  estimateItems: [],
  diffItems: [],
  proposalMarkdown: "",
};

export default function MeetingScopePage() {
  const { toast } = useToast();
  const scopeQuery = useQuery({
    queryKey: ["scope-workspace"],
    queryFn: () => apiClient.getScopeWorkspace(),
  });

  const isOffline = scopeQuery.data?.isOffline ?? false;

  const [workspace, setWorkspace] = React.useState<ScopeWorkspaceData>(EMPTY_WORKSPACE);
  React.useEffect(() => {
    if (scopeQuery.data?.data) {
      setWorkspace(scopeQuery.data.data);
    }
  }, [scopeQuery.data]);

  const [activeTab, setActiveTab] = React.useState<
    "requirements" | "transcript" | "proposal" | "diff"
  >("requirements");
  const [groupFilter, setGroupFilter] = React.useState<"All" | RequirementClassification>("All");
  const [lockConfirmOpen, setLockConfirmOpen] = React.useState(false);
  const [shareOpen, setShareOpen] = React.useState(false);
  const [shareLinks, setShareLinks] = React.useState<ScopeShareLinkItem[]>([]);
  const [shareExpiryDays, setShareExpiryDays] = React.useState<string>("30");

  const activeVersionId = workspace.latestVersionId || workspace.baselineVersionId || "";

  const loadShareLinks = async () => {
    if (!workspace.projectId || isOffline) return;
    try {
      const items = await apiClient.getScopeShareLinks(workspace.projectId);
      setShareLinks(items);
    } catch {
      setShareLinks([]);
    }
  };

  const handleOpenShare = async () => {
    setShareOpen(true);
    await loadShareLinks();
  };

  const handleCreateShareLink = async () => {
    if (!workspace.projectId || !activeVersionId) return;
    setBusy("share");
    try {
      const days = shareExpiryDays ? Number(shareExpiryDays) : null;
      const res = await apiClient.createScopeShareLink(
        workspace.projectId,
        activeVersionId,
        days && days > 0 ? days : null
      );
      setShareLinks((prev) => [res.share, ...prev]);
      const fullUrl =
        typeof window !== "undefined" ? `${window.location.origin}${res.share_path}` : res.share_path;
      void navigator.clipboard.writeText(fullUrl);
      toast({
        title: "Shareable link created & copied",
        description: `Client read-only link for ${res.version_label} is ready.`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Could not create share link",
        description: err instanceof Error ? err.message : "Error creating share link",
        variant: "error",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleRevokeShareLink = async (shareId: string) => {
    if (!workspace.projectId) return;
    try {
      await apiClient.revokeScopeShareLink(workspace.projectId, shareId);
      setShareLinks((prev) =>
        prev.map((s) => (s.id === shareId ? { ...s, is_revoked: true } : s))
      );
      toast({ title: "Share link revoked", variant: "info" });
    } catch (err) {
      toast({
        title: "Revoke failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    }
  };
  const [busy, setBusy] = React.useState<string | null>(null);

  // New Meeting Transcript Dialog
  const [newMeetingOpen, setNewMeetingOpen] = React.useState(false);
  const [meetingTitle, setMeetingTitle] = React.useState("Discovery & Architecture Alignment");
  const [projectName, setProjectName] = React.useState("Enterprise AI Advisory Phase 1");
  const [clientName, setClientName] = React.useState("FinServe Corp");
  const [transcriptText, setTranscriptText] = React.useState("");

  // Follow-up Compare Dialog
  const [compareOpen, setCompareOpen] = React.useState(false);
  const [compareTitle, setCompareTitle] = React.useState("Follow-up Scope Review Call");
  const [compareTranscript, setCompareTranscript] = React.useState("");
  const [compareFile, setCompareFile] = React.useState<File | null>(null);

  const filteredRequirements = React.useMemo(() => {
    if (groupFilter === "All") return workspace.requirements;
    return workspace.requirements.filter((r) => r.classification === groupFilter);
  }, [workspace.requirements, groupFilter]);

  const totals = React.useMemo(() => {
    return workspace.estimateItems.reduce(
      (acc, item) => {
        acc.optimistic += item.optimisticHours;
        acc.mostLikely += item.mostLikelyHours;
        acc.pessimistic += item.pessimisticHours;
        acc.expected += item.expectedHours;
        acc.cost += item.expectedHours * item.hourlyRate;
        return acc;
      },
      { optimistic: 0, mostLikely: 0, pessimistic: 0, expected: 0, cost: 0 }
    );
  }, [workspace.estimateItems]);

  const handleTranscriptUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy("upload");
    try {
      await apiClient.ingestMeetingFile(file, {
        title: file.name,
        projectName: projectName || file.name.replace(/\.[^.]+$/, ""),
        clientName: clientName || undefined,
      });
      await scopeQuery.refetch();
      toast({
        title: "Meeting transcript analyzed",
        description: `Extracted requirements & 3-point estimate from ${file.name}.`,
        variant: "success",
      });
    } catch (err) {
      if (err instanceof OfflineError) {
        const text = await file.text();
        const lines = text.split(/\r?\n/).filter(Boolean);
        setWorkspace({
          ...DEMO_SCOPE_WORKSPACE,
          transcriptSegments: lines.slice(0, 15).map((line, i) => ({
            id: `up-${i}`,
            timestamp: `00:0${Math.floor(i / 2)}:${(i % 2) * 30 === 0 ? "00" : "30"}`,
            speaker: line.includes(":") ? line.split(":")[0] : "Participant",
            text: line.includes(":") ? line.split(":").slice(1).join(":").trim() : line,
          })),
        });
        setActiveTab("transcript");
      } else {
        toast({
          title: "Transcript upload failed",
          description: err instanceof Error ? err.message : "Error",
          variant: "error",
        });
      }
    } finally {
      setBusy(null);
      e.target.value = "";
    }
  };

  const handleCreateMeetingSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!transcriptText.trim()) return;
    setBusy("create-meeting");
    try {
      await apiClient.ingestMeetingJson({
        title: meetingTitle.trim() || "Discovery Call",
        project_name: projectName.trim() || undefined,
        client_name: clientName.trim() || undefined,
        transcript_text: transcriptText.trim(),
      });
      await scopeQuery.refetch();
      setNewMeetingOpen(false);
      setTranscriptText("");
      toast({
        title: "Scope generated from transcript",
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Scope generation failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleCompareSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!workspace.projectId || (!compareTranscript.trim() && !compareFile)) return;
    setBusy("compare");
    try {
      await apiClient.compareFollowupTranscript(workspace.projectId, {
        title: compareTitle,
        transcriptText: compareTranscript.trim() || undefined,
        file: compareFile || undefined,
      });
      await scopeQuery.refetch();
      setCompareOpen(false);
      setCompareTranscript("");
      setCompareFile(null);
      setActiveTab("diff");
      toast({ title: "Scope comparison generated", variant: "success" });
    } catch (err) {
      toast({
        title: "Comparison failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleExportBinary = async (format: "docx" | "pdf") => {
    if (!workspace.projectId || !workspace.latestVersionId || isOffline) {
      // Offline fallback exports markdown
      const blob = new Blob([workspace.proposalMarkdown || ""], {
        type: "text/markdown;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${workspace.projectId || "scope"}-proposal.md`;
      a.click();
      URL.revokeObjectURL(url);
      toast({
        title: "Exported Markdown proposal",
        description: "Binary DOCX/PDF export requires a live backend project version.",
        variant: "info",
      });
      return;
    }

    setBusy(`export-${format}`);
    try {
      await apiClient.downloadScopeExport(
        workspace.projectId,
        workspace.latestVersionId,
        format
      );
      toast({ title: `Downloaded ${format.toUpperCase()} proposal`, variant: "success" });
    } catch (err) {
      toast({
        title: "Export failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleToggleLock = async () => {
    setBusy("lock");
    try {
      if (!isOffline && workspace.projectId && workspace.latestVersionId) {
        await apiClient.approveScopeBaseline(
          workspace.projectId,
          workspace.latestVersionId,
          workspace.baselineLocked,
          "Consultant UI baseline lock toggle"
        );
        await scopeQuery.refetch();
      } else {
        setWorkspace((prev) => ({
          ...prev,
          baselineLocked: !prev.baselineLocked,
          baselineVersion: prev.baselineLocked ? "v1.2-draft" : "v1.2-locked",
        }));
      }
      toast({
        title: workspace.baselineLocked ? "Baseline unlocked" : "Scope baseline locked",
        variant: "info",
      });
    } catch (err) {
      toast({
        title: "Baseline update failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setBusy(null);
      setLockConfirmOpen(false);
    }
  };

  const hasProject = Boolean(workspace.projectId);

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      {isOffline && (
        <ErrorBanner
          variant="warning"
          title="Offline Preview Mode — Backend unreachable"
          description={`Displaying sample FinServe project until ${apiClient.baseUrl} is running.`}
        />
      )}

      {/* Header Summary Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-[15px] font-semibold text-[#0F172A]">{workspace.projectName}</h2>
            <Badge variant={workspace.baselineLocked ? "success" : "warning"}>
              {workspace.baselineLocked ? "Baseline Locked" : "Draft Scope"} ·{" "}
              <span className="font-mono">{workspace.baselineVersion}</span>
            </Badge>
          </div>
          <p className="mt-0.5 text-xs text-[#64748B]">
            {workspace.clientName ? `Client: ${workspace.clientName} · ` : ""}
            Discovery date: {workspace.meetingDate}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 text-[13px] font-medium text-[#0F172A] hover:bg-[#F8FAFC] cursor-pointer">
            <Upload className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
            <span>{busy === "upload" ? "Analyzing..." : "Upload transcript"}</span>
            <input
              type="file"
              accept=".txt,.md,.docx,.pdf"
              className="hidden"
              onChange={(e) => void handleTranscriptUpload(e)}
            />
          </label>

          <Button variant="outline" size="sm" onClick={() => setNewMeetingOpen(true)}>
            <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Paste transcript</span>
          </Button>

          {hasProject && (
            <>
              <Button variant="outline" size="sm" onClick={() => setCompareOpen(true)}>
                <GitCompare className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Compare follow-up</span>
              </Button>

              <Button
                variant="outline"
                size="sm"
                loading={busy === "export-docx"}
                onClick={() => void handleExportBinary("docx")}
              >
                <Download className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>DOCX</span>
              </Button>

              <Button
                variant="outline"
                size="sm"
                loading={busy === "export-pdf"}
                onClick={() => void handleExportBinary("pdf")}
              >
                <Download className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>PDF</span>
              </Button>

              <Button
                variant="outline"
                size="sm"
                disabled={!workspace.baselineLocked || isOffline}
                onClick={() => void handleOpenShare()}
                title={
                  workspace.baselineLocked
                    ? "Create a read-only client link for this locked baseline"
                    : "Lock the scope baseline first to enable client sharing"
                }
              >
                <Share2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Share</span>
              </Button>

              <Button
                variant={workspace.baselineLocked ? "secondary" : "primary"}
                size="sm"
                onClick={() => setLockConfirmOpen(true)}
              >
                {workspace.baselineLocked ? (
                  <>
                    <Unlock className="h-3.5 w-3.5" strokeWidth={1.5} />
                    <span>Unlock baseline</span>
                  </>
                ) : (
                  <>
                    <Lock className="h-3.5 w-3.5" strokeWidth={1.5} />
                    <span>Lock baseline</span>
                  </>
                )}
              </Button>
            </>
          )}
        </div>
      </div>

      {!hasProject ? (
        <EmptyState
          icon={<FileText className="h-5 w-5" strokeWidth={1.5} />}
          title="No scope projects yet"
          description="Upload a discovery meeting transcript (.txt, .md, .docx, .pdf) or paste transcript text to extract requirements, Knowledge Brain feasibility, and a 3-point PERT estimate."
          action={
            <Button variant="primary" size="sm" onClick={() => setNewMeetingOpen(true)}>
              Analyze first meeting transcript
            </Button>
          }
        />
      ) : (
        <>
          {/* 3-Point AI-Assisted Estimate Card */}
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <Calculator className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
                <h3 className="text-sm font-semibold text-[#0F172A]">
                  3-Point PERT delivery estimate (AI-assisted)
                </h3>
              </div>
              <span className="font-mono text-xs text-[#64748B]">
                Expected = (Optimistic + 4 × Likely + Pessimistic) / 6
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mb-4">
              <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <p className="text-[11px] text-[#64748B]">Optimistic</p>
                <p className="mt-1 font-mono text-base font-semibold text-[#0F172A] tabular-nums">
                  {totals.optimistic} hrs
                </p>
              </div>
              <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <p className="text-[11px] text-[#64748B]">Most likely</p>
                <p className="mt-1 font-mono text-base font-semibold text-[#0F172A] tabular-nums">
                  {totals.mostLikely} hrs
                </p>
              </div>
              <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <p className="text-[11px] text-[#64748B]">Pessimistic</p>
                <p className="mt-1 font-mono text-base font-semibold text-[#0F172A] tabular-nums">
                  {totals.pessimistic} hrs
                </p>
              </div>
              <div className="rounded-md border border-[#BFDBFE] bg-[#EFF6FF] p-3">
                <p className="text-[11px] text-[#1D4ED8]">PERT expected</p>
                <p className="mt-1 font-mono text-base font-semibold text-[#1D4ED8] tabular-nums">
                  {totals.expected.toFixed(1)} hrs
                </p>
              </div>
              <div className="col-span-2 sm:col-span-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <p className="text-[11px] text-[#64748B]">Estimated budget</p>
                <p className="mt-1 font-mono text-base font-semibold text-[#0F172A] tabular-nums">
                  {formatCurrency(totals.cost)}
                </p>
              </div>
            </div>

            {workspace.estimateItems.length > 0 && (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Workstream</TableHead>
                    <TableHead className="text-right">Optimistic</TableHead>
                    <TableHead className="text-right">Likely</TableHead>
                    <TableHead className="text-right">Pessimistic</TableHead>
                    <TableHead className="text-right">Expected</TableHead>
                    <TableHead className="text-right">Rate</TableHead>
                    <TableHead className="text-right">Subtotal</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {workspace.estimateItems.map((row) => (
                    <TableRow key={row.workstream}>
                      <TableCell className="font-medium">{row.workstream}</TableCell>
                      <TableCell className="text-right font-mono tabular-nums">
                        {row.optimisticHours}h
                      </TableCell>
                      <TableCell className="text-right font-mono tabular-nums">
                        {row.mostLikelyHours}h
                      </TableCell>
                      <TableCell className="text-right font-mono tabular-nums">
                        {row.pessimisticHours}h
                      </TableCell>
                      <TableCell className="text-right font-mono font-semibold text-[#2563EB] tabular-nums">
                        {row.expectedHours.toFixed(1)}h
                      </TableCell>
                      <TableCell className="text-right font-mono tabular-nums">
                        ${row.hourlyRate}/hr
                      </TableCell>
                      <TableCell className="text-right font-mono font-medium tabular-nums">
                        {formatCurrency(row.expectedHours * row.hourlyRate)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </div>

          {/* Navigation Tabs */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Tabs
              value={activeTab}
              onChange={(v) => setActiveTab(v as typeof activeTab)}
              tabs={[
                {
                  id: "requirements",
                  label: "Requirements",
                  count: workspace.requirements.length,
                },
                {
                  id: "transcript",
                  label: "Transcript",
                  count: workspace.transcriptSegments.length,
                },
                { id: "proposal", label: "Proposal preview" },
                { id: "diff", label: "Scope comparison", count: workspace.diffItems.length },
              ]}
            />

            {activeTab === "requirements" && (
              <div className="flex flex-wrap items-center gap-1">
                {CLASSIFICATION_GROUPS.map((group) => (
                  <button
                    key={group}
                    type="button"
                    onClick={() => setGroupFilter(group)}
                    className={`rounded px-2.5 py-1 text-xs font-medium border cursor-pointer ${
                      groupFilter === group
                        ? "border-[#2563EB] bg-[#EFF6FF] text-[#2563EB]"
                        : "border-[#E2E8F0] bg-[#FFFFFF] text-[#64748B] hover:text-[#0F172A]"
                    }`}
                  >
                    {group}
                  </button>
                ))}
              </div>
            )}
          </div>

          {activeTab === "requirements" && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Code</TableHead>
                  <TableHead>Requirement</TableHead>
                  <TableHead>Classification</TableHead>
                  <TableHead>Feasibility</TableHead>
                  <TableHead>Owner</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredRequirements.map((req) => (
                  <TableRow key={req.id}>
                    <TableCell className="font-mono text-xs text-[#64748B]">{req.code}</TableCell>
                    <TableCell>
                      <p className="font-medium text-[#0F172A]">{req.title}</p>
                      <p className="mt-0.5 text-xs text-[#64748B]">{req.feasibilityNote}</p>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          req.classification === "Confirmed"
                            ? "success"
                            : req.classification === "AI Interpretation"
                              ? "primary"
                              : req.classification === "Assumption"
                                ? "warning"
                                : "error"
                        }
                      >
                        {req.classification}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          req.feasibility === "Feasible"
                            ? "success"
                            : req.feasibility === "Partial"
                              ? "warning"
                              : "error"
                        }
                      >
                        {req.feasibility}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-[#475569]">{req.owner}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          {activeTab === "transcript" && (
            <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4 space-y-3">
              <div className="flex items-center gap-2 border-b border-[#E2E8F0] pb-2.5">
                <MessageSquareText className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
                <h3 className="text-sm font-semibold text-[#0F172A]">Discovery call transcript</h3>
              </div>
              <div className="divide-y divide-[#E2E8F0]">
                {workspace.transcriptSegments.map((seg) => (
                  <div key={seg.id} className="py-3 first:pt-1 last:pb-1 flex gap-4">
                    <span className="font-mono text-xs text-[#64748B] shrink-0 tabular-nums">
                      {seg.timestamp}
                    </span>
                    <div>
                      <p className="text-xs font-semibold text-[#0F172A]">{seg.speaker}</p>
                      <p className="mt-0.5 text-[13px] text-[#1E293B] leading-relaxed">
                        {seg.text}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === "proposal" && (
            <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-6">
              <div className="max-w-3xl space-y-3 text-[13px] text-[#0F172A] leading-relaxed">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    h1: ({ children }) => (
                      <h1 className="text-lg font-semibold text-[#0F172A] border-b border-[#E2E8F0] pb-2 mb-3">
                        {children}
                      </h1>
                    ),
                    h2: ({ children }) => (
                      <h2 className="text-sm font-semibold text-[#0F172A] mt-4 mb-2">{children}</h2>
                    ),
                    ul: ({ children }) => <ul className="list-disc pl-5 space-y-1">{children}</ul>,
                    code: ({ children }) => (
                      <code className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1 py-0.5 font-mono text-xs">
                        {children}
                      </code>
                    ),
                  }}
                >
                  {workspace.proposalMarkdown || "No proposal markdown generated yet."}
                </ReactMarkdown>
              </div>
            </div>
          )}

          {activeTab === "diff" && (
            <div className="space-y-3">
              {workspace.diffItems.length === 0 ? (
                <EmptyState
                  icon={<GitCompare className="h-5 w-5" strokeWidth={1.5} />}
                  title="No scope changes recorded yet"
                  description="Compare a follow-up transcript against this baseline to generate Added, Modified, and Removed diffs."
                  action={
                    <Button variant="outline" size="sm" onClick={() => setCompareOpen(true)}>
                      Compare follow-up transcript
                    </Button>
                  }
                />
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Change</TableHead>
                      <TableHead>Code</TableHead>
                      <TableHead>Item</TableHead>
                      <TableHead>Delta details</TableHead>
                      <TableHead className="text-right">Hours impact</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {workspace.diffItems.map((d) => (
                      <TableRow key={d.id}>
                        <TableCell>
                          <Badge
                            variant={
                              d.changeType === "Added"
                                ? "success"
                                : d.changeType === "Modified"
                                  ? "warning"
                                  : "error"
                            }
                          >
                            {d.changeType}
                          </Badge>
                        </TableCell>
                        <TableCell className="font-mono text-xs text-[#64748B]">
                          {d.code}
                        </TableCell>
                        <TableCell className="font-medium">{d.title}</TableCell>
                        <TableCell className="text-xs text-[#475569]">
                          {d.previousValue && (
                            <span className="line-through mr-2">{d.previousValue}</span>
                          )}
                          {d.currentValue && <span>{d.currentValue}</span>}
                        </TableCell>
                        <TableCell className="text-right font-mono font-semibold tabular-nums">
                          <span
                            className={
                              d.hoursDelta > 0
                                ? "text-[#D97706]"
                                : d.hoursDelta < 0
                                  ? "text-[#16A34A]"
                                  : "text-[#0F172A]"
                            }
                          >
                            {d.hoursDelta > 0
                              ? `+${d.hoursDelta.toFixed(1)}h`
                              : `${d.hoursDelta.toFixed(1)}h`}
                          </span>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </div>
          )}
        </>
      )}

      {/* Paste New Meeting Dialog */}
      <Dialog
        open={newMeetingOpen}
        onOpenChange={setNewMeetingOpen}
        title="Analyze discovery transcript"
        description="Submit a meeting transcript to extract requirements, Knowledge Brain feasibility, and a 3-point PERT estimate."
        maxWidthClass="max-w-lg"
      >
        <form onSubmit={(e) => void handleCreateMeetingSubmit(e)} className="space-y-3.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Project name"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
            />
            <Input
              label="Client name"
              value={clientName}
              onChange={(e) => setClientName(e.target.value)}
            />
          </div>
          <Input
            label="Meeting title"
            value={meetingTitle}
            onChange={(e) => setMeetingTitle(e.target.value)}
          />
          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#0F172A]">Transcript text</label>
            <textarea
              rows={6}
              value={transcriptText}
              onChange={(e) => setTranscriptText(e.target.value)}
              placeholder="[00:01:00] Client: We need Okta SAML SSO and hybrid RAG search across 500 PDFs..."
              className="w-full rounded-md border border-[#E2E8F0] p-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-[#E2E8F0]">
            <Button variant="outline" size="sm" onClick={() => setNewMeetingOpen(false)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={busy === "create-meeting"}
              disabled={!transcriptText.trim()}
            >
              Generate scope & PERT
            </Button>
          </div>
        </form>
      </Dialog>

      {/* Compare Follow-up Transcript Dialog */}
      <Dialog
        open={compareOpen}
        onOpenChange={setCompareOpen}
        title="Compare follow-up transcript"
        description="Detect Added, Modified, and Removed scope items against the current baseline."
        maxWidthClass="max-w-lg"
      >
        <form onSubmit={(e) => void handleCompareSubmit(e)} className="space-y-3.5">
          <Input
            label="Follow-up call title"
            value={compareTitle}
            onChange={(e) => setCompareTitle(e.target.value)}
          />
          <label className="flex items-center justify-center gap-2 rounded-md border border-dashed border-[#CBD5E1] bg-[#F8FAFC] py-3 text-xs text-[#475569] hover:border-[#2563EB] cursor-pointer">
            <Upload className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>{compareFile ? compareFile.name : "Attach .txt/.md/.docx/.pdf (optional)"}</span>
            <input
              type="file"
              accept=".txt,.md,.docx,.pdf"
              className="hidden"
              onChange={(e) => setCompareFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <textarea
            rows={5}
            value={compareTranscript}
            onChange={(e) => setCompareTranscript(e.target.value)}
            placeholder="Or paste follow-up transcript text..."
            className="w-full rounded-md border border-[#E2E8F0] p-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
          />
          <div className="flex justify-end gap-2 pt-2 border-t border-[#E2E8F0]">
            <Button variant="outline" size="sm" onClick={() => setCompareOpen(false)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={busy === "compare"}
              disabled={!compareTranscript.trim() && !compareFile}
            >
              Run scope diff
            </Button>
          </div>
        </form>
      </Dialog>

      <ConfirmDialog
        open={lockConfirmOpen}
        onOpenChange={setLockConfirmOpen}
        title={workspace.baselineLocked ? "Unlock scope baseline?" : "Lock scope baseline?"}
        description={
          workspace.baselineLocked
            ? "Unlocking authorizes overwriting the locked baseline snapshot."
            : "Locking creates an immutable reference snapshot so follow-up calls produce Added/Modified/Removed diffs."
        }
        confirmLabel={workspace.baselineLocked ? "Unlock" : "Lock baseline"}
        loading={busy === "lock"}
        onConfirm={() => void handleToggleLock()}
      />

      {/* Live Proposal Sharing Dialog */}
      <Dialog
        open={shareOpen}
        onOpenChange={setShareOpen}
        title="Share Locked Scope Proposal"
        description={`Generate a read-only link for ${workspace.projectName} (${workspace.baselineVersion}) so clients can review requirements and PERT estimates directly.`}
        maxWidthClass="max-w-lg"
      >
        <div className="space-y-4">
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label className="block text-xs font-medium text-[#64748B] mb-1">
                Link Expiration
              </label>
              <select
                value={shareExpiryDays}
                onChange={(e) => setShareExpiryDays(e.target.value)}
                className="w-full h-9 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 text-sm text-[#0F172A]"
              >
                <option value="7">7 days</option>
                <option value="30">30 days</option>
                <option value="90">90 days</option>
                <option value="">Never expires</option>
              </select>
            </div>
            <Button
              variant="primary"
              size="sm"
              loading={busy === "share"}
              onClick={() => void handleCreateShareLink()}
            >
              <Share2 className="h-3.5 w-3.5" />
              <span>Generate link</span>
            </Button>
          </div>

          <div className="space-y-2 max-h-60 overflow-y-auto">
            {shareLinks.length === 0 ? (
              <p className="text-xs text-[#64748B] py-3 text-center border border-dashed border-[#E2E8F0] rounded-md">
                No share links generated yet.
              </p>
            ) : (
              shareLinks.map((link) => {
                const fullUrl =
                  typeof window !== "undefined"
                    ? `${window.location.origin}${link.share_path}`
                    : link.share_path;
                return (
                  <div
                    key={link.id}
                    className="flex items-center justify-between gap-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-mono text-[11px] text-[#0F172A]">{fullUrl}</p>
                      <p className="text-[11px] text-[#64748B] mt-0.5">
                        {link.is_revoked ? "Revoked" : "Active"} · {link.view_count} views
                        {link.expires_at
                          ? ` · Expires ${new Date(link.expires_at).toLocaleDateString()}`
                          : " · No expiry"}
                      </p>
                    </div>
                    {!link.is_revoked && (
                      <div className="flex items-center gap-1 shrink-0">
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => {
                            void navigator.clipboard.writeText(fullUrl);
                            toast({ title: "Link copied", variant: "success" });
                          }}
                        >
                          <Copy className="h-3 w-3" />
                        </Button>
                        <a
                          href={link.share_path}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex h-7 items-center justify-center rounded border border-[#E2E8F0] bg-[#FFFFFF] px-2 text-[#0F172A] hover:bg-[#F1F5F9]"
                        >
                          <ExternalLink className="h-3 w-3" />
                        </a>
                        <Button
                          variant="outline"
                          size="xs"
                          onClick={() => void handleRevokeShareLink(link.id)}
                          title="Revoke link"
                        >
                          <Trash2 className="h-3 w-3 text-[#DC2626]" />
                        </Button>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      </Dialog>
    </div>
  );
}
