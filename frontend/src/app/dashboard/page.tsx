
"use client"

import React, { useCallback, useEffect, useState } from "react"
import { UploadCloud, Sparkles, RefreshCw } from "lucide-react"
import { useAuth } from "@clerk/nextjs"
import { useRouter } from "next/navigation"

import { DashboardSidebar } from "@/components/dashboard/dashboard-sidebar"
import { DashboardHeader } from "@/components/dashboard/dashboard-header"
import { MetricCard } from "@/components/dashboard/metric-card"
import { RecentReports } from "@/components/dashboard/recent-reports"
import { FinancialInsights } from "@/components/dashboard/financial-insights"

import { getDocuments, type Document } from "@/lib/chat-api"

export default function DashboardPage() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [documents, setDocuments] = useState<Document[]>([])
  const [documentsLoading, setDocumentsLoading] = useState(true)
  const [documentsError, setDocumentsError] = useState<string | null>(null)

  const { getToken } = useAuth()
  const router = useRouter()

  const fetchDocuments = useCallback(
    () => getDocuments(getToken),
    [getToken]
  )

  // Initial document fetch
  useEffect(() => {
    let cancelled = false

    async function loadDocuments() {
      try {
        const result = await fetchDocuments()

        if (!cancelled) {
          setDocuments(result)
          setDocumentsError(null)
        }
      } catch (error) {
        if (!cancelled) {
          setDocumentsError(
            error instanceof Error ? error.message : "Failed to load reports."
          )
        }
      } finally {
        if (!cancelled) {
          setDocumentsLoading(false)
        }
      }
    }

    void loadDocuments()

    return () => {
      cancelled = true
    }
  }, [fetchDocuments])

  // Manual refresh
  const handleRefresh = async () => {
    setDocumentsLoading(true)
    setDocumentsError(null)

    try {
      const result = await fetchDocuments()
      setDocuments(result)
    } catch (error) {
      setDocumentsError(
        error instanceof Error ? error.message : "Failed to load reports."
      )
    } finally {
      setDocumentsLoading(false)
    }
  }

  const processedReports = documents.filter(
    (document) => document.status.toLowerCase() === "processed"
  ).length

  const uniqueCompanies = new Set(
    documents
      .map((document) => document.company_name?.trim().toLowerCase())
      .filter((name): name is string => Boolean(name))
  ).size

  const processedDocuments = documents.filter(
    (document) => document.status.toLowerCase() === "processed"
  )

  return (
    <div className="flex min-h-screen bg-muted/30 text-foreground">
      {/* Desktop Sidebar */}
      <div className="hidden md:flex md:w-64 md:flex-col md:shrink-0">
        <DashboardSidebar />
      </div>

      {/* Mobile Sidebar Overlay */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 z-0 bg-foreground/20 backdrop-blur-xs transition-opacity"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 flex w-64 max-w-xs flex-1 flex-col bg-card">
            <DashboardSidebar onNavigate={() => setSidebarOpen(false)} />
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <DashboardHeader
          onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
        />

        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 sm:py-8">
          <div className="mx-auto flex max-w-7xl flex-col gap-6">
            {/* Overview Banner */}
            <div className="flex flex-col gap-4 rounded-lg border border-border/70 bg-card p-6 shadow-xs sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
                    Financial Research Workspace
                  </h1>

                  <span className="hidden items-center gap-1 rounded-sm border border-emerald-600/20 bg-emerald-50 px-2 py-0.5 text-[0.625rem] font-semibold uppercase tracking-wider text-emerald-800 sm:inline-flex dark:border-emerald-500/30 dark:bg-emerald-950/40 dark:text-emerald-400">
                    <Sparkles className="size-2.5" />
                    Report-Grounded Research
                  </span>
                </div>

                <p className="mt-1 text-xs text-muted-foreground sm:text-sm">
                  Analyze financial disclosures, compare company fundamentals,
                  and ask questions using evidence from your uploaded reports.
                </p>
              </div>

              {/* Actions */}
              <div className="flex shrink-0 items-center gap-2.5">
                <button
                  type="button"
                  aria-label="Refresh workspace"
                  onClick={() => void handleRefresh()}
                  disabled={documentsLoading}
                  className="inline-flex size-9 items-center justify-center rounded-md border border-border/70 bg-muted/20 text-muted-foreground transition-colors hover:bg-muted/50 hover:text-foreground disabled:opacity-50"
                >
                  <RefreshCw
                    className={`size-3.5 ${
                      documentsLoading ? "animate-spin" : ""
                    }`}
                  />
                </button>

                <button
                  type="button"
                  onClick={() => router.push("/dashboard/reports")}
                  className="inline-flex items-center gap-2 rounded-md bg-foreground px-4 py-2 text-xs font-semibold uppercase tracking-wider text-background shadow-xs transition-opacity hover:opacity-90"
                >
                  <UploadCloud className="size-3.5" />
                  <span>Upload Report</span>
                </button>
              </div>
            </div>

            {/* Dynamic Metrics */}
            <section
              aria-label="Key Performance Indicators"
              className="grid grid-cols-1 gap-4 sm:grid-cols-3"
            >
              <MetricCard
                title="Reports Uploaded"
                value={documentsLoading ? "..." : String(documents.length)}
                contextLabel="Reports uploaded to your research workspace"
                iconName="reports"
              />

              <MetricCard
                title="Reports Processed"
                value={documentsLoading ? "..." : String(processedReports)}
                contextLabel="Reports successfully processed"
                iconName="companies"
              />

              <MetricCard
                title="Companies Covered"
                value={documentsLoading ? "..." : String(uniqueCompanies)}
                contextLabel="Unique company names identified in uploaded reports"
                iconName="insights"
              />
            </section>

            {/* Recent Reports */}
            <section aria-label="Recent Reports">
              <RecentReports
                documents={documents}
                loading={documentsLoading}
                error={documentsError}
                onSelectDocument={(documentId) =>
                  router.push(
                    `/dashboard/chat?documentId=${encodeURIComponent(documentId)}`
                  )
                }
              />
            </section>

            {/* Financial Insights */}
            <section aria-label="Financial Insights">
              <FinancialInsights documents={processedDocuments} />
            </section>
          </div>
        </main>
      </div>
    </div>
  )
}
