
"use client"

import { useState } from "react"
import { useAuth } from "@clerk/nextjs"
import { useRouter } from "next/navigation"
import {
  ArrowLeft,
  CheckCircle2,
  FileText,
  Loader2,
  UploadCloud,
  XCircle,
} from "lucide-react"

import { DashboardSidebar } from "@/components/dashboard/dashboard-sidebar"
import { DashboardHeader } from "@/components/dashboard/dashboard-header"
import { uploadDocument } from "@/lib/chat-api"

export default function ReportsPage() {
  const { getToken } = useAuth()
  const router = useRouter()

  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)

  function handleFileChange(selectedFile: File | null) {
    setError(null)
    setSuccess(false)

    if (!selectedFile) {
      setFile(null)
      return
    }

    if (
      selectedFile.type !== "application/pdf" &&
      !selectedFile.name.toLowerCase().endsWith(".pdf")
    ) {
      setFile(null)
      setError("Only PDF files are supported.")
      return
    }

    setFile(selectedFile)
  }

  async function handleUpload() {
    if (!file || uploading) return

    setUploading(true)
    setError(null)
    setSuccess(false)

    try {
      await uploadDocument(getToken, file)
      setSuccess(true)
      setFile(null)
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Upload failed. Please try again."
      )
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="flex min-h-screen bg-muted/30 text-foreground">
      <div className="hidden md:flex md:w-64 md:flex-col md:shrink-0">
        <DashboardSidebar />
      </div>

      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-foreground/20"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
          <div className="relative flex w-64 flex-1 flex-col bg-card">
            <DashboardSidebar />
          </div>
        </div>
      )}

      <div className="flex flex-1 flex-col overflow-hidden">
        <DashboardHeader
          onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
        />

        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 sm:py-8">
          <div className="mx-auto flex max-w-4xl flex-col gap-6">
            <button
              type="button"
              onClick={() => router.push("/dashboard")}
              className="flex w-fit items-center gap-2 text-sm text-muted-foreground hover:text-foreground"
            >
              <ArrowLeft className="size-4" />
              Back to Dashboard
            </button>

            <section className="rounded-lg border border-border/70 bg-card p-6 shadow-xs sm:p-8">
              <div className="mb-6">
                <h1 className="text-2xl font-semibold tracking-tight">
                  Upload Financial Report
                </h1>
                <p className="mt-2 text-sm text-muted-foreground">
                  Upload a company's financial report to extract financial
                  information and perform evidence-based analysis.
                </p>
              </div>

              <label
                htmlFor="report-file"
                className="flex min-h-56 cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed border-border bg-muted/20 p-6 text-center transition-colors hover:border-primary/50 hover:bg-muted/40"
              >
                <UploadCloud className="mb-3 size-10 text-muted-foreground" />

                <span className="text-sm font-semibold">
                  Select a PDF report
                </span>

                <span className="mt-1 text-xs text-muted-foreground">
                  Only PDF documents are supported
                </span>

                <input
                  id="report-file"
                  type="file"
                  accept=".pdf,application/pdf"
                  className="sr-only"
                  disabled={uploading}
                  onChange={(event) =>
                    handleFileChange(event.target.files?.[0] ?? null)
                  }
                />
              </label>

              {file && (
                <div className="mt-4 flex items-center justify-between gap-3 rounded-md border border-border p-4">
                  <div className="flex min-w-0 items-center gap-3">
                    <FileText className="size-8 shrink-0 text-muted-foreground" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">
                        {file.name}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {(file.size / (1024 * 1024)).toFixed(2)} MB
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    disabled={uploading}
                    onClick={() => setFile(null)}
                    aria-label="Remove selected file"
                    className="text-muted-foreground hover:text-foreground disabled:opacity-50"
                  >
                    <XCircle className="size-5" />
                  </button>
                </div>
              )}

              {error && (
                <div className="mt-4 flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                  <XCircle className="mt-0.5 size-4 shrink-0" />
                  {error}
                </div>
              )}

              {success && (
                <div className="mt-4 flex items-start gap-2 rounded-md border border-emerald-600/30 bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300">
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0" />
                  Report uploaded successfully. Background processing has
                  started. Check the dashboard for its processing status.
                </div>
              )}

              <div className="mt-6 flex flex-wrap gap-3">
                <button
                  type="button"
                  disabled={!file || uploading}
                  onClick={() => void handleUpload()}
                  className="inline-flex items-center justify-center gap-2 rounded-md bg-foreground px-5 py-2.5 text-sm font-semibold text-background transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {uploading ? (
                    <>
                      <Loader2 className="size-4 animate-spin" />
                      Uploading...
                    </>
                  ) : (
                    <>
                      <UploadCloud className="size-4" />
                      Upload Report
                    </>
                  )}
                </button>

                {success && (
                  <button
                    type="button"
                    onClick={() => router.push("/dashboard")}
                    className="rounded-md border border-border px-5 py-2.5 text-sm font-medium hover:bg-muted"
                  >
                    View Dashboard
                  </button>
                )}
              </div>
            </section>
          </div>
        </main>
      </div>
    </div>
  )
}
