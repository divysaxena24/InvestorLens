
"use client"

import React, { useCallback, useEffect, useState } from "react"
import { UploadCloud, RefreshCw } from "lucide-react"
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
      <div className="hidden w-56 shrink-0 md:flex md:flex-col">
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
          title="Overview"
          onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
        />

        <main className="flex-1 overflow-y-auto px-4 py-4 sm:px-6 sm:py-5">
          <div className="mx-auto flex max-w-7xl flex-col gap-4">
            {/* Compact Top Action Bar */}
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-base font-semibold tracking-tight text-foreground">
                Workspace
              </h2>

              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  aria-label="Refresh workspace"
                  onClick={() => void handleRefresh()}
                  disabled={documentsLoading}
                  className="inline-flex size-8 items-center justify-center rounded-md border border-border bg-card text-muted-foreground transition-colors hover:bg-muted/50 hover:text-foreground disabled:opacity-50"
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
                  className="inline-flex h-8 items-center gap-1.5 rounded-md bg-foreground px-3 text-xs font-medium text-background transition-opacity hover:opacity-90"
                >
                  <UploadCloud className="size-3.5" />
                  <span>Upload Report</span>
                </button>
              </div>
            </div>

            {/* Dynamic Metrics */}
            <section
              aria-label="Key Performance Indicators"
              className="grid grid-cols-1 gap-3 sm:grid-cols-3"
            >
              <MetricCard
                title="Reports"
                value={documentsLoading ? "—" : documents.length}
                delta={
                  documentsLoading
                    ? undefined
                    : `${processedReports} processed`
                }
                deltaTone="positive"
              />

              <MetricCard
                title="Processed"
                value={documentsLoading ? "—" : processedReports}
                delta={
                  documentsLoading || documents.length === 0
                    ? undefined
                    : `${Math.round(
                        (processedReports / documents.length) * 100
                      )}% ready`
                }
              />

              <MetricCard
                title="Companies"
                value={documentsLoading ? "—" : uniqueCompanies}
                delta="Identified"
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
                onUploadClick={() => router.push("/dashboard/reports")}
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
