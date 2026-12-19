"use client"

import { CheckCircle2, Loader2, AlertCircle } from "lucide-react"
import type { Document } from "@/lib/chat-api"

interface RecentReportsProps {
  documents: Document[]
  loading: boolean
  error: string | null
  onSelectDocument: (documentId: string) => void
  onUploadClick?: () => void
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value))
}

function StatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase()

  if (normalized === "processed") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-emerald-600/20 bg-emerald-50 px-2 py-0.5 text-[0.6875rem] font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-950/40 dark:text-emerald-400">
        <CheckCircle2 className="size-3" />
        Processed
      </span>
    )
  }

  if (normalized === "failed") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-rose-500/20 bg-rose-50 px-2 py-0.5 text-[0.6875rem] font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-950/40 dark:text-rose-400">
        <AlertCircle className="size-3" />
        Failed
      </span>
    )
  }

  return (
    <span className="inline-flex items-center gap-1 rounded border border-amber-500/20 bg-amber-50 px-2 py-0.5 text-[0.6875rem] font-medium text-amber-700 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-400">
      <Loader2 className="size-3 animate-spin" />
      {status}
    </span>
  )
}

export function RecentReports({
  documents,
  loading,
  error,
  onSelectDocument,
  onUploadClick,
}: RecentReportsProps) {
  return (
    <div className="rounded-md border border-border bg-card">
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <h2 className="text-sm font-semibold tracking-tight text-foreground">
          Reports
        </h2>
        <span className="text-xs tabular-nums text-muted-foreground">
          {documents.length}
        </span>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-8 text-xs text-muted-foreground">
          <Loader2 className="size-3.5 animate-spin" />
          Loading reports...
        </div>
      ) : error ? (
        <p className="py-8 text-center text-xs text-rose-600 dark:text-rose-400">
          {error}
        </p>
      ) : documents.length === 0 ? (
        <div className="flex flex-col items-center justify-center gap-3 py-8 text-center">
          <p className="text-xs text-muted-foreground">No reports uploaded.</p>
          {onUploadClick && (
            <button
              type="button"
              onClick={onUploadClick}
              className="rounded-md bg-foreground px-3 py-1.5 text-xs font-medium text-background hover:opacity-90"
            >
              Upload Report
            </button>
          )}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-border bg-muted/20 text-[0.6875rem] font-medium uppercase tracking-wider text-muted-foreground">
                <th className="py-2 pl-4 pr-3">Company / File</th>
                <th className="px-3 py-2">Period</th>
                <th className="px-3 py-2">Status</th>
                <th className="py-2 pl-3 pr-4 text-right">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60 text-foreground">
              {documents.map((document) => (
                <tr
                  key={document.id}
                  className="cursor-pointer transition-colors hover:bg-muted/30"
                  onClick={() => onSelectDocument(document.id)}
                >
                  <td className="py-2.5 pl-4 pr-3">
                    <div className="min-w-0">
                      <div className="truncate font-medium">
                        {document.company_name || document.filename}
                      </div>
                      {document.company_name && (
                        <div className="truncate text-[0.6875rem] text-muted-foreground">
                          {document.filename}
                        </div>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[0.6875rem] tabular-nums text-muted-foreground">
                    {document.report_period || "—"}
                  </td>
                  <td className="px-3 py-2.5">
                    <StatusBadge status={document.status} />
                  </td>
                  <td className="py-2.5 pl-3 pr-4 text-right tabular-nums text-muted-foreground">
                    {formatDate(document.updated_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
