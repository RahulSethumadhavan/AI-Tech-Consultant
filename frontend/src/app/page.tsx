"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RechartsTooltip,
} from "recharts";
import { ArrowRight, CheckCircle2, AlertTriangle, Activity } from "lucide-react";
import { apiClient } from "@/lib/api";
import { DEMO_RECENT_ACTIVITY, DEMO_TELEMETRY_SERIES } from "@/lib/mock-data";
import { Badge, Button, ErrorBanner } from "@/components/ui";
import { formatRelativeTime } from "@/lib/utils";

export default function DashboardPage() {
  const { data: healthResult } = useQuery({
    queryKey: ["health-status"],
    queryFn: () => apiClient.getHealth(),
  });

  const { data: sourcesResult } = useQuery({
    queryKey: ["dashboard-sources"],
    queryFn: () => apiClient.getSources(),
  });

  const { data: emailsResult } = useQuery({
    queryKey: ["dashboard-emails"],
    queryFn: () => apiClient.getEmails(),
  });

  const { data: evalsResult } = useQuery({
    queryKey: ["dashboard-evals"],
    queryFn: () => apiClient.getEvaluations(),
  });

  const isDemo = healthResult?.isDemoFallback ?? true;
  const sources = sourcesResult?.data ?? [];
  const totalChunks = sources.reduce((sum, s) => sum + s.chunksCount, 0);
  const pendingEmails =
    emailsResult?.data.items.filter((e) => e.draftStatus === "AI-Generated Draft").length ?? 0;
  const latestEval = evalsResult?.data[0];
  const providers = healthResult?.data.providers ?? [];

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {isDemo && (
        <ErrorBanner
          variant="info"
          title="Sample preview mode — Phase 7 backend wiring pending"
          description={`Displaying realistic enterprise telemetry until ${apiClient.baseUrl} is running with PostgreSQL + pgvector.`}
          action={
            <Link href="/knowledge">
              <Button variant="primary" size="xs">
                Open Knowledge Brain
                <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.5} />
              </Button>
            </Link>
          }
        />
      )}

      {/* 4 Compact KPI Stat Cards (tabular-nums, no sparklines) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
          <p className="text-xs font-medium text-[#64748B]">Indexed knowledge</p>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
              {sources.length} sources
            </span>
            <span className="font-mono text-xs text-[#64748B] tabular-nums">
              {totalChunks} chunks
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
          <p className="text-xs font-medium text-[#64748B]">Citation accuracy</p>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
              {latestEval ? `${Math.round(latestEval.citationAccuracy * 100)}%` : "96%"}
            </span>
            <Badge variant="success">Verified RRF</Badge>
          </div>
        </div>

        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
          <p className="text-xs font-medium text-[#64748B]">Email review queue</p>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
              {pendingEmails} pending
            </span>
            <Link
              href="/emails"
              className="text-xs font-medium text-[#2563EB] hover:text-[#1D4ED8]"
            >
              Review queue
            </Link>
          </div>
        </div>

        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
          <p className="text-xs font-medium text-[#64748B]">Median RAG latency</p>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
              {latestEval ? `${latestEval.avgLatencyMs} ms` : "642 ms"}
            </span>
            <span className="font-mono text-xs text-[#64748B] tabular-nums">pgvector + RRF</span>
          </div>
        </div>
      </div>

      {/* Wide Telemetry Chart + Narrow Activity & Provider Status List */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Wide Chart (8 cols) */}
        <div className="lg:col-span-8 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Advisory volume & retrieval throughput
              </h2>
              <p className="text-xs text-[#64748B]">
                Daily grounded Knowledge Brain queries and Groq-assisted client email drafts
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs text-[#64748B]">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#2563EB]" />
                RAG queries
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#16A34A]" />
                Email drafts
              </span>
            </div>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={DEMO_TELEMETRY_SERIES}
                margin={{ top: 8, right: 12, left: -16, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis
                  dataKey="date"
                  tick={{ fill: "#64748B", fontSize: 11 }}
                  axisLine={{ stroke: "#E2E8F0" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: "#64748B", fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <RechartsTooltip
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "#E2E8F0",
                    borderRadius: "6px",
                    fontSize: "12px",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="ragQueries"
                  name="RAG queries"
                  stroke="#2563EB"
                  strokeWidth={2}
                  fill="#2563EB"
                  fillOpacity={0.08}
                />
                <Area
                  type="monotone"
                  dataKey="emailsDrafted"
                  name="Email drafts"
                  stroke="#16A34A"
                  strokeWidth={2}
                  fill="#16A34A"
                  fillOpacity={0.08}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Narrow Activity & Provider Status List (4 cols) */}
        <div className="lg:col-span-4 flex flex-col gap-4">
          {/* Provider Health Card */}
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-[#0F172A]">AI provider health</h2>
              <Link
                href="/settings"
                className="text-xs font-medium text-[#2563EB] hover:text-[#1D4ED8]"
              >
                Configure
              </Link>
            </div>
            <div className="space-y-2.5">
              {providers.map((p) => (
                <div
                  key={p.provider}
                  className="flex items-center justify-between rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      {p.healthy ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A]" strokeWidth={1.5} />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5 text-[#D97706]" strokeWidth={1.5} />
                      )}
                      <span className="text-xs font-medium text-[#0F172A]">{p.label}</span>
                    </div>
                    <p className="mt-0.5 truncate font-mono text-[11px] text-[#64748B]">
                      {p.model}
                    </p>
                  </div>
                  <span className="font-mono text-[11px] text-[#64748B] tabular-nums">
                    {p.latencyMs ? `${p.latencyMs} ms` : "—"}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Recent Activity Feed */}
          <div className="flex-1 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-[#0F172A]">Recent activity</h2>
              <Activity className="h-4 w-4 text-[#64748B]" strokeWidth={1.5} />
            </div>
            <div className="divide-y divide-[#E2E8F0]">
              {DEMO_RECENT_ACTIVITY.map((item) => (
                <div key={item.id} className="py-2.5 first:pt-0 last:pb-0">
                  <div className="flex items-center justify-between gap-2">
                    <Badge
                      variant={
                        item.status === "success"
                          ? "success"
                          : item.status === "warning"
                            ? "warning"
                            : "primary"
                      }
                    >
                      {item.module}
                    </Badge>
                    <span className="font-mono text-[10px] text-[#64748B] tabular-nums">
                      {formatRelativeTime(item.timestamp)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-[#0F172A] leading-relaxed">{item.summary}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
