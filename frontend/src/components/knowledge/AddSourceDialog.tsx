"use client";

import * as React from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Upload, Globe, FolderPlus } from "lucide-react";
import { Button, Dialog, Input, Select, Tabs, useToast } from "@/components/ui";
import { apiClient, OfflineError } from "@/lib/api";
import type { CollectionItem, KnowledgeSource, SourceFileType } from "@/lib/types";

const urlSourceSchema = z.object({
  url: z.string().url("Enter a valid http:// or https:// URL"),
  title: z.string().optional(),
  collectionId: z.string().optional(),
  maxDepth: z.coerce.number().min(0).max(4),
  maxPages: z.coerce.number().min(1).max(100),
});

type UrlSourceValues = z.infer<typeof urlSourceSchema>;

export interface AddSourceDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  collections: CollectionItem[];
  onCreateCollection: (name: string) => Promise<CollectionItem | null>;
  onSourceAdded: (sources: KnowledgeSource | KnowledgeSource[]) => void;
}

export function AddSourceDialog({
  open,
  onOpenChange,
  collections,
  onCreateCollection,
  onSourceAdded,
}: AddSourceDialogProps) {
  const { toast } = useToast();
  const [mode, setMode] = React.useState<"file" | "url">("file");
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [selectedCollectionId, setSelectedCollectionId] = React.useState<string>("");
  const [fileTitle, setFileTitle] = React.useState("");
  const [fileError, setFileError] = React.useState<string | null>(null);
  const [submitting, setSubmitting] = React.useState(false);

  const [newCollectionName, setNewCollectionName] = React.useState("");
  const [creatingCol, setCreatingCol] = React.useState(false);

  React.useEffect(() => {
    if (!selectedCollectionId && collections.length > 0) {
      const def = collections.find((c) => c.isDefault) ?? collections[0];
      setSelectedCollectionId(def.id);
    }
  }, [collections, selectedCollectionId]);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<UrlSourceValues>({
    resolver: zodResolver(urlSourceSchema),
    defaultValues: {
      url: "https://docs.python.org/3/library/asyncio.html",
      title: "",
      collectionId: "",
      maxDepth: 1,
      maxPages: 10,
    },
  });

  const handleQuickCreateCollection = async () => {
    const trimmed = newCollectionName.trim();
    if (!trimmed) return;
    setCreatingCol(true);
    try {
      const created = await onCreateCollection(trimmed);
      if (created) {
        setSelectedCollectionId(created.id);
        setNewCollectionName("");
      }
    } finally {
      setCreatingCol(false);
    }
  };

  const handleFileUpload = async () => {
    if (!selectedFile) {
      setFileError("Select a PDF, DOCX, TXT, CSV, MD, or PNG/JPG file to index.");
      return;
    }

    setSubmitting(true);
    setFileError(null);
    try {
      const res = await apiClient.uploadSourceFile(
        selectedFile,
        selectedCollectionId || undefined,
        fileTitle.trim() || undefined
      );
      onSourceAdded(res.source);
      if (res.skippedDuplicate) {
        toast({
          title: "Duplicate checksum skipped",
          description: `${res.source.title} is already indexed.`,
          variant: "info",
        });
      }
      setSelectedFile(null);
      setFileTitle("");
      onOpenChange(false);
    } catch (err) {
      if (err instanceof OfflineError) {
        // Offline Preview fallback
        const ext = selectedFile.name.split(".").pop()?.toLowerCase() ?? "txt";
        const fileTypeMap: Record<string, SourceFileType> = {
          pdf: "pdf",
          docx: "docx",
          doc: "docx",
          csv: "csv",
          txt: "txt",
          md: "txt",
          png: "image",
          jpg: "image",
          jpeg: "image",
        };
        const fileType = fileTypeMap[ext] ?? "txt";
        const colName =
          collections.find((c) => c.id === selectedCollectionId)?.name || "Client Engagements";
        onSourceAdded({
          id: `src-${Date.now()}`,
          collectionId: selectedCollectionId || "col-default",
          title: fileTitle.trim() || selectedFile.name,
          fileType,
          status: "indexed",
          chunksCount: 12,
          pagesCount: 1,
          sizeLabel: `${Math.max(1, Math.round(selectedFile.size / 1024))} KB`,
          collectionName: colName,
          updatedAt: new Date().toISOString(),
          pages: [
            {
              pageNumber: 1,
              heading: selectedFile.name,
              content: `Offline preview file "${selectedFile.name}" (${selectedFile.size} bytes). Connect the FastAPI backend to execute real pypdf/python-docx extraction and BGE-small embedding.`,
            },
          ],
        });
        setSelectedFile(null);
        setFileTitle("");
        onOpenChange(false);
      } else {
        setFileError(err instanceof Error ? err.message : "Upload failed");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const onSubmitUrl = async (values: UrlSourceValues) => {
    setSubmitting(true);
    try {
      const res = await apiClient.ingestSourceUrl({
        source_url: values.url,
        title: values.title?.trim() || undefined,
        collection_id: selectedCollectionId || undefined,
        max_depth: values.maxDepth,
        max_pages: values.maxPages,
        include_sitemap: true,
      });
      if (res.sources.length > 0) {
        onSourceAdded(res.sources);
      }
      toast({
        title: "URL crawl completed",
        description: `Indexed ${res.sources.length} source(s) (${res.discoveredCount} discovered).`,
        variant: "success",
      });
      reset();
      onOpenChange(false);
    } catch (err) {
      if (err instanceof OfflineError) {
        const colName =
          collections.find((c) => c.id === selectedCollectionId)?.name || "Reference Architecture";
        onSourceAdded({
          id: `src-url-${Date.now()}`,
          collectionId: selectedCollectionId || "col-arch",
          title: values.title?.trim() || values.url,
          fileType: "url",
          status: "indexed",
          chunksCount: 8,
          pagesCount: 1,
          sizeLabel: "140 KB",
          collectionName: colName,
          sourceUrl: values.url,
          updatedAt: new Date().toISOString(),
          pages: [
            {
              pageNumber: 1,
              heading: values.title?.trim() || values.url,
              content: `Offline preview crawl target: ${values.url}. Connect backend to execute live SSRF-validated crawling and RRF indexing.`,
            },
          ],
        });
        reset();
        onOpenChange(false);
      } else {
        toast({
          title: "URL crawl failed",
          description: err instanceof Error ? err.message : "Request rejected",
          variant: "error",
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const collectionOptions =
    collections.length > 0
      ? collections.map((c) => ({ label: c.name, value: c.id }))
      : [{ label: "Default Collection", value: "" }];

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Add knowledge source"
      description="Upload client documents or crawl a verified HTTP/HTTPS documentation URL."
      maxWidthClass="max-w-lg"
    >
      <div className="space-y-4">
        <Tabs
          value={mode}
          onChange={(v) => setMode(v as "file" | "url")}
          tabs={[
            { id: "file", label: "File upload" },
            { id: "url", label: "Web URL crawl" },
          ]}
        />

        {/* Shared Collection Picker + Quick Create */}
        <div className="space-y-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
          <Select
            label="Target collection"
            value={selectedCollectionId}
            onChange={(e) => setSelectedCollectionId(e.target.value)}
            options={collectionOptions}
          />
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={newCollectionName}
              onChange={(e) => setNewCollectionName(e.target.value)}
              placeholder="New collection name..."
              className="h-7 flex-1 rounded border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 text-xs text-[#0F172A] placeholder:text-[#64748B] focus:border-[#2563EB] focus:outline-none"
            />
            <Button
              type="button"
              variant="outline"
              size="xs"
              loading={creatingCol}
              disabled={!newCollectionName.trim()}
              onClick={() => void handleQuickCreateCollection()}
            >
              <FolderPlus className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Create</span>
            </Button>
          </div>
        </div>

        {mode === "file" ? (
          <div className="space-y-3.5">
            <label className="flex flex-col items-center justify-center rounded-lg border border-dashed border-[#CBD5E1] bg-[#F8FAFC] px-4 py-6 text-center cursor-pointer hover:border-[#2563EB] transition-colors">
              <Upload className="h-5 w-5 text-[#64748B]" strokeWidth={1.5} />
              <span className="mt-2 text-xs font-medium text-[#0F172A]">
                {selectedFile ? selectedFile.name : "Choose PDF, DOCX, TXT, MD, CSV, or PNG/JPG"}
              </span>
              <span className="mt-0.5 text-[11px] text-[#64748B]">
                Max 25 MB · Processed locally into 384-dim embeddings
              </span>
              <input
                type="file"
                accept=".pdf,.docx,.doc,.txt,.md,.csv,.png,.jpg,.jpeg"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  setSelectedFile(file);
                  setFileError(null);
                }}
              />
            </label>
            <Input
              label="Custom title (optional)"
              value={fileTitle}
              onChange={(e) => setFileTitle(e.target.value)}
              placeholder="Leave blank to use filename"
            />
            {fileError && <p className="text-xs text-[#DC2626]">{fileError}</p>}

            <div className="flex justify-end gap-2 pt-2 border-t border-[#E2E8F0]">
              <Button variant="outline" size="sm" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                size="sm"
                loading={submitting}
                onClick={() => void handleFileUpload()}
              >
                Upload & index
              </Button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit(onSubmitUrl)} className="space-y-3.5">
            <Input
              label="Documentation URL"
              placeholder="https://docs.example.com/security"
              error={errors.url?.message}
              hint="SSRF protected: RFC1918 private networks, loopback, and metadata IPs are blocked."
              {...register("url")}
            />
            <Input
              label="Source title (optional)"
              placeholder="e.g. Cloud Security Reference"
              error={errors.title?.message}
              {...register("title")}
            />
            <div className="grid grid-cols-2 gap-3">
              <Input
                label="Max depth"
                type="number"
                error={errors.maxDepth?.message}
                {...register("maxDepth")}
              />
              <Input
                label="Max pages"
                type="number"
                error={errors.maxPages?.message}
                {...register("maxPages")}
              />
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-[#E2E8F0]">
              <Button variant="outline" size="sm" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" size="sm" loading={submitting}>
                <Globe className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Crawl & index</span>
              </Button>
            </div>
          </form>
        )}
      </div>
    </Dialog>
  );
}
