"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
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
import {
  ArrowRight,
  Activity,
  BookOpen,
  Mail,
  FileText,
  CheckCircle2,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { cn, formatRelativeTime } from "@/lib/utils";
import { Badge, Button, EmptyState, Skeleton } from "@/components/ui";

type IslandKey = "knowledge" | "emails" | "scope";

interface IslandModule {
  key: IslandKey;
  label: string;
  href: string;
  cta: string;
  headline: string;
  summary: string;
  highlights: string[];
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

const ISLAND_MODULES: IslandModule[] = [
  {
    key: "knowledge",
    label: "Knowledge Brain",
    href: "/knowledge",
    cta: "Open Knowledge Brain",
    headline: "Source-grounded answers with instant page citations",
    summary:
      "Index PDFs, DOCX, technical docs, and web sitemaps into a unified repository. Ask questions and jump straight to the exact cited page and highlighted passage.",
    highlights: ["Hybrid vector + keyword retrieval", "Page-level citation viewer", "Human escalation queue"],
    icon: BookOpen,
  },
  {
    key: "emails",
    label: "Email Assistant",
    href: "/emails",
    cta: "Open Email Assistant",
    headline: "Triage client threads and draft verified replies",
    summary:
      "Classify incoming client emails by intent, urgency, and risk, ground every reply in your Knowledge Brain, and require explicit consultant approval before sending.",
    highlights: ["8-category intake triage", "Knowledge-backed drafts", "Consecutive approval tracking"],
    icon: Mail,
  },
  {
    key: "scope",
    label: "Meeting & Scope",
    href: "/scope",
    cta: "Open Meeting & Scope",
    headline: "Turn discovery transcripts into locked project scopes",
    summary:
      "Extract confirmed requirements, assumptions, and open questions from meeting transcripts, run feasibility checks, generate 3-point estimates, and compare baseline changes.",
    highlights: ["Confirmed vs. assumed split", "3-point effort estimation", "DOCX & PDF proposal export"],
    icon: FileText,
  },
];

export default function DashboardPage() {
  const router = useRouter();
  const [activeIsland, setActiveIsland] = React.useState<IslandKey>("knowledge");

  const { data: summaryRes, isLoading } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiClient.getDashboardSummary(),
  });

  const summary = summaryRes?.data;
  const currentIsland = ISLAND_MODULES.find((m) => m.key === activeIsland) ?? ISLAND_MODULES[0];

  const getModuleMetric = (key: IslandKey): string => {
    if (!summary) return "Ready";
    if (key === "knowledge") return `${summary.totalSources} sources · ${summary.knowledgeQueries} queries`;
    if (key === "emails") return `${summary.pendingEmailReviews} pending · ${summary.emailApprovals} approved`;
    return `${summary.projectsCount} projects · ${summary.meetingsAnalyzed} meetings`;
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 pb-8">
      {/* Executive Client Welcome + Dynamic Island Switcher */}
      <section className="rounded-2xl border border-[#E5E4DF] bg-[#FFFFFF] px-6 py-7 shadow-[0_1px_2px_rgba(20,20,19,0.04)]">
        <div className="mx-auto max-w-3xl text-center space-y-3">
          <p className="text-xs font-medium text-[#2563EB]">
            AI Tech Consultant Workspace
          </p>
          <h2 className="font-editorial text-[30px] sm:text-[36px] leading-[1.14] font-medium text-[#141413]">
            Welcome to your technical advisory studio
          </h2>
          <p className="mx-auto max-w-2xl text-[14px] leading-relaxed text-[#5C5B57]">
            A unified consulting workspace that turns your engineering documentation, client emails,
            and discovery meetings into verifiable answers, approved responses, and structured project scopes.
          </p>

          {/* Dynamic Island 3-Module Pill Bar (Reference-inspired) */}
          <div className="pt-3 flex justify-center">
            <div
              role="tablist"
              aria-label="Core consulting modules"
              className="inline-flex flex-wrap items-center justify-center gap-1.5 rounded-full border border-[#E5E4DF] bg-[#FAF9F6] p-1.5 shadow-[0_4px_16px_rgba(20,20,19,0.05)]"
            >
              {ISLAND_MODULES.map((mod) => {
                const Icon = mod.icon;
                const selected = activeIsland === mod.key;
                return (
                  <button
                    key={mod.key}
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    onClick={() => setActiveIsland(mod.key)}
                    onDoubleClick={() => router.push(mod.href)}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-full px-4 py-2 text-[13px] font-medium transition-editorial cursor-pointer",
                      selected
                        ? "bg-[#2563EB] text-white shadow-[0_2px_8px_rgba(37,99,235,0.28)]"
                        : "text-[#475569] hover:bg-[#FFFFFF] hover:text-[#141413]"
                    )}
                  >
                    <Icon
                      className={cn(
                        "h-4 w-4 transition-editorial",
                        selected ? "text-white scale-105" : "text-[#5C5B57]"
                      )}
                      strokeWidth={1.6}
                    />
                    <span>{mod.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Dynamic Island Contextual Detail Card */}
        <div
          key={currentIsland.key}
          className="animate-editorial-in mt-6 rounded-xl border border-[#E5E4DF] bg-[#FAF9F6] p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-5"
        >
          <div className="space-y-2.5 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2.5">
              <h3 className="font-editorial text-[20px] font-medium text-[#141413]">
                {currentIsland.headline}
              </h3>
              <span className="rounded-full border border-[#E5E4DF] bg-[#FFFFFF] px-2.5 py-0.5 font-mono text-[11px] text-[#5C5B57] tabular-nums">
                {getModuleMetric(currentIsland.key)}
              </span>
            </div>
            <p className="text-[13px] leading-relaxed text-[#5C5B57]">
              {currentIsland.summary}
            </p>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 pt-0.5">
              {currentIsland.highlights.map((item) => (
                <span
                  key={item}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-[#141413]"
                >
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A]" strokeWidth={1.6} />
                  {item}
                </span>
              ))}
            </div>
          </div>

          <div className="shrink-0 flex items-center gap-2.5">
            <Link href={currentIsland.href}>
              <Button variant="primary" size="md" className="rounded-lg px-4">
                <span>{currentIsland.cta}</span>
                <ArrowRight className="h-4 w-4" strokeWidth={1.6} />
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {/* 4 Compact KPI Stat Cards (tabular-nums) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] p-4 transition-editorial hover:border-[#CBD5E1]">
          <p className="text-xs font-medium text-[#5C5B57]">Indexed knowledge</p>
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-28" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#141413] tabular-nums">
                {summary?.totalSources ?? 0} sources
              </span>
              <span className="font-mono text-xs text-[#5C5B57] tabular-nums">
                {summary?.totalChunks ?? 0} chunks
              </span>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] p-4 transition-editorial hover:border-[#CBD5E1]">
          <p className="text-xs font-medium text-[#5C5B57]">Knowledge queries</p>
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-24" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#141413] tabular-nums">
                {summary?.knowledgeQueries ?? 0}
              </span>
              <Link
                href="/knowledge"
                className="text-xs font-medium text-[#2563EB] transition-editorial hover:text-[#1D4ED8]"
              >
                Ask Brain
              </Link>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] p-4 transition-editorial hover:border-[#CBD5E1]">
          <p className="text-xs font-medium text-[#5C5B57]">Email review queue</p>
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-28" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#141413] tabular-nums">
                {summary?.pendingEmailReviews ?? 0} pending
              </span>
              <Link
                href="/emails"
                className="text-xs font-medium text-[#2563EB] transition-editorial hover:text-[#1D4ED8]"
              >
                {summary?.emailApprovals ?? 0} approved
              </Link>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] p-4 transition-editorial hover:border-[#CBD5E1]">
          <p className="text-xs font-medium text-[#5C5B57]">Scope & meetings</p>
          {isLoading ? (
            <Skeleton className="mt-2 h-7 w-28" />
          ) : (
            <div className="mt-2 flex items-baseline justify-between">
              <span className="text-2xl font-semibold text-[#141413] tabular-nums">
                {summary?.projectsCount ?? 0} projects
              </span>
              <span className="font-mono text-xs text-[#5C5B57] tabular-nums">
                {summary?.meetingsAnalyzed ?? 0} meetings
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Wide Telemetry Chart + Recent Activity List */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
              <h3 className="font-editorial text-[17px] font-medium text-[#141413]">
                Advisory volume & retrieval throughput
              </h3>
              <p className="text-xs text-[#5C5B57]">
                Daily grounded Knowledge Brain queries and consultant-reviewed email drafts
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs text-[#5C5B57]">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#2563EB]" />
                Knowledge queries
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
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E4DF" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tick={{ fill: "#5C5B57", fontSize: 11 }}
                    axisLine={{ stroke: "#E5E4DF" }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: "#5C5B57", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <RechartsTooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#E5E4DF",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="ragQueries"
                    name="Knowledge queries"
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

        {/* Narrow Recent Activity Feed */}
        <div className="lg:col-span-4 rounded-xl border border-[#E5E4DF] bg-[#FFFFFF] p-5 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-editorial text-[17px] font-medium text-[#141413]">
              Recent activity
            </h3>
            <Activity className="h-4 w-4 text-[#5C5B57]" strokeWidth={1.5} />
          </div>
          {!summary || summary.recentActivity.length === 0 ? (
            <p className="text-xs text-[#5C5B57]">
              No recent jobs, email drafts, or evaluation runs recorded yet.
            </p>
          ) : (
            <div className="divide-y divide-[#E5E4DF]">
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
                    <span className="font-mono text-[11px] text-[#5C5B57] tabular-nums">
                      {formatRelativeTime(item.timestamp)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-[#141413] leading-snug">{item.summary}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
