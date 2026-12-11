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
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { DEMO_SCOPE_WORKSPACE } from "@/lib/mock-data";
import type { RequirementClassification, ScopeWorkspaceData } from "@/lib/types";
import {
  Badge,
  Button,
  ConfirmDialog,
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

export default function MeetingScopePage() {
  const { toast } = useToast();
  const { data: scopeRes } = useQuery({
    queryKey: ["scope-workspace"],
    queryFn: () => apiClient.getScopeWorkspace(),
  });

  const [workspace, setWorkspace] = React.useState<ScopeWorkspaceData>(DEMO_SCOPE_WORKSPACE);
  React.useEffect(() => {
    if (scopeRes?.data) {
      setWorkspace(scopeRes.data);
    }
  }, [scopeRes]);

  const [activeTab, setActiveTab] = React.useState<"requirements" | "transcript" | "proposal" | "diff">(
    "requirements"
  );
  const [groupFilter, setGroupFilter] = React.useState<"All" | RequirementClassification>("All");
  const [lockConfirmOpen, setLockConfirmOpen] = React.useState(false);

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

  const handleTranscriptUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const text = typeof reader.result === "string" ? reader.result : "";
      const lines = text
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean);
      const parsedSegments = lines.slice(0, 20).map((line, i) => ({
        id: `up-${i}`,
        timestamp: `00:0${Math.floor(i / 2)}:${(i % 2) * 30 === 0 ? "00" : "30"}`,
        speaker: line.includes(":") ? line.split(":")[0] : "Meeting Participant",
        text: line.includes(":") ? line.split(":").slice(1).join(":").trim() : line,
      }));
      setWorkspace((prev) => ({
        ...prev,
        transcriptSegments: parsedSegments.length ? parsedSegments : prev.transcriptSegments,
      }));
      setActiveTab("transcript");
      toast({
        title: "Transcript loaded",
        description: `Parsed ${parsedSegments.length} segments from ${file.name}.`,
        variant: "success",
      });
    };
    reader.readAsText(file);
  };

  const handleExportMarkdown = () => {
    const blob = new Blob([workspace.proposalMarkdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${workspace.projectId}-proposal.md`;
    a.click();
    URL.revokeObjectURL(url);
    toast({ title: "Exported Markdown proposal", variant: "success" });
  };

  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(workspace, null, 2)], {
      type: "application/json;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${workspace.projectId}-scope-baseline.json`;
    a.click();
    URL.revokeObjectURL(url);
    toast({ title: "Exported Scope JSON package", variant: "success" });
  };

  const handleToggleLock = () => {
    setWorkspace((prev) => ({
      ...prev,
      baselineLocked: !prev.baselineLocked,
      baselineVersion: prev.baselineLocked ? "v1.2-draft" : "v1.2-locked",
    }));
    setLockConfirmOpen(false);
    toast({
      title: workspace.baselineLocked ? "Baseline unlocked" : "Scope baseline locked",
      description: workspace.baselineLocked
        ? "Requirements can now be edited."
        : "Baseline snapshot pinned for scope change comparison.",
      variant: "info",
    });
  };

  return (
    <div className="mx-auto max-w-7xl space-y-4">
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
            Client: {workspace.clientName} · Discovery date: {workspace.meetingDate}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-3 text-[13px] font-medium text-[#0F172A] hover:bg-[#F8FAFC] cursor-pointer">
            <Upload className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
            <span>Upload transcript</span>
            <input
              type="file"
              accept=".txt,.md,.vtt"
              className="hidden"
              onChange={handleTranscriptUpload}
            />
          </label>

          <Button variant="outline" size="sm" onClick={handleExportMarkdown}>
            <Download className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Export .md</span>
          </Button>

          <Button variant="outline" size="sm" onClick={handleExportJson}>
            <Download className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Export JSON</span>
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
        </div>
      </div>

      {/* 3-Point AI-Assisted Estimate Card */}
      <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <Calculator className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
            <h3 className="text-sm font-semibold text-[#0F172A]">
              3-Point PERT delivery estimate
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
      </div>

      {/* Navigation Tabs for Requirements, Transcript, Proposal, and Scope Diff */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={activeTab}
          onChange={(v) => setActiveTab(v as typeof activeTab)}
          tabs={[
            { id: "requirements", label: "Requirements", count: workspace.requirements.length },
            { id: "transcript", label: "Transcript", count: workspace.transcriptSegments.length },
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

      {/* Tab Content */}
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
                  {req.citationRef && (
                    <span className="mt-1 inline-flex items-center gap-1 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5 text-[11px] text-[#475569]">
                      <FileText className="h-3 w-3 text-[#2563EB]" strokeWidth={1.5} />
                      {req.citationRef.sourceTitle} (p.{req.citationRef.pageNumber})
                    </span>
                  )}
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
                  <p className="mt-0.5 text-[13px] text-[#1E293B] leading-relaxed">{seg.text}</p>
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
              {workspace.proposalMarkdown}
            </ReactMarkdown>
          </div>
        </div>
      )}

      {activeTab === "diff" && (
        <div className="space-y-3">
          <div className="flex items-center gap-2 text-xs text-[#64748B]">
            <GitCompare className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
            <span>
              Comparing current working scope against locked baseline{" "}
              <span className="font-mono text-[#0F172A]">v1.1-baseline</span>
            </span>
          </div>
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
                  <TableCell className="font-mono text-xs text-[#64748B]">{d.code}</TableCell>
                  <TableCell className="font-medium">{d.title}</TableCell>
                  <TableCell className="text-xs text-[#475569]">
                    {d.previousValue && <span className="line-through mr-2">{d.previousValue}</span>}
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
                      {d.hoursDelta > 0 ? `+${d.hoursDelta.toFixed(1)}h` : `${d.hoursDelta.toFixed(1)}h`}
                    </span>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      <ConfirmDialog
        open={lockConfirmOpen}
        onOpenChange={setLockConfirmOpen}
        title={workspace.baselineLocked ? "Unlock scope baseline?" : "Lock scope baseline?"}
        description={
          workspace.baselineLocked
            ? "Unlocking allows edits to requirements and estimates before the next formal SOW snapshot."
            : "Locking creates an immutable reference snapshot so future scope additions appear in the comparison diff."
        }
        confirmLabel={workspace.baselineLocked ? "Unlock" : "Lock baseline"}
        onConfirm={handleToggleLock}
      />
    </div>
  );
}
