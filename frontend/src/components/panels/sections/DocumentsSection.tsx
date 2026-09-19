"use client";

import * as React from "react";
import { FileText } from "lucide-react";
import type { Document } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLines } from "@/components/ui/Skeleton";

interface DocumentsSectionProps {
  documents: Document[];
  loading: boolean;
}

function formatSize(bytes: number | null): string {
  if (bytes == null) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function DocumentsSection({ documents, loading }: DocumentsSectionProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Documents</CardTitle>
      </CardHeader>
      <CardContent>
        {loading ? (
          <SkeletonLines count={2} />
        ) : documents.length === 0 ? (
          <EmptyState
            title="No documents"
            description="No documents attached to this parcel."
            icon={<FileText className="h-4 w-4" />}
          />
        ) : (
          <ul className="space-y-1.5">
            {documents.map((d) => (
              <li
                key={d.id}
                className="flex items-start justify-between gap-2 rounded-md border border-slate-100 bg-slate-50/50 px-2.5 py-1.5"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <FileText className="h-3 w-3 text-slate-400" />
                    <span className="truncate text-xs font-medium text-slate-900">
                      {d.document_type}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-slate-500">
                    {d.file_ref}
                  </div>
                  <div className="mt-0.5 text-[10px] text-slate-400">
                    {formatSize(d.file_size)}
                    {d.mime_type ? ` · ${d.mime_type}` : ""}
                    {d.uploaded_at
                      ? ` · ${new Date(d.uploaded_at).toLocaleDateString()}`
                      : ""}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
