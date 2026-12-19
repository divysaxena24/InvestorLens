"use client"

import { useEffect, useMemo, useState } from "react"
import Link from "next/link"
import { useAuth } from "@clerk/nextjs"
import {
  AlertCircle,
  ArrowLeftRight,
  Building2,
  Calculator,
  FileText,
  Filter,
  Loader2,
  RefreshCw,
  ShieldCheck,
} from "lucide-react"

import { DashboardSidebar } from "@/components/dashboard/dashboard-sidebar"
import { DashboardHeader } from "@/components/dashboard/dashboard-header"
import {
  ComparisonChartsSection,
  VALID_COMPARISON_STATUSES,
  formatNumericValue,
  formatReportingBasisLabel,
  formatUnitDescriptor,
  normalizeReportingBasis,
} from "@/components/dashboard/comparison-charts"
import { getDocuments, type Document } from "@/lib/chat-api"
import {
  compareCompanies,
  type CompanyComparisonResponse,
  type ComparisonMetric,
  type ComparisonValue,
} from "@/lib/comparison-api"

type BasisFilter = "all" | "consolidated" | "standalone"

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
    case "invalid":
      return "bg-amber-500/10 text-amber-700 dark:text-amber-400"

    default:
      return "bg-muted text-muted-foreground"
  }
}

function formatStatus(status: string) {
  return status.replaceAll("_", " ")
}

function getMetricBasisSummary(metric: ComparisonMetric): {
  label: string
  hasMixedBasis: boolean
  bases: Set<string>
} {
  const bases = new Set<string>()
  for (const item of metric.values) {
    const normalized = normalizeReportingBasis(item.reporting_basis)
    if (normalized !== "unspecified") {
      bases.add(normalized)
    }
  }

  if (bases.size > 1) {
    return {
      label: "Mixed (Consolidated & Standalone — not comparable)",
      hasMixedBasis: true,
      bases,
    }
  }

  if (bases.size === 1) {
    const [onlyBasis] = Array.from(bases)
    return {
      label: formatReportingBasisLabel(onlyBasis),
      hasMixedBasis: false,
      bases,
    }
  }

  return {
    label: "Basis unspecified",
    hasMixedBasis: false,
    bases,
  }
}

export default function CompaniesPage() {
  const { getToken } = useAuth()

  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [documents, setDocuments] = useState<Document[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [result, setResult] = useState<CompanyComparisonResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [comparing, setComparing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [basisFilter, setBasisFilter] = useState<BasisFilter>("all")
  const [fiscalYearFilter, setFiscalYearFilter] = useState<string>("all")

  function handleRefreshDocuments() {
    setLoading(true)
    setError(null)
    void getDocuments(getToken)
      .then((data) => {
        setDocuments(
          data.filter((doc) => doc.status.toLowerCase() === "processed")
        )
      })
      .catch((err: unknown) => {
        setError(
          err instanceof Error ? err.message : "Failed to load reports."
        )
      })
      .finally(() => {
        setLoading(false)
      })
  }

  useEffect(() => {
    let active = true

    async function loadInitialDocuments() {
      try {
        const data = await getDocuments(getToken)
        if (!active) return
        setDocuments(
          data.filter((doc) => doc.status.toLowerCase() === "processed")
        )
        setError(null)
      } catch (err) {
        if (!active) return
        setError(
          err instanceof Error ? err.message : "Failed to load reports."
        )
      } finally {
        if (active) {
          setLoading(false)
        }
      }
    }

    void loadInitialDocuments()

    return () => {
      active = false
    }
  }, [getToken])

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
    setBasisFilter("all")
    setFiscalYearFilter("all")

    try {
      const data = await compareCompanies(getToken, selected)
      setResult(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed.")
    } finally {
      setComparing(false)
    }
  }

  const availableFiscalYears = useMemo(() => {
    if (!result) return []
    const years = new Set<string>()
    for (const metric of result.metrics) {
      if (metric.fiscal_period) {
        years.add(metric.fiscal_period)
      }
    }
    return Array.from(years).sort().reverse()
  }, [result])

  const filteredMetrics = useMemo(() => {
    if (!result) return []

    const filtered: ComparisonMetric[] = []

    for (const metric of result.metrics) {
      if (
        fiscalYearFilter !== "all" &&
        metric.fiscal_period !== fiscalYearFilter
      ) {
        continue
      }

      if (basisFilter === "all") {
        filtered.push(metric)
        continue
      }

      const matchingValues = metric.values.filter(
        (item) => normalizeReportingBasis(item.reporting_basis) === basisFilter
      )

      if (matchingValues.length > 0) {
        filtered.push({
          ...metric,
          values: matchingValues,
        })
      }
    }

    return filtered
  }, [result, basisFilter, fiscalYearFilter])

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
                <p className="font-medium capitalize">
                  {input.metric_key.replaceAll("_", " ")}
                </p>
                <p className="mt-1 text-muted-foreground">
                  {input.fiscal_period || "Period unspecified"}
                  {" · "}
                  {formatReportingBasisLabel(input.reporting_basis)}
                </p>
              </div>

              <div className="text-right">
                <p className="font-medium">
                  {formatNumericValue(
                    input.value,
                    input.currency,
                    input.unit
                  )}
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
    const basisSummary = getMetricBasisSummary(metric)

    const visibleValues =
      basisFilter === "all"
        ? metric.values
        : metric.values.filter(
            (item) =>
              normalizeReportingBasis(item.reporting_basis) === basisFilter
          )

    // Determine consistent unit/currency label when all visible values agree
    const unitDescriptors = new Set(
      visibleValues
        .filter((v) => v.currency || v.unit)
        .map((v) => formatUnitDescriptor(v.currency, v.unit, metric.metric_type))
    )
    const unitLabel =
      unitDescriptors.size === 1
        ? Array.from(unitDescriptors)[0]
        : metric.metric_type === "yoy_growth"
          ? "%"
          : metric.metric_type === "ratio"
            ? "Ratio"
            : unitDescriptors.size > 1
              ? "Mixed currencies/units"
              : "Unit unspecified"

    return (
      <div
        key={`${metric.metric_key}-${metric.fiscal_period}-${metric.metric_type}-${basisSummary.label}`}
        className="overflow-hidden rounded-lg border border-border bg-card"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border p-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold">{metric.metric_label}</h3>
              <span
                className={`rounded border px-2 py-0.5 text-[0.6875rem] font-semibold ${
                  basisSummary.hasMixedBasis
                    ? "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400"
                    : "border-border/70 bg-muted/40 text-foreground"
                }`}
              >
                {basisSummary.label}
              </span>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {metric.fiscal_period || "Fiscal period not specified"}
              {" · "}
              {getMetricTypeLabel(metric.metric_type)}
              {" · "}
              {unitLabel}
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

        {basisSummary.hasMixedBasis && (
          <div className="border-b border-amber-500/20 bg-amber-500/5 px-4 py-2 text-xs text-amber-800 dark:text-amber-300">
            Consolidated and Standalone figures are shown for provenance only
            and are never compared against each other.
          </div>
        )}

        <div className="grid grid-cols-1 gap-px bg-border sm:grid-cols-2 lg:grid-cols-4">
          {visibleValues.map((item) => (
            <div
              key={`${item.document_id}-${item.reporting_basis ?? "none"}`}
              className="min-w-0 bg-card p-4"
            >
              <div className="flex items-start justify-between gap-2">
                <p className="text-xs font-medium text-muted-foreground">
                  {item.company_name}
                </p>
                <span className="shrink-0 rounded border border-border/70 bg-muted/30 px-1.5 py-0.5 text-[0.625rem] font-medium text-muted-foreground">
                  {formatReportingBasisLabel(item.reporting_basis)}
                </span>
              </div>

              <p className="mt-2 break-words text-lg font-semibold">
                {VALID_COMPARISON_STATUSES.has(item.status)
                  ? formatNumericValue(
                      item.value,
                      item.currency,
                      item.unit,
                      metric.metric_type
                    )
                  : "Not available"}
              </p>

              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span
                  className={`inline-block rounded px-2 py-0.5 text-xs ${getStatusStyle(
                    item.status
                  )}`}
                >
                  {formatStatus(item.status)}
                </span>
                {(item.currency || item.unit) && (
                  <span className="text-[0.6875rem] text-muted-foreground">
                    {formatUnitDescriptor(
                      item.currency,
                      item.unit,
                      metric.metric_type
                    )}
                  </span>
                )}
              </div>

              {metric.metric_type === "reported" &&
                item.source_pdf_page !== null && (
                  <p className="mt-2 flex items-center gap-1 text-xs text-muted-foreground">
                    <FileText className="size-3 shrink-0" />
                    <span>
                      PDF page {item.source_pdf_page}
                      {item.source_printed_page !== null &&
                        ` · Printed page ${item.source_printed_page}`}
                    </span>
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
      {/* Desktop Sidebar */}
      <div className="hidden w-64 shrink-0 md:flex md:flex-col">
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

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <DashboardHeader
          onToggleSidebar={() => setSidebarOpen((open) => !open)}
        />

        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 sm:py-8">
          <div className="mx-auto flex max-w-7xl flex-col gap-6">
            <section className="rounded-lg border border-border/70 bg-card p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Building2 className="size-5 text-emerald-700 dark:text-emerald-400" />
                  <h1 className="text-xl font-semibold">Company Comparison</h1>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded border border-emerald-600/20 bg-emerald-50 px-2.5 py-1 text-[0.6875rem] font-semibold uppercase tracking-wider text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-950/40 dark:text-emerald-400">
                  <ShieldCheck className="size-3.5" />
                  Basis-Segregated
                </span>
              </div>

              <p className="mt-2 text-sm text-muted-foreground">
                Compare financial fundamentals using only your uploaded reports.
                Select 2 to 4 processed reports.
              </p>

              <p className="mt-2 text-xs text-muted-foreground">
                Reported figures, calculated ratios, and YoY growth are
                displayed separately. Consolidated and Standalone figures are
                never compared against each other, and invalid or manual-review
                values are excluded from charts.
              </p>
            </section>

            <section className="rounded-lg border border-border/70 bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-semibold">Select reports</h2>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Maximum 4 reports. Only successfully processed reports are
                    listed.
                  </p>
                </div>

                <button
                  type="button"
                  onClick={handleRefreshDocuments}
                  disabled={loading}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border/70 bg-muted/20 px-3 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted/50 hover:text-foreground disabled:opacity-50"
                >
                  <RefreshCw
                    className={`size-3.5 ${loading ? "animate-spin" : ""}`}
                  />
                  Refresh
                </button>
              </div>

              {loading ? (
                <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                  <Loader2 className="size-4 animate-spin" />
                  Loading processed reports...
                </div>
              ) : documents.length === 0 ? (
                <div className="mt-4 rounded-md border border-dashed border-border p-6 text-center">
                  <p className="text-sm font-medium text-foreground">
                    No processed reports found
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Upload and process at least two annual reports before
                    comparing companies.
                  </p>
                  <Link
                    href="/dashboard/reports"
                    className="mt-4 inline-flex items-center gap-2 rounded-md bg-foreground px-4 py-2 text-xs font-semibold uppercase tracking-wider text-background transition-opacity hover:opacity-90"
                  >
                    Go to Reports
                  </Link>
                </div>
              ) : (
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {documents.map((doc) => (
                    <label
                      key={doc.id}
                      className={`flex cursor-pointer items-start gap-3 rounded-md border p-3 transition-colors ${
                        selected.includes(doc.id)
                          ? "border-foreground/50 bg-muted/40"
                          : "border-border hover:bg-muted/30"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={selected.includes(doc.id)}
                        onChange={() => toggleDocument(doc.id)}
                        disabled={
                          !selected.includes(doc.id) && selected.length >= 4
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
                  {selected.length === 1 && " (select at least 2)"}
                </span>
              </div>
            </section>

            {error && (
              <div
                role="alert"
                className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-destructive/30 bg-destructive/5 p-4 text-sm"
              >
                <div className="flex items-center gap-2">
                  <AlertCircle className="size-4 shrink-0 text-destructive" />
                  <span>{error}</span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (selected.length >= 2) {
                      void handleCompare()
                    } else {
                      handleRefreshDocuments()
                    }
                  }}
                  className="rounded border border-border bg-card px-3 py-1 text-xs font-medium hover:bg-muted/50"
                >
                  Retry
                </button>
              </div>
            )}

            {comparing && (
              <div className="flex items-center gap-3 rounded-lg border border-border/70 bg-card p-6 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" />
                Comparing financial metrics across selected reports...
              </div>
            )}

            {result && (
              <section className="flex flex-col gap-6">
                {/* Filter & Organization Bar */}
                <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-border/70 bg-card p-4">
                  <div>
                    <h2 className="font-semibold">Comparison results</h2>
                    <p className="text-xs text-muted-foreground">
                      Organized by metric, fiscal year, and reporting basis from
                      your selected reports.
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-3">
                    <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <Filter className="size-3.5" />
                      <span>Basis:</span>
                      {(
                        [
                          { id: "all", label: "All" },
                          { id: "consolidated", label: "Consolidated" },
                          { id: "standalone", label: "Standalone" },
                        ] as const
                      ).map((option) => (
                        <button
                          key={option.id}
                          type="button"
                          onClick={() => setBasisFilter(option.id)}
                          className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                            basisFilter === option.id
                              ? "bg-foreground text-background"
                              : "border border-border bg-muted/20 text-muted-foreground hover:text-foreground"
                          }`}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>

                    {availableFiscalYears.length > 0 && (
                      <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                        <label htmlFor="fiscal-year-filter">
                          Fiscal year:
                        </label>
                        <select
                          id="fiscal-year-filter"
                          value={fiscalYearFilter}
                          onChange={(e) => setFiscalYearFilter(e.target.value)}
                          className="rounded-md border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground focus:outline-hidden"
                        >
                          <option value="all">All years</option>
                          {availableFiscalYears.map((fy) => (
                            <option key={fy} value={fy}>
                              {fy}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                  </div>
                </div>

                {result.metrics.length === 0 ? (
                  <div className="rounded-lg border bg-card p-6 text-sm text-muted-foreground">
                    No financial KPI records were found in these reports.
                  </div>
                ) : filteredMetrics.length === 0 ? (
                  <div className="rounded-lg border bg-card p-6 text-sm text-muted-foreground">
                    No metrics match the selected reporting basis or fiscal year
                    filters.
                  </div>
                ) : (
                  <>
                    {/* Recharts Bar Charts (Comparable Metrics + Separate YoY Growth Chart) */}
                    <ComparisonChartsSection metrics={filteredMetrics} />

                    {/* Detailed Metric Provenance Cards */}
                    {(["reported", "ratio", "yoy_growth"] as const).map(
                      (type) => {
                        const metrics = filteredMetrics.filter(
                          (metric) => metric.metric_type === type
                        )

                        if (metrics.length === 0) return null

                        return (
                          <div key={type} className="flex flex-col gap-4">
                            <div>
                              <h2 className="text-base font-semibold">
                                {getMetricTypeLabel(type)}
                              </h2>
                              <p className="text-xs text-muted-foreground">
                                {metrics.length}{" "}
                                {metrics.length === 1 ? "metric" : "metrics"}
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
