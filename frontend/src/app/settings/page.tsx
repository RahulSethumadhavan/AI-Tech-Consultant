"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, CheckCircle2, AlertTriangle, Save, Database } from "lucide-react";
import { OfflineError, apiClient } from "@/lib/api";
import { DEMO_HEALTH, DEMO_SETTINGS } from "@/lib/mock-data";
import type { ProviderStatus, WorkspaceSettings } from "@/lib/types";
import { Badge, Button, ErrorBanner, Input, Select, useToast } from "@/components/ui";

export default function SettingsPage() {
  const { toast } = useToast();

  const providersQuery = useQuery({
    queryKey: ["settings-providers"],
    queryFn: () => apiClient.getProviderSettings(),
  });

  const isOffline = providersQuery.data?.isOffline ?? false;

  const [providers, setProviders] = React.useState<ProviderStatus[]>(DEMO_HEALTH.providers);
  const [checking, setChecking] = React.useState(false);
  const [reindexing, setReindexing] = React.useState(false);

  const [settings, setSettings] = React.useState<WorkspaceSettings>(DEMO_SETTINGS);
  const [domainsInput, setDomainsInput] = React.useState(
    DEMO_SETTINGS.crawlAllowedDomains.join(", ")
  );

  React.useEffect(() => {
    if (providersQuery.data?.data) {
      setProviders(providersQuery.data.data.providers);
      setSettings((prev) => ({
        ...prev,
        embeddingModel:
          providersQuery.data.data.embeddingModel ===
          "sentence-transformers/all-MiniLM-L6-v2"
            ? "sentence-transformers/all-MiniLM-L6-v2"
            : "BAAI/bge-small-en-v1.5",
        embeddingDimension: providersQuery.data.data.embeddingDimension || 384,
      }));
    }
  }, [providersQuery.data]);

  const handleCheckProviders = async () => {
    setChecking(true);
    try {
      const res = await apiClient.checkProviders();
      setProviders(res.data);
      toast({
        title: "Provider health checked",
        description: res.isOffline
          ? "Offline preview mode (backend unreachable)."
          : "Live advisory and triage engines probed.",
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Connectivity probe failed",
        description: err instanceof Error ? err.message : "Error",
        variant: "error",
      });
    } finally {
      setChecking(false);
    }
  };

  const handleReindex = async () => {
    setReindexing(true);
    try {
      const res = await apiClient.reindexKnowledge({
        modelName: settings.embeddingModel,
        force: true,
      });
      toast({
        title: "Knowledge Brain re-indexed",
        description: `Re-embedded ${res.reindexedChunks}/${res.totalInspected} chunks (${res.model}, ${res.dimension} dims).`,
        variant: "success",
      });
    } catch (err) {
      if (err instanceof OfflineError) {
        toast({
          title: "Offline Preview Mode",
          description: "Start the backend to trigger POST /api/v1/knowledge/reindex.",
          variant: "warning",
        });
      } else {
        toast({
          title: "Re-index failed",
          description: err instanceof Error ? err.message : "Authentication or DB error",
          variant: "error",
        });
      }
    } finally {
      setReindexing(false);
    }
  };

  const handleSaveSettings = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedDomains = domainsInput
      .split(",")
      .map((d) => d.trim())
      .filter(Boolean);
    setSettings((prev) => ({ ...prev, crawlAllowedDomains: cleanedDomains }));
    toast({
      title: "Preferences updated",
      description: `Selected ${settings.embeddingModel}. Use "Re-index chunks" to apply embedding changes to stored vectors.`,
      variant: "success",
    });
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      {isOffline && (
        <ErrorBanner
          variant="warning"
          title="Offline Preview Mode — Backend unreachable"
          description={`Displaying local provider defaults until ${apiClient.baseUrl} is running.`}
        />
      )}

      {/* Provider Health Section */}
      <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Advisory &amp; triage engine health
            </h2>
            <p className="text-xs text-[#64748B]">
              Primary reasoning handles Knowledge Brain synthesis, vision, and scope modeling; triage engine handles email classification and drafting.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            loading={checking}
            onClick={() => void handleCheckProviders()}
          >
            <RefreshCw className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Test connectivity</span>
          </Button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {providers.map((p) => (
            <div
              key={p.provider}
              className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  {p.healthy ? (
                    <CheckCircle2 className="h-4 w-4 text-[#16A34A]" strokeWidth={1.5} />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-[#D97706]" strokeWidth={1.5} />
                  )}
                  <span className="text-sm font-semibold text-[#0F172A]">{p.label}</span>
                </div>
                <Badge variant={p.healthy ? "success" : "warning"}>
                  {p.healthy ? "Healthy" : p.configured ? "Degraded" : "Not configured"}
                </Badge>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs pt-1">
                <div>
                  <span className="text-[#64748B]">Capability</span>
                  <p className="font-mono text-[#0F172A] mt-0.5">{p.model}</p>
                </div>
                <div>
                  <span className="text-[#64748B]">Latency</span>
                  <p className="font-mono text-[#0F172A] mt-0.5 tabular-nums">
                    {p.latencyMs ? `${p.latencyMs} ms` : "—"}
                  </p>
                </div>
              </div>
              {p.errorMessage && (
                <p className="text-[11px] text-[#D97706]">{p.errorMessage}</p>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Embedding & Crawl Configuration Form */}
      <form
        onSubmit={handleSaveSettings}
        className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-5 space-y-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Local embeddings & scheduled crawl
            </h2>
            <p className="text-xs text-[#64748B]">
              Sentence-transformers execute locally inside the backend so client files stay private.
            </p>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            loading={reindexing}
            onClick={() => void handleReindex()}
          >
            <Database className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Re-index chunks</span>
          </Button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Select
            label="Local embedding model"
            value={settings.embeddingModel}
            onChange={(e) =>
              setSettings((s) => ({
                ...s,
                embeddingModel: e.target.value as WorkspaceSettings["embeddingModel"],
              }))
            }
            options={[
              {
                label: "BAAI/bge-small-en-v1.5 (384-dim, Recommended)",
                value: "BAAI/bge-small-en-v1.5",
              },
              {
                label: "sentence-transformers/all-MiniLM-L6-v2 (384-dim)",
                value: "sentence-transformers/all-MiniLM-L6-v2",
              },
            ]}
          />

          <Input
            label="Scheduled crawl cron (UTC)"
            value={settings.crawlScheduleCron}
            onChange={(e) => setSettings((s) => ({ ...s, crawlScheduleCron: e.target.value }))}
            hint="Default: 0 4 * * * (daily at 04:00 UTC via GitHub Actions)"
          />

          <Input
            label="Chunk size (tokens)"
            type="number"
            value={settings.chunkSizeTokens}
            onChange={(e) =>
              setSettings((s) => ({ ...s, chunkSizeTokens: Number(e.target.value) || 450 }))
            }
          />

          <Input
            label="Chunk overlap (tokens)"
            type="number"
            value={settings.chunkOverlapTokens}
            onChange={(e) =>
              setSettings((s) => ({ ...s, chunkOverlapTokens: Number(e.target.value) || 60 }))
            }
          />
        </div>

        <Input
          label="SSRF crawl domain allowlist (comma-separated)"
          value={domainsInput}
          onChange={(e) => setDomainsInput(e.target.value)}
        />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-[#E2E8F0]">
          <Input
            label="Email consecutive approval threshold"
            type="number"
            value={settings.emailAutoDraftThreshold}
            onChange={(e) =>
              setSettings((s) => ({
                ...s,
                emailAutoDraftThreshold: Number(e.target.value) || 5,
              }))
            }
            hint="Unedited approvals required per category before autonomous eligibility."
          />

          <div className="flex items-center justify-between rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2.5">
            <div>
              <p className="text-xs font-medium text-[#0F172A]">Strict citation mode</p>
              <p className="text-[11px] text-[#64748B]">
                Reject claims lacking source_id + page_number provenance
              </p>
            </div>
            <input
              type="checkbox"
              checked={settings.strictCitationMode}
              onChange={(e) =>
                setSettings((s) => ({ ...s, strictCitationMode: e.target.checked }))
              }
              className="h-4 w-4 accent-[#2563EB] cursor-pointer"
            />
          </div>
        </div>

        <div className="flex justify-end pt-2 border-t border-[#E2E8F0]">
          <Button type="submit" variant="primary" size="sm">
            <Save className="h-3.5 w-3.5" strokeWidth={1.5} />
            <span>Save preferences</span>
          </Button>
        </div>
      </form>
    </div>
  );
}
