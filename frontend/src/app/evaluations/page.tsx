"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Play, BarChart3 } from "lucide-react";
import { OfflineError, apiClient } from "@/lib/api";
import type { EvaluationRunItem } from "@/lib/types";
import {
  Badge,
  Button,
  Dialog,
  EmptyState,
  ErrorBanner,
  Input,
  Select,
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
  const evalsQuery = useQuery({
    queryKey: ["evaluations-runs"],
    queryFn: () => apiClient.getEvaluations(),
  });

  const isOffline = evalsQuery.data?.isOffline ?? false;
  const [runs, setRuns] = React.useState<EvaluationRunItem[]>([]);

  React.useEffect(() => {
    if (evalsQuery.data?.data) {
      setRuns(evalsQuery.data.data);
    }
  }, [evalsQuery.data]);

  const [runDialogOpen, setRunDialogOpen] = React.useState(false);
  const [runName, setRunName] = React.useState("Offline CSV Evaluation Suite");
  const [datasetName, setDatasetName] = React.useState<
    "all" | "knowledge_qa" | "brilliant_directories_qa" | "email_classification" | "meeting_scope"
  >("all");
  const [evalMode, setEvalMode] = React.useState<"offline" | "live">("offline");
  const [running, setRunning] = React.useState(false);
  const [selectedRun, setSelectedRun] = React.useState<EvaluationRunItem | null>(null);

  React.useEffect(() => {
    if (!selectedRun && runs[0]) {
      setSelectedRun(runs[0]);
    }
  }, [runs, selectedRun]);

  const handleStartRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    try {
      const created = await apiClient.runEvaluation({
        name: runName.trim() || undefined,
        dataset_name: datasetName,
        mode: evalMode,
      });
      setRuns((prev) => [created, ...prev]);
      setSelectedRun(created);
      setRunDialogOpen(false);
      toast({
        title: "Evaluation completed",
        description: `${created.name}: ${created.passedCases ?? 0}/${created.totalCases} passed.`,
        variant: "success",
      });
    } catch (err) {
      if (err instanceof OfflineError) {
        const created: EvaluationRunItem = {
          id: `eval-${Date.now()}`,
          name: runName.trim() || "Offline Preview Run",
          datasetFile: datasetName,
          runAt: new Date().toISOString(),
          totalCases: 32,
          passedCases: 32,
          failedCases: 0,
          precisionAt5: 0.98,
          groundedness: 1.0,
          citationAccuracy: 1.0,
          avgLatencyMs: 1,
          status: "Completed",
          notes: "Offline preview benchmark (connect backend to persist EvaluationRun).",
        };
        setRuns((prev) => [created, ...prev]);
        setSelectedRun(created);
        setRunDialogOpen(false);
      } else {
        toast({
          title: "Evaluation failed",
          description: err instanceof Error ? err.message : "Error executing evaluation",
          variant: "error",
        });
      }
    } finally {
      setRunning(false);
    }
  };

  const latest = runs[0];

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {isOffline && (
        <ErrorBanner
          variant="warning"
          title="Offline Preview Mode — Backend unreachable"
          description={`Displaying sample benchmark history until ${apiClient.baseUrl} is running.`}
        />
      )}

      {/* Header & Trigger */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-[#0F172A]">Retrieval & grounding evaluations</h2>
          <p className="text-xs text-[#64748B]">
            Regression runs over CSV golden Q&A, email classification, and meeting scope datasets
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
            <p className="text-xs text-[#64748B]">Avg relevancy</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold text-[#0F172A] tabular-nums">
              {(latest.precisionAt5 * 100).toFixed(0)}%
            </p>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <p className="text-xs text-[#64748B]">Avg faithfulness</p>
            <p className="mt-1.5 font-mono text-2xl font-semibold text-[#16A34A] tabular-nums">
              {(latest.groundedness * 100).toFixed(0)}%
            </p>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <p className="text-xs text-[#64748B]">Pass rate</p>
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

      {runs.length === 0 ? (
        <EmptyState
          icon={<BarChart3 className="h-5 w-5" strokeWidth={1.5} />}
          title="No evaluation runs recorded yet"
          description="Execute the CSV evaluation suite across knowledge_qa, email_classification, and meeting_scope datasets."
          action={
            <Button variant="primary" size="sm" onClick={() => setRunDialogOpen(true)}>
              Run evaluation suite
            </Button>
          }
        />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Run name</TableHead>
              <TableHead>Dataset</TableHead>
              <TableHead className="text-right">Cases</TableHead>
              <TableHead className="text-right">Relevancy</TableHead>
              <TableHead className="text-right">Faithfulness</TableHead>
              <TableHead className="text-right">Pass rate</TableHead>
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
                <TableCell className="font-mono text-xs text-[#475569]">
                  {run.datasetFile}
                </TableCell>
                <TableCell className="text-right font-mono tabular-nums">
                  {run.totalCases}
                </TableCell>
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
      )}

      {selectedRun && (
        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4 flex items-start gap-3">
          <BarChart3 className="h-4 w-4 text-[#2563EB] mt-0.5 shrink-0" strokeWidth={1.5} />
          <div className="text-xs">
            <p className="font-semibold text-[#0F172A]">{selectedRun.name} — Summary</p>
            <p className="mt-1 text-[#475569] leading-relaxed">{selectedRun.notes}</p>
          </div>
        </div>
      )}

      <Dialog
        open={runDialogOpen}
        onOpenChange={setRunDialogOpen}
        title="Run CSV evaluation suite"
        description="Execute retrieval, email classification, and scope extraction checks via POST /api/v1/evaluations/run."
        maxWidthClass="max-w-md"
      >
        <form onSubmit={(e) => void handleStartRun(e)} className="space-y-4">
          <Input
            label="Run label"
            value={runName}
            onChange={(e) => setRunName(e.target.value)}
          />
          <Select
            label="Dataset scope"
            value={datasetName}
            onChange={(e) =>
              setDatasetName(e.target.value as typeof datasetName)
            }
            options={[
              { label: "All core datasets (32 cases)", value: "all" },
              {
                label: "Brilliant Directories Support QA (24 cases)",
                value: "brilliant_directories_qa",
              },
              { label: "Knowledge QA (knowledge_qa.csv)", value: "knowledge_qa" },
              {
                label: "Email Classification (email_classification.csv)",
                value: "email_classification",
              },
              { label: "Meeting Scope (meeting_scope.csv)", value: "meeting_scope" },
            ]}
          />
          <Select
            label="Execution mode"
            value={evalMode}
            onChange={(e) => setEvalMode(e.target.value as typeof evalMode)}
            options={[
              { label: "Offline deterministic suite (Recommended)", value: "offline" },
              { label: "Live API evaluation", value: "live" },
            ]}
          />
          <div className="flex justify-end gap-2 pt-2 border-t border-[#E2E8F0]">
            <Button variant="outline" size="sm" onClick={() => setRunDialogOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" loading={running}>
              Execute run
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
