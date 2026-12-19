
"use client"

import { useCallback, useEffect, useState } from "react"
import { useAuth } from "@clerk/nextjs"
import {
  AlertCircle,
  ArrowLeftRight,
  Building2,
  Loader2,
  FileText,
  Calculator,
} from "lucide-react"

import { DashboardSidebar } from "@/components/dashboard/dashboard-sidebar"
import { DashboardHeader } from "@/components/dashboard/dashboard-header"
import { getDocuments, type Document } from "@/lib/chat-api"
import {
  compareCompanies,
  type CompanyComparisonResponse,
  type ComparisonMetric,
  type ComparisonValue,
} from "@/lib/comparison-api"

function getMetricTypeLabel(type: string) {
  switch (type) {
    case "ratio":
      return "Calculated Ratio"
    case "yoy_growth":
      return "Year-over-Year Growth"
    default:
      return "Reported Financial Metric"
  }
}

function getStatusStyle(status: string) {
  switch (status) {
    case "comparable":
    case "calculated":
    case "valid":
      return "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"

    case "incompatible_metadata":
    case "incomplete":
    case "manual_review_required":
    case "missing_value":
    case "missing_inputs":
    case "missing_metric":
    case "duplicate_records":
      return "bg-amber-500/10 text-amber-700 dark:text-amber-400"

    default:
      return "bg-muted text-muted-foreground"
  }
}

function formatStatus(status: string) {
  return status.replaceAll("_", " ")
}

export default function CompaniesPage() {
  const { getToken } = useAuth()

  const [documents, setDocuments] = useState<Document[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [result, setResult] = useState<CompanyComparisonResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [comparing, setComparing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadDocuments = useCallback(async () => {
    try {
      const data = await getDocuments(getToken)
      setDocuments(
        data.filter((doc) => doc.status.toLowerCase() === "processed")
      )
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load reports."
      )
    } finally {
      setLoading(false)
    }
  }, [getToken])

  useEffect(() => {
    void loadDocuments()
  }, [loadDocuments])

  function toggleDocument(id: string) {
    setSelected((current) => {
      if (current.includes(id)) {
        return current.filter((item) => item !== id)
      }

      if (current.length >= 4) return current

      return [...current, id]
    })

    setResult(null)
  }

  async function handleCompare() {
    if (selected.length < 2) return

    setComparing(true)
    setError(null)
    setResult(null)

    try {
      const data = await compareCompanies(getToken, selected)
      setResult(data)
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Comparison failed."
      )
    } finally {
      setComparing(false)
    }
  }

  function formatValue(
    value: number | null,
    currency: string | null,
    unit: string | null
  ) {
    if (value === null) return "Not available"

    const formatted = new Intl.NumberFormat("en-IN", {
      maximumFractionDigits: 2,
    }).format(value)

    return [currency, formatted, unit].filter(Boolean).join(" ")
  }

  function renderCalculationEvidence(item: ComparisonValue) {
    if (!item.calculation_inputs.length) return null

    return (
      <div className="mt-4 rounded-md border border-border/70 bg-muted/30 p-3">
        <div className="flex items-center gap-2 text-xs font-semibold">
          <Calculator className="size-3.5" />
          Calculation inputs
        </div>

        <div className="mt-3 flex flex-col gap-3">
          {item.calculation_inputs.map((input, index) => (
            <div
              key={`${input.metric_key}-${input.fiscal_period}-${index}`}
              className="flex flex-wrap items-start justify-between gap-2 text-xs"
            >
              <div>
                <p className="font-medium">
                  {input.metric_key.replaceAll("_", " ")}
                </p>
                <p className="mt-1 text-muted-foreground">
                  {input.fiscal_period || "Period unspecified"}
                  {input.reporting_basis &&
                    ` · ${input.reporting_basis}`}
                </p>
              </div>

              <div className="text-right">
                <p className="font-medium">
                  {formatValue(input.value, input.currency, input.unit)}
                </p>
                {input.source_pdf_page !== null && (
                  <p className="mt-1 text-muted-foreground">
                    PDF page {input.source_pdf_page}
                    {input.source_printed_page !== null &&
                      ` · Printed page ${input.source_printed_page}`}
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    )
  }

  function renderMetricCard(metric: ComparisonMetric) {
    return (
      <div
        key={`${metric.metric_key}-${metric.fiscal_period}-${metric.metric_type}`}
        className="overflow-hidden rounded-lg border border-border bg-card"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border p-4">
          <div>
            <h3 className="text-sm font-semibold">
              {metric.metric_label}
            </h3>
            <p className="mt-1 text-xs text-muted-foreground">
              {metric.fiscal_period || "Fiscal period not specified"}
              {" · "}
              {getMetricTypeLabel(metric.metric_type)}
            </p>
          </div>

          <span
            className={`rounded px-2 py-1 text-xs ${getStatusStyle(
              metric.compatibility_status
            )}`}
          >
            {formatStatus(metric.compatibility_status)}
          </span>
        </div>

        <div className="grid gap-px bg-border sm:grid-cols-2 lg:grid-cols-4">
          {metric.values.map((item) => (
            <div key={item.document_id} className="min-w-0 bg-card p-4">
              <p className="text-xs font-medium text-muted-foreground">
                {item.company_name}
              </p>

              <p className="mt-2 break-words text-lg font-semibold">
                {formatValue(item.value, item.currency, item.unit)}
              </p>

              <span
                className={`mt-2 inline-block rounded px-2 py-1 text-xs ${getStatusStyle(
                  item.status
                )}`}
              >
                {formatStatus(item.status)}
              </span>

              {item.reporting_basis && (
                <p className="mt-2 text-xs text-muted-foreground">
                  Basis: {item.reporting_basis}
                </p>
              )}

              {metric.metric_type === "reported" &&
                item.source_pdf_page !== null && (
                  <p className="mt-2 flex items-center gap-1 text-xs text-muted-foreground">
                    <FileText className="size-3" />
                    PDF page {item.source_pdf_page}
                    {item.source_printed_page !== null &&
                      ` · Printed page ${item.source_printed_page}`}
                  </p>
                )}

              {item.formula && (
                <div className="mt-3 rounded-md bg-muted/50 p-3">
                  <p className="text-xs font-medium text-muted-foreground">
                    Formula
                  </p>
                  <p className="mt-1 break-words font-mono text-xs">
                    {item.formula}
                  </p>
                </div>
              )}

              {metric.metric_type !== "reported" &&
                renderCalculationEvidence(item)}
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen bg-muted/30 text-foreground">
      <div className="hidden w-64 shrink-0 md:flex md:flex-col">
        <DashboardSidebar />
      </div>

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <DashboardHeader onToggleSidebar={() => {}} />

        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 sm:py-8">
          <div className="mx-auto flex max-w-7xl flex-col gap-6">
            <section className="rounded-lg border border-border/70 bg-card p-6">
              <div className="flex items-center gap-2">
                <Building2 className="size-5" />
                <h1 className="text-xl font-semibold">
                  Company Comparison
                </h1>
              </div>

              <p className="mt-2 text-sm text-muted-foreground">
                Compare financial fundamentals using only your uploaded
                reports. Select 2 to 4 processed reports.
              </p>

              <p className="mt-3 text-xs text-muted-foreground">
                Reported figures, calculated ratios and YoY growth are
                displayed separately. Incompatible or missing data is
                never estimated.
              </p>
            </section>

            <section className="rounded-lg border border-border/70 bg-card p-5">
              <h2 className="font-semibold">Select reports</h2>

              <p className="mt-1 text-xs text-muted-foreground">
                Maximum 4 reports. Only successfully processed reports
                are listed.
              </p>

              {loading ? (
                <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                  <Loader2 className="size-4 animate-spin" />
                  Loading reports...
                </div>
              ) : documents.length === 0 ? (
                <p className="py-8 text-sm text-muted-foreground">
                  No processed reports found. Upload and process reports
                  first.
                </p>
              ) : (
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {documents.map((doc) => (
                    <label
                      key={doc.id}
                      className="flex cursor-pointer items-start gap-3 rounded-md border border-border p-3 hover:bg-muted/40"
                    >
                      <input
                        type="checkbox"
                        checked={selected.includes(doc.id)}
                        onChange={() => toggleDocument(doc.id)}
                        disabled={
                          !selected.includes(doc.id) &&
                          selected.length >= 4
                        }
                        className="mt-1 size-4 accent-foreground"
                      />

                      <span className="min-w-0">
                        <span className="block text-sm font-medium">
                          {doc.company_name || "Company not identified"}
                        </span>

                        <span className="mt-1 block break-all text-xs text-muted-foreground">
                          {doc.filename}
                        </span>

                        <span className="mt-1 block text-xs text-muted-foreground">
                          {doc.report_period || "Report period not specified"}
                        </span>
                      </span>
                    </label>
                  ))}
                </div>
              )}

              <div className="mt-5 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => void handleCompare()}
                  disabled={selected.length < 2 || comparing}
                  className="inline-flex items-center gap-2 rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {comparing ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <ArrowLeftRight className="size-4" />
                  )}

                  Compare reports
                </button>

                <span className="text-xs text-muted-foreground">
                  {selected.length} of 4 selected
                </span>
              </div>
            </section>

            {error && (
              <div
                role="alert"
                className="flex gap-2 rounded-md border border-destructive/30 bg-destructive/5 p-4 text-sm"
              >
                <AlertCircle className="size-4 shrink-0" />
                {error}
              </div>
            )}

            {result && (
              <section className="flex flex-col gap-4">
                <div>
                  <h2 className="font-semibold">Comparison results</h2>
                  <p className="text-xs text-muted-foreground">
                    Values and source references are taken from the
                    selected reports.
                  </p>
                </div>

                {result.metrics.length === 0 ? (
                  <div className="rounded-lg border bg-card p-6 text-sm text-muted-foreground">
                    No financial KPI records were found in these reports.
                  </div>
                ) : (
                  <>
                    {(["reported", "ratio", "yoy_growth"] as const).map(
                      (type) => {
                        const metrics = result.metrics.filter(
                          (metric) => metric.metric_type === type
                        )

                        if (metrics.length === 0) return null

                        return (
                          <div
                            key={type}
                            className="flex flex-col gap-4"
                          >
                            <div>
                              <h2 className="text-base font-semibold">
                                {getMetricTypeLabel(type)}
                              </h2>
                              <p className="text-xs text-muted-foreground">
                                {metrics.length} metrics
                              </p>
                            </div>

                            {metrics.map(renderMetricCard)}
                          </div>
                        )
                      }
                    )}
                  </>
                )}
              </section>
            )}
          </div>
        </main>
      </div>
    </div>
  )
}
