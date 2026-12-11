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
import { Badge, Button, EmptyState, ErrorBanner, Skeleton } from "@/components/ui";
import { formatRelativeTime } from "@/lib/utils";

export default function DashboardPage() {
  const { data: summaryRes, isLoading } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiClient.getDashboardSummary(),
  });

  const isOffline = summaryRes?.isOffline ?? false;
  const summary = summaryRes?.data;

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {isOffline && (
        <ErrorBanner
          variant="warning"
          title="Offline Preview Mode — Backend unreachable"
          description={`Displaying sample telemetry until ${apiClient.baseUrl} is running with PostgreSQL + pgvector.`}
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
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-28" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
                {summary?.totalSources ?? 0} sources
              </span>
              <span className="font-mono text-xs text-[#64748B] tabular-nums">
                {summary?.totalChunks ?? 0} chunks
              </span>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
          <p className="text-xs font-medium text-[#64748B]">Knowledge queries</p>
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-24" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
                {summary?.knowledgeQueries ?? 0}
              </span>
              <Link
                href="/knowledge"
                className="text-xs font-medium text-[#2563EB] hover:text-[#1D4ED8]"
              >
                Ask Brain
              </Link>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
          <p className="text-xs font-medium text-[#64748B]">Email review queue</p>
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-28" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
                {summary?.pendingEmailReviews ?? 0} pending
              </span>
              <Link
                href="/emails"
                className="text-xs font-medium text-[#2563EB] hover:text-[#1D4ED8]"
              >
                {summary?.emailApprovals ?? 0} approved
              </Link>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
          <p className="text-xs font-medium text-[#64748B]">Scope & meetings</p>
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-28" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#0F172A] tabular-nums">
                {summary?.projectsCount ?? 0} projects
              </span>
              <span className="font-mono text-xs text-[#64748B] tabular-nums">
                {summary?.meetingsAnalyzed ?? 0} meetings
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Wide Telemetry Chart + Narrow Activity & Provider Status List */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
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

          {!summary || summary.telemetrySeries.length === 0 ? (
            <EmptyState
              title="No telemetry recorded yet"
              description="Query the Knowledge Brain or analyze client emails to populate daily throughput metrics."
            />
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={summary.telemetrySeries}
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
          )}
        </div>

        {/* Narrow Activity & Provider Status List */}
        <div className="lg:col-span-4 flex flex-col gap-4">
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
              {(summary?.providers ?? []).map((p) => (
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
                    {p.latencyMs ? `${p.latencyMs} ms` : p.configured ? "Ready" : "No key"}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="flex-1 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-[#0F172A]">Recent activity</h2>
              <Activity className="h-4 w-4 text-[#64748B]" strokeWidth={1.5} />
            </div>
            {!summary || summary.recentActivity.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                No recent jobs, email drafts, or evaluation runs recorded yet.
              </p>
            ) : (
              <div className="divide-y divide-[#E2E8F0]">
                {summary.recentActivity.map((item) => (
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
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
