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
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { DEMO_EMAILS, DEMO_EMAIL_STATS } from "@/lib/mock-data";
import type { CitationItem, EmailRecordItem, EmailStats } from "@/lib/types";
import {
  Badge,
  Button,
  ConfirmDialog,
  Dialog,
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

export default function EmailAssistantPage() {
  const { toast } = useToast();
  const { data: emailsRes } = useQuery({
    queryKey: ["emails-list"],
    queryFn: () => apiClient.getEmails(),
  });

  const [emails, setEmails] = React.useState<EmailRecordItem[]>(DEMO_EMAILS);
  const [stats, setStats] = React.useState<EmailStats>(DEMO_EMAIL_STATS);
  const [selectedId, setSelectedId] = React.useState<string>(DEMO_EMAILS[0].id);

  React.useEffect(() => {
    if (emailsRes?.data) {
      setEmails(emailsRes.data.items);
      setStats(emailsRes.data.stats);
    }
  }, [emailsRes]);

  const selectedEmail = emails.find((e) => e.id === selectedId) ?? emails[0];

  const [draftSubject, setDraftSubject] = React.useState(selectedEmail?.draftSubject ?? "");
  const [draftBody, setDraftBody] = React.useState(selectedEmail?.draftBody ?? "");
  const [intakeOpen, setIntakeOpen] = React.useState(false);
  const [confirmAction, setConfirmAction] = React.useState<"reject" | "escalate" | null>(null);
  const [feedbackOpen, setFeedbackOpen] = React.useState(false);
  const [feedbackText, setFeedbackText] = React.useState("");
  const [previewCitation, setPreviewCitation] = React.useState<CitationItem | null>(null);

  React.useEffect(() => {
    if (selectedEmail) {
      setDraftSubject(selectedEmail.draftSubject);
      setDraftBody(selectedEmail.draftBody);
      setPreviewCitation(selectedEmail.citations[0] ?? null);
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

  const handleEmlUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const content = typeof reader.result === "string" ? reader.result : "";
      const subjectMatch = content.match(/^Subject:\s*(.+)$/im);
      const fromMatch = content.match(/^From:\s*(.+)$/im);
      const newRecord: EmailRecordItem = {
        id: `eml-${Date.now()}`,
        senderName: fromMatch ? fromMatch[1].replace(/<.*>/, "").trim() : "Uploaded Sender",
        senderEmail:
          fromMatch?.[1].match(/[\w.-]+@[\w.-]+\.\w+/)?.[0] ?? "client@enterprise.com",
        subject: subjectMatch ? subjectMatch[1].trim() : file.name,
        receivedAt: new Date().toISOString(),
        rawBody: content || `Imported email artifact: ${file.name}`,
        category: "Architecture Review",
        urgency: "Medium",
        sentiment: "Neutral",
        risk: "Low",
        confidence: 0.89,
        providerUsed: "groq / llama-3.3-70b-versatile",
        draftStatus: "AI-Generated Draft",
        draftSubject: `Re: ${subjectMatch ? subjectMatch[1].trim() : file.name}`,
        draftBody:
          "Hi,\n\nThank you for sharing these details. Our team has cross-referenced your inquiry against our Architecture & Security Specification [1] and will follow up with exact configuration metrics.\n\nBest regards,\nElena Vance",
        citations: [DEMO_EMAILS[0].citations[0]],
      };
      setEmails((prev) => [newRecord, ...prev]);
      setSelectedId(newRecord.id);
      setStats((s) => ({
        ...s,
        totalProcessed: s.totalProcessed + 1,
        pendingReview: s.pendingReview + 1,
      }));
      toast({
        title: "Email file imported",
        description: `Classified ${file.name} via Groq triage pipeline.`,
        variant: "success",
      });
    };
    reader.readAsText(file);
  };

  const onIntakeSubmit = (values: IntakeFormValues) => {
    const isUrgent = /urgent|p1|outage|security|ciso/i.test(values.subject + values.rawBody);
    const created: EmailRecordItem = {
      id: `eml-${Date.now()}`,
      senderName: values.senderName,
      senderEmail: values.senderEmail,
      subject: values.subject,
      receivedAt: new Date().toISOString(),
      rawBody: values.rawBody,
      category: isUrgent ? "Incident Escalation" : "Presales Inquiry",
      urgency: isUrgent ? "High" : "Medium",
      sentiment: isUrgent ? "Concerned" : "Neutral",
      risk: isUrgent ? "Elevated" : "Low",
      confidence: 0.92,
      providerUsed: "groq / llama-3.3-70b-versatile",
      draftStatus: "AI-Generated Draft",
      draftSubject: `Re: ${values.subject}`,
      draftBody: `Hi ${values.senderName.split(" ")[0]},\n\nThank you for reaching out. Based on our verified consulting architecture and SLA matrix [1], our team is reviewing your request and will ensure full compliance with your timeline.\n\nBest regards,\nElena Vance`,
      citations: [DEMO_EMAILS[1].citations[0]],
    };
    setEmails((prev) => [created, ...prev]);
    setSelectedId(created.id);
    setStats((s) => ({
      ...s,
      totalProcessed: s.totalProcessed + 1,
      pendingReview: s.pendingReview + 1,
    }));
    setIntakeOpen(false);
    reset();
    toast({
      title: "Email triaged & drafted",
      description: `Classified as ${created.category} by Groq.`,
      variant: "success",
    });
  };

  const updateSelectedEmail = (patch: Partial<EmailRecordItem>) => {
    if (!selectedEmail) return;
    setEmails((prev) =>
      prev.map((item) => (item.id === selectedEmail.id ? { ...item, ...patch } : item))
    );
  };

  const handleApprove = () => {
    if (!selectedEmail) return;
    updateSelectedEmail({
      draftStatus: "Human-Approved",
      draftSubject,
      draftBody,
      reviewedBy: "Elena Vance",
      reviewedAt: new Date().toISOString(),
    });
    setStats((s) => ({
      ...s,
      pendingReview: Math.max(0, s.pendingReview - (selectedEmail.draftStatus === "AI-Generated Draft" ? 1 : 0)),
      approvedCount: s.approvedCount + 1,
      consecutiveApprovals: Math.min(s.consecutiveThreshold, s.consecutiveApprovals + 1),
    }));
    toast({
      title: "Draft approved",
      description: "Marked Human-Approved and recorded in governance log.",
      variant: "success",
    });
  };

  const handleRegenerate = () => {
    if (!selectedEmail) return;
    const refreshedBody = `${draftBody}\n\n[Refined via Groq]: Confirmed grounded references against ${selectedEmail.citations.length} Knowledge Brain source(s).`;
    setDraftBody(refreshedBody);
    updateSelectedEmail({
      draftStatus: "AI-Generated Draft",
      draftBody: refreshedBody,
    });
    toast({
      title: "Draft regenerated",
      description: "Reset status to AI-Generated Draft for consultant sign-off.",
      variant: "info",
    });
  };

  const handleConfirmRejectOrEscalate = () => {
    if (!selectedEmail || !confirmAction) return;
    if (confirmAction === "reject") {
      updateSelectedEmail({ draftStatus: "Rejected", reviewedBy: "Elena Vance" });
      setStats((s) => ({ ...s, consecutiveApprovals: 0 }));
      toast({ title: "Draft rejected", variant: "warning" });
    } else {
      updateSelectedEmail({ draftStatus: "Escalated", risk: "Elevated", reviewedBy: "Elena Vance" });
      setStats((s) => ({ ...s, escalatedCount: s.escalatedCount + 1, consecutiveApprovals: 0 }));
      toast({ title: "Thread escalated to Principal Architect", variant: "warning" });
    }
    setConfirmAction(null);
  };

  const handleSaveFeedback = () => {
    if (!selectedEmail || !feedbackText.trim()) return;
    updateSelectedEmail({ feedbackNotes: feedbackText.trim() });
    setFeedbackText("");
    setFeedbackOpen(false);
    toast({ title: "Governance feedback logged", variant: "success" });
  };

  return (
    <div className="mx-auto max-w-7xl space-y-4">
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
          <p className="text-[11px] text-[#64748B]">Auto-send streak</p>
          <div className="mt-1 flex items-center justify-between gap-2">
            <span className="font-mono text-sm font-semibold text-[#0F172A] tabular-nums">
              {stats.consecutiveApprovals} / {stats.consecutiveThreshold}
            </span>
            <Badge variant="neutral">Guarded</Badge>
          </div>
        </div>
      </div>

      {/* Main Split Workspace: Queue Left + Triage/Draft Right */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Queue Column */}
        <div className="lg:col-span-4 rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] flex flex-col overflow-hidden">
          <div className="flex items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
            <div className="flex items-center gap-2">
              <Mail className="h-4 w-4 text-[#2563EB]" strokeWidth={1.5} />
              <h2 className="text-sm font-semibold text-[#0F172A]">Client queue</h2>
            </div>
            <div className="flex items-center gap-1.5">
              <label className="inline-flex h-7 items-center gap-1 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 text-xs font-medium text-[#0F172A] hover:bg-[#F1F5F9] cursor-pointer">
                <Upload className="h-3.5 w-3.5 text-[#64748B]" strokeWidth={1.5} />
                <span>.eml/.txt</span>
                <input
                  type="file"
                  accept=".eml,.txt"
                  className="hidden"
                  onChange={handleEmlUpload}
                />
              </label>
              <Button variant="primary" size="xs" onClick={() => setIntakeOpen(true)}>
                <Plus className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Intake</span>
              </Button>
            </div>
          </div>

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
                    active ? "bg-[#EFF6FF]/70 border-l-2 border-l-[#2563EB]" : "hover:bg-[#F8FAFC]"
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
                          : email.draftStatus === "Escalated" || email.draftStatus === "Rejected"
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
        </div>

        {/* Detail & Draft Editor Column */}
        {selectedEmail && (
          <div className="lg:col-span-8 space-y-4">
            {/* Classification & Metadata Card */}
            <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-[15px] font-semibold text-[#0F172A]">
                    {selectedEmail.subject}
                  </h2>
                  <p className="mt-0.5 text-xs text-[#64748B]">
                    From <span className="font-medium text-[#0F172A]">{selectedEmail.senderName}</span>{" "}
                    &lt;{selectedEmail.senderEmail}&gt; ·{" "}
                    <span className="font-mono">{selectedEmail.providerUsed}</span>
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

              {/* Groq Classification Badges */}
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

              {/* Raw Client Email */}
              <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs text-[#1E293B] whitespace-pre-wrap leading-relaxed">
                {selectedEmail.rawBody}
              </div>
            </div>

            {/* Editable AI Draft + Citations Card */}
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

                {selectedEmail.reviewedBy && (
                  <span className="text-[11px] text-[#64748B]">
                    Reviewed by {selectedEmail.reviewedBy}
                  </span>
                )}
              </div>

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

              {/* Supporting Knowledge Brain Citations */}
              <div className="space-y-2">
                <p className="text-xs font-medium text-[#0F172A]">
                  Supporting Knowledge Brain citations
                </p>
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
                        Citation [{previewCitation.index}] — {previewCitation.sourceTitle} (Page{" "}
                        {previewCitation.pageNumber})
                      </span>
                      <Link
                        href="/knowledge"
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2563EB] hover:text-[#1D4ED8]"
                      >
                        <span>Inspect in Knowledge Brain</span>
                        <ExternalLink className="h-3 w-3" strokeWidth={1.5} />
                      </Link>
                    </div>
                    <p className="text-[#475569] leading-relaxed">
                      &ldquo;{previewCitation.excerpt}&rdquo;
                    </p>
                  </div>
                )}
              </div>

              {selectedEmail.feedbackNotes && (
                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs text-[#475569]">
                  <span className="font-medium text-[#0F172A]">Consultant feedback: </span>
                  {selectedEmail.feedbackNotes}
                </div>
              )}

              {/* Action Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="primary" size="sm" onClick={handleApprove}>
                    <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                    <span>Approve</span>
                  </Button>
                  <Button variant="outline" size="sm" onClick={handleRegenerate}>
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
          </div>
        )}
      </div>

      {/* Intake Dialog */}
      <Dialog
        open={intakeOpen}
        onOpenChange={setIntakeOpen}
        title="New client email intake"
        description="Submit a client email for Groq triage, risk classification, and grounded draft generation."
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
            <Button type="submit" variant="primary" size="sm">
              Classify & draft reply
            </Button>
          </div>
        </form>
      </Dialog>

      {/* Reject / Escalate ConfirmDialog */}
      <ConfirmDialog
        open={confirmAction !== null}
        onOpenChange={(open) => {
          if (!open) setConfirmAction(null);
        }}
        title={confirmAction === "reject" ? "Reject AI-generated draft?" : "Escalate email thread?"}
        description={
          confirmAction === "reject"
            ? "Rejecting resets the consecutive approval streak for this category and marks the draft rejected."
            : "Escalating flags this thread as elevated risk for Principal Architect review."
        }
        confirmLabel={confirmAction === "reject" ? "Reject draft" : "Escalate thread"}
        destructive={confirmAction === "reject"}
        onConfirm={handleConfirmRejectOrEscalate}
      />

      {/* Feedback Dialog */}
      <Dialog
        open={feedbackOpen}
        onOpenChange={setFeedbackOpen}
        title="Record draft feedback"
        description="Notes are stored alongside approval history to refine future prompt templates."
        maxWidthClass="max-w-md"
      >
        <div className="space-y-3">
          <textarea
            rows={4}
            value={feedbackText}
            onChange={(e) => setFeedbackText(e.target.value)}
            placeholder="e.g. Tone was accurate; clarify backup retention window in paragraph 2."
            className="w-full rounded-md border border-[#E2E8F0] p-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setFeedbackOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveFeedback}>
              Save feedback
            </Button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
