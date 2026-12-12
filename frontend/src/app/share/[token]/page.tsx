"use client";

import * as React from "react";
import { useParams } from "next/navigation";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Lock, Printer, ShieldCheck, AlertCircle } from "lucide-react";
import { apiClient } from "@/lib/api";
import type { SharedProposalData } from "@/lib/types";
import {
  Badge,
  Button,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";
import { formatCurrency } from "@/lib/utils";

export default function SharedProposalPage() {
  const params = useParams<{ token: string }>();
  const token = params?.token ?? "";

  const [data, setData] = React.useState<SharedProposalData | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState(true);

  React.useEffect(() => {
    if (!token) return;
    let active = true;
    setLoading(true);
    apiClient
      .getSharedProposal(token)
      .then((res) => {
        if (!active) return;
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Proposal link is invalid or expired.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  if (loading) {
    return (
      <div className="min-h-screen bg-[#FAF9F6] flex items-center justify-center p-6">
        <p className="text-sm text-[#64748B]">Loading locked proposal...</p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen bg-[#FAF9F6] flex items-center justify-center p-6">
        <div className="max-w-md w-full rounded-xl border border-[#E2E8F0] bg-[#FFFFFF] p-6 text-center space-y-3">
          <AlertCircle className="h-8 w-8 text-[#DC2626] mx-auto" strokeWidth={1.5} />
          <h1 className="text-base font-semibold text-[#0F172A]">Proposal Unavailable</h1>
          <p className="text-xs text-[#64748B]">
            {error || "This shareable proposal link is invalid, expired, or has been revoked."}
          </p>
        </div>
      </div>
    );
  }

  const totalExpectedHours = data.estimateItems.reduce((sum, item) => sum + item.expectedHours, 0);
  const totalEstimatedCost = data.estimateItems.reduce(
    (sum, item) => sum + item.expectedHours * item.hourlyRate,
    0
  );

  return (
    <div className="min-h-screen bg-[#FAF9F6] text-[#141413]">
      <header className="border-b border-[#E5E4DF] bg-[#FFFFFF] px-6 py-4 print:hidden">
        <div className="mx-auto max-w-5xl flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#141413] text-white">
              <ShieldCheck className="h-4 w-4" strokeWidth={1.6} />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#141413]">Client Scope Proposal</p>
              <p className="text-[11px] text-[#5C5B57]">Read-only verified baseline</p>
            </div>
          </div>
          <Button variant="outline" size="sm" onClick={() => window.print()}>
            <Printer className="h-3.5 w-3.5" />
            <span>Print / Save PDF</span>
          </Button>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-8 space-y-6">
        <div className="rounded-xl border border-[#E2E8F0] bg-[#FFFFFF] p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-semibold text-[#0F172A]">{data.projectName}</h1>
                <Badge variant="success">
                  <Lock className="h-3 w-3 mr-1" />
                  {data.versionLabel}
                </Badge>
              </div>
              <p className="mt-1 text-xs text-[#64748B]">
                {data.clientName ? `Prepared for ${data.clientName} · ` : ""}
                {data.lockedAt
                  ? `Locked on ${new Date(data.lockedAt).toLocaleDateString()}`
                  : "Verified Baseline"}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <p className="text-[11px] text-[#64748B]">Scoped Requirements</p>
              <p className="mt-1 text-lg font-semibold text-[#0F172A] tabular-nums">
                {data.requirements.length}
              </p>
            </div>
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <p className="text-[11px] text-[#64748B]">Expected PERT Effort</p>
              <p className="mt-1 text-lg font-semibold text-[#0F172A] tabular-nums">
                {totalExpectedHours.toFixed(1)} hrs
              </p>
            </div>
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <p className="text-[11px] text-[#64748B]">Estimated Investment</p>
              <p className="mt-1 text-lg font-semibold text-[#0F172A] tabular-nums">
                {formatCurrency(totalEstimatedCost)}
              </p>
            </div>
          </div>
        </div>

        <section className="rounded-xl border border-[#E2E8F0] bg-[#FFFFFF] p-6 space-y-3">
          <h2 className="text-sm font-semibold text-[#0F172A]">Requirements &amp; Feasibility</h2>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Requirement</TableHead>
                <TableHead>Certainty</TableHead>
                <TableHead>Feasibility</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.requirements.map((req) => (
                <TableRow key={req.id}>
                  <TableCell className="font-mono text-xs">{req.code}</TableCell>
                  <TableCell className="text-xs font-medium text-[#0F172A]">
                    <div>{req.title}</div>
                    {req.feasibilityNote && (
                      <div className="text-[11px] text-[#64748B] mt-0.5">{req.feasibilityNote}</div>
                    )}
                  </TableCell>
                  <TableCell>
                    <Badge variant="neutral">{req.classification}</Badge>
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant={
                        req.feasibility === "Feasible"
                          ? "success"
                          : req.feasibility === "Risk"
                            ? "error"
                            : "warning"
                      }
                    >
                      {req.feasibility}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>

        <section className="rounded-xl border border-[#E2E8F0] bg-[#FFFFFF] p-6 space-y-3">
          <h2 className="text-sm font-semibold text-[#0F172A]">3-Point PERT Effort Estimate</h2>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Workstream</TableHead>
                <TableHead className="text-right">Optimistic</TableHead>
                <TableHead className="text-right">Likely</TableHead>
                <TableHead className="text-right">Pessimistic</TableHead>
                <TableHead className="text-right">Expected</TableHead>
                <TableHead className="text-right">Cost</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.estimateItems.map((item, idx) => (
                <TableRow key={idx}>
                  <TableCell className="text-xs font-medium text-[#0F172A]">
                    {item.workstream}
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs">
                    {item.optimisticHours.toFixed(1)}h
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs">
                    {item.mostLikelyHours.toFixed(1)}h
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs">
                    {item.pessimisticHours.toFixed(1)}h
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs font-semibold">
                    {item.expectedHours.toFixed(1)}h
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs">
                    {formatCurrency(item.expectedHours * item.hourlyRate)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>

        {data.proposalMarkdown && (
          <section className="rounded-xl border border-[#E2E8F0] bg-[#FFFFFF] p-6 prose prose-sm max-w-none">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{data.proposalMarkdown}</ReactMarkdown>
          </section>
        )}
      </main>
    </div>
  );
}
