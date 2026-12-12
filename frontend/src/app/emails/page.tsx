"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Mail,
  Upload,
  Plus,
  CheckCircle2,
  XCircle,
  RotateCcw,
  AlertTriangle,
  MessageSquare,
  FileText,
  Sparkles,
  ExternalLink,
  Save,
  Webhook,
  Copy,
} from "lucide-react";
import { OfflineError, apiClient } from "@/lib/api";
import { DEMO_EMAILS } from "@/lib/mock-data";
import type { CitationItem, EmailRecordItem, EmailStats } from "@/lib/types";
import {
  Badge,
  Button,
  ConfirmDialog,
  Dialog,
  EmptyState,
  ErrorBanner,
  Input,
  useToast,
} from "@/components/ui";
import { cn, formatRelativeTime } from "@/lib/utils";

const intakeSchema = z.object({
  senderName: z.string().min(2, "Sender name is required"),
  senderEmail: z.string().email("Valid email address required"),
  subject: z.string().min(4, "Subject is required"),
  rawBody: z.string().min(15, "Email body must be at least 15 characters"),
});

type IntakeFormValues = z.infer<typeof intakeSchema>;

const EMPTY_STATS: EmailStats = {
  totalProcessed: 0,
  pendingReview: 0,
  approvedCount: 0,
  rejectedCount: 0,
  escalatedCount: 0,
  consecutiveApprovals: 0,
  consecutiveThreshold: 5,
};

export default function EmailAssistantPage() {
  const { toast } = useToast();
  const emailsQuery = useQuery({
    queryKey: ["emails-list"],
    queryFn: () => apiClient.getEmails(),
  });

  const isOffline = emailsQuery.data?.isOffline ?? false;

  const [emails, setEmails] = React.useState<EmailRecordItem[]>([]);
  const [stats, setStats] = React.useState<EmailStats>(EMPTY_STATS);
  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  const [busyAction, setBusyAction] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!emailsQuery.data) return;
    const { items, stats: fetchedStats } = emailsQuery.data.data;
    setEmails(items);
    setStats(fetchedStats);
    setSelectedId((prev) =>
      prev && items.some((i) => i.id === prev) ? prev : items[0]?.id ?? null
    );
  }, [emailsQuery.data]);

  const selectedEmail = emails.find((e) => e.id === selectedId) ?? null;

  const [draftSubject, setDraftSubject] = React.useState("");
  const [draftBody, setDraftBody] = React.useState("");
  const [intakeOpen, setIntakeOpen] = React.useState(false);
  const [confirmAction, setConfirmAction] = React.useState<"reject" | "escalate" | null>(null);
  const [escalateReason, setEscalateReason] = React.useState("Requires specialist review");
  const [feedbackOpen, setFeedbackOpen] = React.useState(false);
  const [feedbackText, setFeedbackText] = React.useState("");
  const [feedbackRating, setFeedbackRating] = React.useState(5);
  const [webhookOpen, setWebhookOpen] = React.useState(false);
  const [previewCitation, setPreviewCitation] = React.useState<CitationItem | null>(null);

  React.useEffect(() => {
    if (selectedEmail) {
      setDraftSubject(selectedEmail.draftSubject);
      setDraftBody(selectedEmail.draftBody);
      setPreviewCitation(selectedEmail.citations[0] ?? null);
    } else {
      setDraftSubject("");
      setDraftBody("");
      setPreviewCitation(null);
    }
  }, [selectedEmail]);

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    formState: { errors },
  } = useForm<IntakeFormValues>({
    resolver: zodResolver(intakeSchema),
  });

  const handleLoadSample = () => {
    setValue("senderName", "Hannah Abbott");
    setValue("senderEmail", "habbott@apexretail.com");
    setValue("subject", "Urgent: Production P1 latency & Tier 1 SLA verification");
    setValue(
      "rawBody",
      "Hi Elena,\n\nOur security & ops team noticed elevated latency during bulk PDF ingestion. Can you verify our Tier 1 Enterprise SLA response commitment and confirm the recommended HNSW parameters for 384-dim embeddings?\n\nThanks,\nHannah"
    );
  };

  const refreshQueue = async () => {
    await emailsQuery.refetch();
  };

  const handleEmlUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusyAction("upload");
    try {
      const created = await apiClient.analyzeEmailFile(file);
      setEmails((prev) => [created, ...prev.filter((i) => i.id !== created.id)]);
      setSelectedId(created.id);
      await refreshQueue();
      toast({
        title: "Email analyzed",
        description: `Classified ${file.name} as ${created.category}.`,
        variant: "success",
      });
    } catch (err) {
      if (err instanceof OfflineError) {
        const text = await file.text();
        const created: EmailRecordItem = {
          id: `eml-${Date.now()}`,
          senderName: "Uploaded Sender",
          senderEmail: "client@enterprise.com",
          subject: file.name,
          receivedAt: new Date().toISOString(),
          rawBody: text || `Imported email artifact: ${file.name}`,
          category: "Project requests",
          urgency: "Medium",
          sentiment: "Neutral",
          risk: "Low",
          confidence: 0.89,
          providerUsed: "Triage Engine (offline)",
          draftStatus: "AI-Generated Draft",
          draftSubject: `Re: ${file.name}`,
          draftBody:
            "Hi,\n\nThank you for reaching out. Our team has reviewed your request against our Knowledge Brain [1].\n\nBest regards,\nElena Vance",
          citations: [DEMO_EMAILS[0].citations[0]],
        };
        setEmails((prev) => [created, ...prev]);
        setSelectedId(created.id);
      } else {
        toast({
          title: "Email upload failed",
          description: err instanceof Error ? err.message : "Invalid file",
          variant: "error",
        });
      }
    } finally {
      setBusyAction(null);
      e.target.value = "";
    }
  };

  const onIntakeSubmit = async (values: IntakeFormValues) => {
    setBusyAction("analyze");
    try {
      const created = await apiClient.analyzeEmailJson({
        sender_name: values.senderName,
        sender_email: values.senderEmail,
        subject: values.subject,
        raw_body: values.rawBody,
      });
      setEmails((prev) => [created, ...prev.filter((i) => i.id !== created.id)]);
      setSelectedId(created.id);
      await refreshQueue();
      setIntakeOpen(false);
      reset();
      toast({
        title: "Email triaged & drafted",
        description: `Classified as ${created.category}.`,
        variant: "success",
      });
    } catch (err) {
      if (err instanceof OfflineError) {
        const created: EmailRecordItem = {
          id: `eml-${Date.now()}`,
          senderName: values.senderName,
          senderEmail: values.senderEmail,
          subject: values.subject,
          receivedAt: new Date().toISOString(),
          rawBody: values.rawBody,
          category: "Project requests",
          urgency: "Medium",
          sentiment: "Neutral",
          risk: "Low",
          confidence: 0.9,
          providerUsed: "Triage Engine (offline)",
          draftStatus: "AI-Generated Draft",
          draftSubject: `Re: ${values.subject}`,
          draftBody: `Hi ${values.senderName.split(" ")[0]},\n\nThank you for your note. We are reviewing your inquiry against our Knowledge Brain.\n\nBest regards,\nElena Vance`,
          citations: [DEMO_EMAILS[1].citations[0]],
        };
        setEmails((prev) => [created, ...prev]);
        setSelectedId(created.id);
        setIntakeOpen(false);
        reset();
      } else {
        toast({
          title: "Analysis failed",
          description: err instanceof Error ? err.message : "Request error",
          variant: "error",
        });
      }
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveDraft = async () => {
    if (!selectedEmail) return;
    setBusyAction("save");
    try {
      if (!isOffline) {
        await apiClient.saveEmailDraft(selectedEmail.id, draftSubject, draftBody);
        await refreshQueue();
      } else {
        setEmails((prev) =>
          prev.map((item) =>
            item.id === selectedEmail.id ? { ...item, draftSubject, draftBody } : item
          )
        );
      }
      toast({ title: "Draft saved", variant: "success" });
    } catch (err) {
      toast({
        title: "Save failed",
        description: err instanceof Error ? err.message : "Error saving draft",
        variant: "error",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleApprove = async () => {
    if (!selectedEmail) return;
    setBusyAction("approve");
    try {
      if (!isOffline) {
        if (
          draftSubject !== selectedEmail.draftSubject ||
          draftBody !== selectedEmail.draftBody
        ) {
          await apiClient.saveEmailDraft(selectedEmail.id, draftSubject, draftBody);
        }
        const res = await apiClient.approveEmailDraft(selectedEmail.id, selectedEmail.draftId);
        await refreshQueue();
        toast({
          title: "Draft approved (Human-Approved)",
          description: `${res.category}: ${res.consecutive_approval_count}/${res.consecutive_threshold} consecutive approvals. External auto-send remains disabled.`,
          variant: "success",
        });
      } else {
        setEmails((prev) =>
          prev.map((item) =>
            item.id === selectedEmail.id
              ? { ...item, draftStatus: "Human-Approved", draftSubject, draftBody }
              : item
          )
        );
        toast({ title: "Draft approved (Offline Preview)", variant: "success" });
      }
    } catch (err) {
      toast({
        title: "Approval failed",
        description: err instanceof Error ? err.message : "Error approving draft",
        variant: "error",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRegenerate = async () => {
    if (!selectedEmail) return;
    setBusyAction("regenerate");
    try {
      if (!isOffline) {
        const body = await apiClient.regenerateEmailDraft(selectedEmail.id);
        setDraftBody(body);
        await refreshQueue();
      } else {
        const refreshed = `${draftBody}\n\n[Refined draft]: Verified against Knowledge Brain citations.`;
        setDraftBody(refreshed);
      }
      toast({
        title: "Draft regenerated",
        description: "Status set to AI-Generated Draft for human review.",
        variant: "info",
      });
    } catch (err) {
      toast({
        title: "Regenerate failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleConfirmRejectOrEscalate = async () => {
    if (!selectedEmail || !confirmAction) return;
    setBusyAction(confirmAction);
    try {
      if (!isOffline) {
        if (confirmAction === "reject") {
          await apiClient.rejectEmailDraft(selectedEmail.id, selectedEmail.draftId);
        } else {
          await apiClient.escalateEmail(selectedEmail.id, escalateReason, "high");
        }
        await refreshQueue();
      } else {
        setEmails((prev) =>
          prev.map((item) =>
            item.id === selectedEmail.id
              ? {
                  ...item,
                  draftStatus: confirmAction === "reject" ? "Rejected" : "Escalated",
                }
              : item
          )
        );
      }
      toast({
        title: confirmAction === "reject" ? "Draft rejected" : "Thread escalated",
        variant: "warning",
      });
    } catch (err) {
      toast({
        title: "Action failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setBusyAction(null);
      setConfirmAction(null);
    }
  };

  const handleSaveFeedback = async () => {
    if (!selectedEmail || !feedbackText.trim()) return;
    setBusyAction("feedback");
    try {
      if (!isOffline) {
        await apiClient.submitEmailFeedback(
          selectedEmail.id,
          feedbackRating,
          feedbackText.trim(),
          selectedEmail.draftId
        );
      }
      setEmails((prev) =>
        prev.map((item) =>
          item.id === selectedEmail.id ? { ...item, feedbackNotes: feedbackText.trim() } : item
        )
      );
      setFeedbackText("");
      setFeedbackOpen(false);
      toast({ title: "Feedback logged", variant: "success" });
    } catch (err) {
      toast({
        title: "Feedback failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setBusyAction(null);
    }
  };

  const selectedCategoryStreak =
    selectedEmail && stats.categoryBreakdown
      ? stats.categoryBreakdown[selectedEmail.category]
      : undefined;

  return (
    <div className="mx-auto max-w-7xl space-y-4">
      {isOffline && (
        <ErrorBanner
          variant="warning"
          title="Offline Preview Mode — Backend unreachable"
          description={`Displaying sample client emails until ${apiClient.baseUrl} is running.`}
        />
      )}

      {/* Top Governance & Approval Stats Bar */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3">
          <p className="text-[11px] text-[#64748B]">Processed</p>
          <p className="mt-1 text-lg font-semibold text-[#0F172A] tabular-nums">
            {stats.totalProcessed}
          </p>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3">
          <p className="text-[11px] text-[#64748B]">Pending review</p>
          <p className="mt-1 text-lg font-semibold text-[#D97706] tabular-nums">
            {stats.pendingReview}
          </p>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3">
          <p className="text-[11px] text-[#64748B]">Human-approved</p>
          <p className="mt-1 text-lg font-semibold text-[#16A34A] tabular-nums">
            {stats.approvedCount}
          </p>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3">
          <p className="text-[11px] text-[#64748B]">Escalated</p>
          <p className="mt-1 text-lg font-semibold text-[#DC2626] tabular-nums">
            {stats.escalatedCount}
          </p>
        </div>
        <div className="col-span-2 lg:col-span-1 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3">
          <p className="text-[11px] text-[#64748B]">
            {selectedCategoryStreak
              ? `Streak (${selectedEmail?.category})`
              : "Approval streak"}
          </p>
          <div className="mt-1 flex items-center justify-between gap-2">
            <span className="font-mono text-sm font-semibold text-[#0F172A] tabular-nums">
              {selectedCategoryStreak
                ? `${selectedCategoryStreak.consecutiveApprovals} / ${selectedCategoryStreak.threshold}`
                : `${stats.consecutiveApprovals} / ${stats.consecutiveThreshold}`}
            </span>
            <Badge variant="neutral">No auto-send</Badge>
          </div>
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Queue Column */}
        <div className="lg:col-span-4 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] flex flex-col overflow-hidden">
          <div className="flex items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
            <div className="flex items-center gap-2">
              <Mail className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
              <h2 className="text-sm font-semibold text-[#0F172A]">Client queue</h2>
            </div>
            <div className="flex items-center gap-1.5">
              <Button variant="outline" size="xs" onClick={() => setWebhookOpen(true)} title="Inbound webhook setup">
                <Webhook className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Webhook</span>
              </Button>
              <label className="inline-flex h-7 items-center gap-1 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 text-xs font-medium text-[#0F172A] hover:bg-[#F1F5F9] cursor-pointer">
                <Upload className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
                <span>.eml/.txt</span>
                <input
                  type="file"
                  accept=".eml,.txt"
                  className="hidden"
                  onChange={(e) => void handleEmlUpload(e)}
                />
              </label>
              <Button variant="primary" size="xs" onClick={() => setIntakeOpen(true)}>
                <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Intake</span>
              </Button>
            </div>
          </div>

          {emails.length === 0 ? (
            <div className="p-4">
              <EmptyState
                icon={<Mail className="h-5 w-5" strokeWidth={1.5} />}
                title="No emails in queue"
                description="Submit a client email via Intake or upload a .eml/.txt file to run classification and grounded drafting."
                action={
                  <Button variant="primary" size="xs" onClick={() => setIntakeOpen(true)}>
                    Analyze first email
                  </Button>
                }
              />
            </div>
          ) : (
            <div className="divide-y divide-[#E2E8F0] max-h-[640px] overflow-y-auto">
              {emails.map((email) => {
                const active = email.id === selectedEmail?.id;
                return (
                  <button
                    key={email.id}
                    type="button"
                    onClick={() => setSelectedId(email.id)}
                    className={cn(
                      "w-full px-4 py-3 text-left transition-colors cursor-pointer",
                      active
                        ? "bg-[#EFF6FF]/70 border-l-2 border-l-[#2563EB]"
                        : "hover:bg-[#F8FAFC]"
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-semibold text-[#0F172A]">
                        {email.senderName}
                      </span>
                      <span className="font-mono text-[10px] text-[#64748B] shrink-0">
                        {formatRelativeTime(email.receivedAt)}
                      </span>
                    </div>
                    <p className="mt-1 truncate text-xs font-medium text-[#0F172A]">
                      {email.subject}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <Badge
                        variant={
                          email.draftStatus === "Human-Approved"
                            ? "success"
                            : email.draftStatus === "Escalated" ||
                                email.draftStatus === "Rejected"
                              ? "error"
                              : "warning"
                        }
                      >
                        {email.draftStatus}
                      </Badge>
                      <Badge variant="neutral">{email.category}</Badge>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Detail & Draft Editor Column */}
        <div className="lg:col-span-8 space-y-4">
          {!selectedEmail ? (
            <EmptyState
              icon={<Sparkles className="h-5 w-5" strokeWidth={1.5} />}
              title="Select or analyze an email"
              description="Triage classifications, supporting Knowledge Brain citations, and human-approved response drafts appear here."
            />
          ) : (
            <>
              <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-[15px] font-semibold text-[#0F172A]">
                      {selectedEmail.subject}
                    </h2>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      From{" "}
                      <span className="font-medium text-[#0F172A]">
                        {selectedEmail.senderName}
                      </span>{" "}
                      &lt;{selectedEmail.senderEmail}&gt;
                    </p>
                  </div>

                  <Badge
                    variant={
                      selectedEmail.draftStatus === "Human-Approved"
                        ? "success"
                        : selectedEmail.draftStatus === "Escalated" ||
                            selectedEmail.draftStatus === "Rejected"
                          ? "error"
                          : "warning"
                    }
                  >
                    {selectedEmail.draftStatus}
                  </Badge>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Badge variant="primary">Category: {selectedEmail.category}</Badge>
                  <Badge
                    variant={
                      selectedEmail.urgency === "High" || selectedEmail.urgency === "Critical"
                        ? "error"
                        : selectedEmail.urgency === "Medium"
                          ? "warning"
                          : "neutral"
                    }
                  >
                    Urgency: {selectedEmail.urgency}
                  </Badge>
                  <Badge variant="neutral">Sentiment: {selectedEmail.sentiment}</Badge>
                  <Badge
                    variant={
                      selectedEmail.risk === "Elevated"
                        ? "error"
                        : selectedEmail.risk === "Moderate"
                          ? "warning"
                          : "success"
                    }
                  >
                    Risk: {selectedEmail.risk}
                  </Badge>
                  <span className="ml-auto font-mono text-[11px] text-[#64748B] tabular-nums">
                    Confidence {(selectedEmail.confidence * 100).toFixed(0)}%
                  </span>
                </div>

                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs text-[#1E293B] whitespace-pre-wrap leading-relaxed">
                  {selectedEmail.rawBody}
                </div>
              </div>

              <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
                    <h3 className="text-sm font-semibold text-[#0F172A]">Response draft</h3>
                    <Badge
                      variant={
                        selectedEmail.draftStatus === "Human-Approved" ? "success" : "warning"
                      }
                    >
                      {selectedEmail.draftStatus}
                    </Badge>
                  </div>
                  <span className="text-[11px] text-[#64748B]">
                    Human approval required · external auto-send disabled
                  </span>
                </div>

                {selectedEmail.validationWarnings && selectedEmail.validationWarnings.length > 0 && (
                  <ErrorBanner
                    variant="warning"
                    title="Draft validation warnings"
                    description={selectedEmail.validationWarnings.join(" · ")}
                  />
                )}

                <Input
                  label="Draft subject"
                  value={draftSubject}
                  onChange={(e) => setDraftSubject(e.target.value)}
                />

                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#0F172A]">Draft body</label>
                  <textarea
                    rows={8}
                    value={draftBody}
                    onChange={(e) => setDraftBody(e.target.value)}
                    className="w-full rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3 text-[13px] text-[#0F172A] leading-relaxed focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/15"
                  />
                </div>

                {/* Supporting Citations */}
                <div className="space-y-2">
                  <p className="text-xs font-medium text-[#0F172A]">
                    Supporting Knowledge Brain citations
                  </p>
                  {selectedEmail.citations.length === 0 ? (
                    <p className="text-xs text-[#64748B]">
                      No Knowledge Brain citations attached to this draft.
                    </p>
                  ) : (
                    <>
                      <div className="flex flex-wrap gap-2">
                        {selectedEmail.citations.map((cit) => (
                          <button
                            key={cit.chunkId}
                            type="button"
                            onClick={() => setPreviewCitation(cit)}
                            className={cn(
                              "inline-flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs cursor-pointer transition-colors",
                              previewCitation?.chunkId === cit.chunkId
                                ? "border-[#2563EB] bg-[#EFF6FF] text-[#1D4ED8]"
                                : "border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A] hover:border-[#2563EB]/60"
                            )}
                          >
                            <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-[#2563EB] font-mono text-[10px] text-white">
                              {cit.index}
                            </span>
                            <FileText className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
                            <span className="max-w-[200px] truncate">{cit.sourceTitle}</span>
                            <span className="font-mono text-[10px] text-[#64748B]">
                              p.{cit.pageNumber}
                            </span>
                          </button>
                        ))}
                      </div>

                      {previewCitation && (
                        <div className="rounded-md border border-[#FDE68A] bg-[#FFFBEB]/60 p-3 text-xs text-[#0F172A]">
                          <div className="flex items-center justify-between gap-2 mb-1">
                            <span className="font-medium">
                              Citation [{previewCitation.index}] — {previewCitation.sourceTitle}{" "}
                              (Page {previewCitation.pageNumber})
                            </span>
                            <div className="flex items-center gap-3">
                              {previewCitation.sourceUrl && (
                                <a
                                  href={previewCitation.sourceUrl}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2563EB] hover:text-[#1D4ED8]"
                                >
                                  <span>Official Article</span>
                                  <ExternalLink className="h-3 w-3" strokeWidth={1.5} />
                                </a>
                              )}
                              <Link
                                href="/knowledge"
                                className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2563EB] hover:text-[#1D4ED8]"
                              >
                                <span>Open Knowledge Brain</span>
                                <ExternalLink className="h-3 w-3" strokeWidth={1.5} />
                              </Link>
                            </div>
                          </div>
                          <p className="text-[#475569] leading-relaxed">
                            &ldquo;{previewCitation.excerpt}&rdquo;
                          </p>
                        </div>
                      )}
                    </>
                  )}
                </div>

                {selectedEmail.feedbackNotes && (
                  <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs text-[#475569]">
                    <span className="font-medium text-[#0F172A]">Consultant feedback: </span>
                    {selectedEmail.feedbackNotes}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      variant="primary"
                      size="sm"
                      loading={busyAction === "approve"}
                      onClick={() => void handleApprove()}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                      <span>Approve</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      loading={busyAction === "save"}
                      onClick={() => void handleSaveDraft()}
                    >
                      <Save className="h-3.5 w-3.5" strokeWidth={1.5} />
                      <span>Save edits</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      loading={busyAction === "regenerate"}
                      onClick={() => void handleRegenerate()}
                    >
                      <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
                      <span>Regenerate</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setFeedbackOpen(true)}
                    >
                      <MessageSquare className="h-3.5 w-3.5" strokeWidth={1.5} />
                      <span>Feedback</span>
                    </Button>
                  </div>

                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setConfirmAction("escalate")}
                    >
                      <AlertTriangle className="h-3.5 w-3.5 text-[#D97706]" strokeWidth={1.5} />
                      <span>Escalate</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setConfirmAction("reject")}
                    >
                      <XCircle className="h-3.5 w-3.5 text-[#DC2626]" strokeWidth={1.5} />
                      <span>Reject</span>
                    </Button>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Intake Dialog */}
      <Dialog
        open={intakeOpen}
        onOpenChange={setIntakeOpen}
        title="New client email intake"
        description="Submit a client email for intent triage, risk classification, and grounded draft generation."
        maxWidthClass="max-w-lg"
      >
        <form onSubmit={handleSubmit(onIntakeSubmit)} className="space-y-3.5">
          <div className="flex justify-end">
            <Button type="button" variant="secondary" size="xs" onClick={handleLoadSample}>
              Load sample email
            </Button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Sender name"
              error={errors.senderName?.message}
              {...register("senderName")}
            />
            <Input
              label="Sender email"
              type="email"
              error={errors.senderEmail?.message}
              {...register("senderEmail")}
            />
          </div>
          <Input label="Subject" error={errors.subject?.message} {...register("subject")} />
          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#0F172A]">Email body</label>
            <textarea
              rows={5}
              className="w-full rounded-md border border-[#E2E8F0] p-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
              {...register("rawBody")}
            />
            {errors.rawBody && (
              <p className="text-xs text-[#DC2626]">{errors.rawBody.message}</p>
            )}
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-[#E2E8F0]">
            <Button variant="outline" size="sm" onClick={() => setIntakeOpen(false)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={busyAction === "analyze"}
            >
              Classify & draft reply
            </Button>
          </div>
        </form>
      </Dialog>

      {/* Reject ConfirmDialog */}
      <ConfirmDialog
        open={confirmAction === "reject"}
        onOpenChange={(open) => {
          if (!open) setConfirmAction(null);
        }}
        title="Reject AI-generated draft?"
        description="Rejecting resets the consecutive approval streak for this category and marks the draft rejected."
        confirmLabel="Reject draft"
        destructive
        loading={busyAction === "reject"}
        onConfirm={() => void handleConfirmRejectOrEscalate()}
      />

      {/* Escalation Dialog */}
      <Dialog
        open={confirmAction === "escalate"}
        onOpenChange={(open) => {
          if (!open) setConfirmAction(null);
        }}
        title="Escalate email thread"
        description="Creates an Escalation record for Principal Architect or Security Lead review."
        maxWidthClass="max-w-md"
      >
        <div className="space-y-3">
          <Input
            label="Escalation reason"
            value={escalateReason}
            onChange={(e) => setEscalateReason(e.target.value)}
            placeholder="Describe why specialist review is required..."
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setConfirmAction(null)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={busyAction === "escalate"}
              disabled={!escalateReason.trim()}
              onClick={() => void handleConfirmRejectOrEscalate()}
            >
              Escalate thread
            </Button>
          </div>
        </div>
      </Dialog>

      {/* Feedback Dialog */}
      <Dialog
        open={feedbackOpen}
        onOpenChange={setFeedbackOpen}
        title="Record draft feedback"
        description="Notes and rating are persisted to email feedback telemetry."
        maxWidthClass="max-w-md"
      >
        <div className="space-y-3">
          <Input
            label="Rating (1 to 5)"
            type="number"
            min={1}
            max={5}
            value={feedbackRating}
            onChange={(e) => setFeedbackRating(Number(e.target.value) || 5)}
          />
          <textarea
            rows={4}
            value={feedbackText}
            onChange={(e) => setFeedbackText(e.target.value)}
            placeholder="e.g. Tone was accurate; clarify backup retention window."
            className="w-full rounded-md border border-[#E2E8F0] p-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setFeedbackOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={busyAction === "feedback"}
              onClick={() => void handleSaveFeedback()}
            >
              Save feedback
            </Button>
          </div>
        </div>
      </Dialog>

      {/* Automated Inbound Email Webhook Dialog */}
      <Dialog
        open={webhookOpen}
        onOpenChange={setWebhookOpen}
        title="Automated Inbound Email Webhook"
        description="Connect Postmark Inbound, SendGrid Inbound Parse, or any webhook to route client emails straight into this queue. Human approval is always required before sending."
        maxWidthClass="max-w-lg"
      >
        <div className="space-y-4 text-xs text-[#0F172A]">
          <div>
            <p className="font-medium text-[#64748B] mb-1">Webhook Endpoint URL</p>
            <div className="flex items-center gap-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 font-mono text-[11px]">
              <span className="truncate flex-1">{`${apiClient.baseUrl}/emails/webhooks/inbound`}</span>
              <Button
                type="button"
                variant="outline"
                size="xs"
                onClick={() => {
                  void navigator.clipboard.writeText(`${apiClient.baseUrl}/emails/webhooks/inbound`);
                  toast({ title: "Webhook URL copied", variant: "success" });
                }}
              >
                <Copy className="h-3 w-3" />
                <span>Copy</span>
              </Button>
            </div>
          </div>
          <div className="space-y-1.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3">
            <p className="font-semibold text-[#0F172A]">Supported Providers &amp; Workspace Routing</p>
            <ul className="list-disc pl-4 space-y-1 text-[#64748B]">
              <li>
                <strong>Postmark:</strong> Point Inbound Webhook URL to <code className="font-mono text-[#0F172A]">?provider=postmark</code> (JSON).
              </li>
              <li>
                <strong>SendGrid Inbound Parse:</strong> Point Parse Webhook URL directly (multipart form).
              </li>
              <li>
                <strong>Workspace Routing:</strong> Append <code className="font-mono text-[#0F172A]">?workspace=&lt;slug&gt;</code> or route to a workspace&apos;s dedicated inbound email address.
              </li>
              <li>
                <strong>Security:</strong> Send <code className="font-mono text-[#0F172A]">X-Webhook-Token: &lt;INBOUND_EMAIL_WEBHOOK_SECRET&gt;</code> in production.
              </li>
            </ul>
          </div>
          <div className="flex justify-end">
            <Button variant="primary" size="sm" onClick={() => setWebhookOpen(false)}>
              Done
            </Button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
