
"use client"

import { Clock, CheckCircle2, Loader2, AlertCircle, FileText } from "lucide-react"
import type { Document } from "@/lib/chat-api"

interface RecentReportsProps {
  documents: Document[]
  loading: boolean
  error: string | null
  onSelectDocument: (documentId: string) => void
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
      <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-600/20 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-950/40 dark:text-emerald-400">
        <CheckCircle2 className="size-3" />
        Processed
      </span>
    )
  }

  if (normalized === "failed") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-red-500/20 bg-red-50 px-2.5 py-0.5 text-xs font-medium text-red-800 dark:border-red-500/30 dark:bg-red-950/40 dark:text-red-400">
        <AlertCircle className="size-3" />
        Failed
      </span>
    )
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/20 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-400">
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
}: RecentReportsProps) {
  return (
    <div className="rounded-lg border border-border/70 bg-card p-6 shadow-xs">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold tracking-tight text-foreground">
            Recent Reports
          </h2>
          <p className="text-xs text-muted-foreground">
            Reports uploaded for financial research.
          </p>
        </div>
        <span className="text-xs font-medium text-muted-foreground">
          {documents.length} records
        </span>
      </div>

      {loading ? (
        <p className="py-8 text-center text-sm text-muted-foreground">
          Loading reports...
        </p>
      ) : error ? (
        <p className="py-8 text-center text-sm text-destructive">{error}</p>
      ) : documents.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">
          No reports uploaded yet.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-border/60 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                <th className="pb-3 pl-1">Company / Report</th>
                <th className="px-4 pb-3">Reporting Period</th>
                <th className="px-4 pb-3">Status</th>
                <th className="pb-3 pr-1 text-right">Last Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/40 text-foreground">
              {documents.map((document) => (
                <tr
                  key={document.id}
                  className="cursor-pointer transition-colors hover:bg-muted/30"
                  onClick={() => onSelectDocument(document.id)}
                >
                  <td className="py-3.5 pl-1">
                    <div className="flex items-center gap-2.5">
                      <div className="flex size-7 shrink-0 items-center justify-center rounded-sm bg-muted/60 text-muted-foreground">
                        <FileText className="size-3.5" />
                      </div>
                      <div className="min-w-0">
                        <div className="truncate font-medium">
                          {document.company_name || document.filename}
                        </div>
                        <div className="truncate text-xs text-muted-foreground">
                          {document.filename}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3.5 font-mono text-xs">
                    {document.report_period || "Not specified"}
                  </td>
                  <td className="px-4 py-3.5">
                    <StatusBadge status={document.status} />
                  </td>
                  <td className="py-3.5 pr-1 text-right text-xs text-muted-foreground">
                    <span className="inline-flex items-center justify-end gap-1">
                      <Clock className="size-3" />
                      {formatDate(document.updated_at)}
                    </span>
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
