"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Play, Upload, BarChart3 } from "lucide-react";
import { apiClient } from "@/lib/api";
import { DEMO_EVALUATIONS } from "@/lib/mock-data";
import type { EvaluationRunItem } from "@/lib/types";
import {
  Badge,
  Button,
  Dialog,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  useToast,
} from "@/components/ui";
import { formatRelativeTime } from "@/lib/utils";

export default function EvaluationsPage() {
  const { toast } = useToast();
  const { data: evalsRes } = useQuery({
    queryKey: ["evaluations-runs"],
    queryFn: () => apiClient.getEvaluations(),
  });

  const [runs, setRuns] = React.useState<EvaluationRunItem[]>(DEMO_EVALUATIONS);
  React.useEffect(() => {
    if (evalsRes?.data) setRuns(evalsRes.data);
  }, [evalsRes]);

  const [runDialogOpen, setRunDialogOpen] = React.useState(false);
  const [runName, setRunName] = React.useState("Custom CSV Evaluation Run");
  const [datasetFile, setDatasetFile] = React.useState("evals/knowledge_qa_v2.csv");
  const [selectedRun, setSelectedRun] = React.useState<EvaluationRunItem | null>(runs[0] ?? null);

  const handleStartRun = (e: React.FormEvent) => {
    e.preventDefault();
    const created: EvaluationRunItem = {
      id: `eval-${Date.now()}`,
      name: runName.trim() || "Ad-hoc Evaluation Run",
      datasetFile: datasetFile.trim() || "evals/custom_suite.csv",
      runAt: new Date().toISOString(),
      totalCases: 45,
      precisionAt5: 0.92,
      groundedness: 0.95,
      citationAccuracy: 0.96,
      avgLatencyMs: 610,
      status: "Completed",
      notes: "Triggered from Evaluations workbench (demo benchmark metrics).",
    };
    setRuns((prev) => [created, ...prev]);
    setSelectedRun(created);
    setRunDialogOpen(false);
    toast({
      title: "Evaluation completed",
      description: `${created.name} scored ${Math.round(created.citationAccuracy * 100)}% citation accuracy.`,
      variant: "success",
    });
  };

  const handleCsvUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setDatasetFile(file.name);
    toast({ title: "CSV dataset attached", description: file.name, variant: "info" });
  };

  const latest = runs[0];

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {/* Header & Trigger */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-[#0F172A]">Retrieval & grounding evaluations</h2>
          <p className="text-xs text-[#64748B]">
            Regression runs over CSV golden Q&A and email triage benchmarks
          </p>
        </div>
        <Button variant="primary" size="sm" onClick={() => setRunDialogOpen(true)}>
          <Play className="h-3.5 w-3.5" strokeWidth={1.5} />
          <span>Run CSV evaluation</span>
        </Button>
      </div>

      {/* Latest Benchmark KPIs */}
      {latest && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <p className="text-xs text-[#64748B]">Precision@5</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold text-[#0F172A] tabular-nums">
              {(latest.precisionAt5 * 100).toFixed(0)}%
            </p>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <p className="text-xs text-[#64748B]">Groundedness</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold text-[#16A34A] tabular-nums">
              {(latest.groundedness * 100).toFixed(0)}%
            </p>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <p className="text-xs text-[#64748B]">Citation accuracy</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold text-[#2563EB] tabular-nums">
              {(latest.citationAccuracy * 100).toFixed(0)}%
            </p>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <p className="text-xs text-[#64748B]">Mean latency</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold text-[#0F172A] tabular-nums">
              {latest.avgLatencyMs} ms
            </p>
          </div>
        </div>
      )}

      {/* Evaluation Runs Table */}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Run name</TableHead>
            <TableHead>Dataset</TableHead>
            <TableHead className="text-right">Cases</TableHead>
            <TableHead className="text-right">P@5</TableHead>
            <TableHead className="text-right">Grounded</TableHead>
            <TableHead className="text-right">Citations</TableHead>
            <TableHead className="text-right">Latency</TableHead>
            <TableHead>Status</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {runs.map((run) => (
            <TableRow
              key={run.id}
              onClick={() => setSelectedRun(run)}
              className="cursor-pointer"
            >
              <TableCell>
                <p className="font-medium text-[#0F172A]">{run.name}</p>
                <p className="text-[11px] text-[#64748B]">{formatRelativeTime(run.runAt)}</p>
              </TableCell>
              <TableCell className="font-mono text-xs text-[#475569]">{run.datasetFile}</TableCell>
              <TableCell className="text-right font-mono tabular-nums">{run.totalCases}</TableCell>
              <TableCell className="text-right font-mono tabular-nums">
                {(run.precisionAt5 * 100).toFixed(0)}%
              </TableCell>
              <TableCell className="text-right font-mono tabular-nums">
                {(run.groundedness * 100).toFixed(0)}%
              </TableCell>
              <TableCell className="text-right font-mono font-semibold text-[#2563EB] tabular-nums">
                {(run.citationAccuracy * 100).toFixed(0)}%
              </TableCell>
              <TableCell className="text-right font-mono tabular-nums">
                {run.avgLatencyMs} ms
              </TableCell>
              <TableCell>
                <Badge variant={run.status === "Completed" ? "success" : "warning"}>
                  {run.status}
                </Badge>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>

      {/* Run Notes Inspector */}
      {selectedRun && (
        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4 flex items-start gap-3">
          <BarChart3 className="h-4 w-4 text-[#2563EB] mt-0.5 shrink-0" strokeWidth={1.5} />
          <div className="text-xs">
            <p className="font-semibold text-[#0F172A]">{selectedRun.name} — Findings</p>
            <p className="mt-1 text-[#475569] leading-relaxed">{selectedRun.notes}</p>
          </div>
        </div>
      )}

      <Dialog
        open={runDialogOpen}
        onOpenChange={setRunDialogOpen}
        title="Run CSV evaluation suite"
        description="Execute retrieval and grounding metrics against a golden CSV dataset."
        maxWidthClass="max-w-md"
      >
        <form onSubmit={handleStartRun} className="space-y-4">
          <Input
            label="Run label"
            value={runName}
            onChange={(e) => setRunName(e.target.value)}
          />
          <Input
            label="Dataset path or filename"
            value={datasetFile}
            onChange={(e) => setDatasetFile(e.target.value)}
          />
          <label className="flex items-center justify-center gap-2 rounded-md border border-dashed border-[#CBD5E1] bg-[#F8FAFC] py-3 text-xs text-[#475569] hover:border-[#2563EB] cursor-pointer">
            <Upload className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Upload local .csv test set</span>
            <input type="file" accept=".csv" className="hidden" onChange={handleCsvUpload} />
          </label>
          <div className="flex justify-end gap-2 pt-2 border-t border-[#E2E8F0]">
            <Button variant="outline" size="sm" onClick={() => setRunDialogOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm">
              Execute run
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
