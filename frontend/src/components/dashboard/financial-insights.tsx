
"use client"

import React, { useEffect, useState } from "react"
import { useAuth } from "@clerk/nextjs"
import {
  AlertCircle,
  BarChart3,
  Clock,
  FileText,
  Loader2,
  Play,
  RefreshCw,
} from "lucide-react"

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

import type { Document } from "@/lib/chat-api"
import {
  createAnalysisRun,
  getAnalysisHistory,
  getAnalysisRun,
  type AnalysisRunDetail,
  type AnalysisRunSummary,
} from "@/lib/dashboard-api"

interface SourceKPI {
  metric_key: string
  metric_label: string
  value: string | null
  raw_value: string | null
  currency: string | null
  unit: string | null
  fiscal_period: string | null
  reporting_basis: string | null
  source_pdf_page: number | null
  source_printed_page: number | null
  source_section: string | null
  review_required: boolean
}

interface SavedCalculation {
  metric_key: string
  value: string | null
  formula: string
  inputs: Record<string, string>
  fiscal_period: string | null
  reporting_basis: string | null
  currency: string | null
  unit: string | null
  status: string
  source_kpis?: SourceKPI[]
}

interface SavedAnomaly {
  metric_key: string
  fiscal_period: string | null
  reporting_basis: string | null
  value: string | null
  anomaly_type: string
  severity: string
  message: string
  source_kpis?: SourceKPI[]
}

interface AnalysisSnapshot {
  document_id: string
  kpi_count: number
  kpis: SourceKPI[]
  ratios: SavedCalculation[]
  yoy_growth: SavedCalculation[]
  anomalies: SavedAnomaly[]
}

interface FinancialInsightsProps {
  documents: Document[]
}

function getSnapshot(run: AnalysisRunDetail): AnalysisSnapshot | null {
  if (!run.results || typeof run.results !== "object") {
    return null
  }

  return run.results as unknown as AnalysisSnapshot
}

const CHART_METRICS = [
  "revenue_from_operations",
  "profit_after_tax",
  "operating_profit",
] as const

interface ChartPoint {
  period: string
  revenue_from_operations?: number
  profit_after_tax?: number
  operating_profit?: number
}

function buildTrendData(kpis: SourceKPI[]): ChartPoint[] {
  const candidates = kpis.filter(
    (kpi) =>
      CHART_METRICS.includes(
        kpi.metric_key as (typeof CHART_METRICS)[number]
      ) && kpi.fiscal_period
  )

  // Exclude ambiguous duplicate metric-period records.
  const counts = new Map<string, number>()

  for (const kpi of candidates) {
    const key = `${kpi.metric_key}:${kpi.fiscal_period}`
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }

  const validKpis = candidates.filter((kpi) => {
    const key = `${kpi.metric_key}:${kpi.fiscal_period}`

    return (
      counts.get(key) === 1 &&
      !kpi.review_required &&
      kpi.value !== null &&
      kpi.value.trim() !== "" &&
      Number.isFinite(Number(kpi.value))
    )
  })

  const groups = new Set(
    validKpis.map((kpi) =>
      JSON.stringify([
        kpi.reporting_basis,
        kpi.currency,
        kpi.unit,
      ])
    )
  )

  // Never mix consolidated/standalone or incompatible units.
  if (groups.size !== 1) return []

  const periods = new Map<string, ChartPoint>()

  for (const kpi of validKpis) {
    const period = kpi.fiscal_period!

    const point = periods.get(period) ?? {
      period,
    }

    point[
      kpi.metric_key as keyof Omit<ChartPoint, "period">
    ] = Number(kpi.value)

    periods.set(period, point)
  }

  return Array.from(periods.values()).sort((a, b) =>
    a.period.localeCompare(b.period)
  )
}

function formatValue(
  value: string | null,
  unit: string | null,
  currency: string | null
) {
  if (value === null) return "Not calculable"

  return [value, currency, unit].filter(Boolean).join(" ")
}

function formatLabel(value: string) {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) => character.toUpperCase())
}

function SourceReferences({ sources }: { sources?: SourceKPI[] }) {
  if (!sources?.length) {
    return (
      <p className="mt-3 text-xs text-muted-foreground">
        No source KPI references available.
      </p>
    )
  }

  return (
    <div className="mt-3 border-t border-border/50 pt-3">
      <p className="mb-1.5 text-xs font-medium text-muted-foreground">
        Source evidence
      </p>

      <div className="flex flex-wrap gap-2">
        {sources.map((source, index) => (
          <span
            key={`${source.metric_key}-${source.fiscal_period}-${source.source_pdf_page}-${index}`}
            className="inline-flex items-center gap-1 rounded bg-muted px-2 py-1 text-[11px] text-muted-foreground"
          >
            <FileText className="size-3" />
            {source.metric_label || formatLabel(source.metric_key)}
            {source.source_pdf_page !== null
              ? ` · PDF p. ${source.source_pdf_page}`
              : ""}
            {source.review_required ? " · Review required" : ""}
          </span>
        ))}
      </div>
    </div>
  )
}

function CalculationCard({
  calculation,
}: {
  calculation: SavedCalculation
}) {
  return (
    <div className="rounded-md border border-border/60 bg-muted/20 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-foreground">
          {formatLabel(calculation.metric_key)}
        </h3>

        <span className="rounded border border-border px-2 py-0.5 text-[10px] text-muted-foreground">
          {formatLabel(calculation.status)}
        </span>
      </div>

      <p className="mt-3 text-xl font-semibold tracking-tight text-foreground">
        {formatValue(
          calculation.value,
          calculation.unit,
          calculation.currency
        )}
      </p>

      <div className="mt-3 space-y-1 text-xs text-muted-foreground">
        {calculation.fiscal_period && (
          <p>Period: {calculation.fiscal_period}</p>
        )}
        {calculation.reporting_basis && (
          <p>Basis: {formatLabel(calculation.reporting_basis)}</p>
        )}
        <p className="break-words">Formula: {calculation.formula}</p>
      </div>

      <SourceReferences sources={calculation.source_kpis} />
    </div>
  )
}

function AnomalyCard({ anomaly }: { anomaly: SavedAnomaly }) {
  const severity = anomaly.severity.toLowerCase()

  const severityClass =
    severity === "high" || severity === "critical"
      ? "border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-400"
      : severity === "medium"
        ? "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400"
        : "border-border bg-muted text-muted-foreground"

  return (
    <div className="rounded-md border border-border/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-foreground">
          {formatLabel(anomaly.metric_key)}
        </p>

        <span
          className={`rounded border px-2 py-0.5 text-[10px] ${severityClass}`}
        >
          {formatLabel(anomaly.severity)}
        </span>
      </div>

      <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
        {anomaly.message}
      </p>

      <div className="mt-2 text-xs text-muted-foreground">
        {anomaly.fiscal_period || "Period not specified"}
        {anomaly.reporting_basis
          ? ` · ${formatLabel(anomaly.reporting_basis)}`
          : ""}
      </div>

      <SourceReferences sources={anomaly.source_kpis} />
    </div>
  )
}

export function FinancialInsights({ documents }: FinancialInsightsProps) {
  const { getToken } = useAuth()

  const [selectedDocumentId, setSelectedDocumentId] = useState("")
  const [history, setHistory] = useState<AnalysisRunSummary[]>([])
  const [selectedRun, setSelectedRun] = useState<AnalysisRunDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const processedDocuments = documents.filter(
    (document) => document.status.toLowerCase() === "processed"
  )

  const activeDocumentId = processedDocuments.some(
    (document) => document.id === selectedDocumentId
  )
    ? selectedDocumentId
    : processedDocuments[0]?.id ?? ""

  useEffect(() => {
    let cancelled = false

    async function loadHistory() {
      if (!activeDocumentId) {
        setHistory([])
        setSelectedRun(null)
        setLoading(false)
        return
      }

      try {
        const runs = await getAnalysisHistory(getToken, activeDocumentId)

        let latestRun: AnalysisRunDetail | null = null

        if (runs.length > 0) {
          latestRun = await getAnalysisRun(
            getToken,
            activeDocumentId,
            runs[0].id
          )
        }

        if (cancelled) return

        setHistory(runs)
        setSelectedRun(latestRun)
        setError(null)
      } catch (err) {
        if (cancelled) return

        setHistory([])
        setSelectedRun(null)
        setError(
          err instanceof Error
            ? err.message
            : "Unable to load analysis history."
        )
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadHistory()

    return () => {
      cancelled = true
    }
  }, [activeDocumentId, getToken])

  const handleRefresh = async () => {
    if (!activeDocumentId) return

    try {
      setLoading(true)
      setError(null)

      const runs = await getAnalysisHistory(getToken, activeDocumentId)

      let latestRun: AnalysisRunDetail | null = null

      if (runs.length > 0) {
        latestRun = await getAnalysisRun(
          getToken,
          activeDocumentId,
          runs[0].id
        )
      }

      setHistory(runs)
      setSelectedRun(latestRun)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to refresh analysis history."
      )
    } finally {
      setLoading(false)
    }
  }

  const handleVersionChange = async (runId: string) => {
    if (!activeDocumentId || !runId) return

    try {
      setLoading(true)
      setError(null)

      const run = await getAnalysisRun(
        getToken,
        activeDocumentId,
        runId
      )

      setSelectedRun(run)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load selected analysis."
      )
    } finally {
      setLoading(false)
    }
  }

  const handleCreateAnalysis = async () => {
    if (!activeDocumentId) return

    try {
      setCreating(true)
      setError(null)

      const newRun = await createAnalysisRun(getToken, activeDocumentId)
      const runs = await getAnalysisHistory(getToken, activeDocumentId)

      setHistory(runs)
      setSelectedRun(newRun)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create analysis."
      )
    } finally {
      setCreating(false)
    }
  }

  const snapshot = selectedRun ? getSnapshot(selectedRun) : null
  const trendData = snapshot ? buildTrendData(snapshot.kpis) : []

  return (
    <section className="rounded-lg border border-border/70 bg-card p-6 shadow-xs">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <BarChart3 className="size-4 text-muted-foreground" />
            <h2 className="text-base font-semibold tracking-tight text-foreground">
              Financial Analysis
            </h2>
          </div>

          <p className="mt-1 text-xs text-muted-foreground">
            Saved calculations and anomalies extracted from uploaded reports.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleRefresh()}
          disabled={!activeDocumentId || loading}
          className="inline-flex items-center justify-center gap-2 rounded-md border border-border px-3 py-2 text-xs font-medium hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RefreshCw
            className={`size-3.5 ${loading ? "animate-spin" : ""}`}
          />
          Refresh
        </button>
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-[1fr_auto]">
        <div>
          <label
            htmlFor="analysis-document"
            className="mb-1.5 block text-xs font-medium text-muted-foreground"
          >
            Select uploaded report
          </label>

          <select
            id="analysis-document"
            value={activeDocumentId}
            onChange={(event) => {
              setLoading(true)
              setHistory([])
              setSelectedRun(null)
              setError(null)
              setSelectedDocumentId(event.target.value)
            }}
            className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm text-foreground"
          >
            {processedDocuments.length === 0 && (
              <option value="">No processed reports available</option>
            )}

            {processedDocuments.map((document) => (
              <option key={document.id} value={document.id}>
                {document.company_name || document.filename} ·{" "}
                {document.report_period || "Period unspecified"}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-end">
          <button
            type="button"
            onClick={() => void handleCreateAnalysis()}
            disabled={!activeDocumentId || loading || creating}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-md bg-primary px-4 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
          >
            {creating ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <Play className="size-3.5" />
            )}
            {creating ? "Running..." : "Run Analysis"}
          </button>
        </div>
      </div>

      {error && (
        <p className="mt-4 rounded-md border border-destructive/30 bg-destructive/5 p-3 text-xs text-destructive">
          {error}
        </p>
      )}

      {!activeDocumentId ? (
        <p className="py-10 text-center text-sm text-muted-foreground">
          Upload and process a report to begin financial analysis.
        </p>
      ) : loading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" />
          Loading saved analysis...
        </div>
      ) : history.length === 0 ? (
        <div className="py-10 text-center">
          <Clock className="mx-auto size-6 text-muted-foreground" />
          <p className="mt-3 text-sm font-medium text-foreground">
            No saved analysis yet
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Run an analysis to create the first saved version for this report.
          </p>
        </div>
      ) : snapshot ? (
        <div className="mt-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/60 pb-4">
            <div>
              <p className="text-sm font-semibold text-foreground">
                Analysis Version {selectedRun?.version}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                {snapshot.kpi_count} extracted KPI records · Engine{" "}
                {selectedRun?.engine_version}
              </p>
            </div>

            <select
              aria-label="Select saved analysis version"
              value={selectedRun?.id ?? ""}
              onChange={(event) =>
                void handleVersionChange(event.target.value)
              }
              className="h-9 rounded-md border border-border bg-background px-2 text-xs"
            >
              {history.map((run) => (
                <option key={run.id} value={run.id}>
                  Version {run.version} ·{" "}
                  {new Date(run.created_at).toLocaleString("en-IN")}
                </option>
              ))}
            </select>
          </div>

          {/* Financial Trends */}
          <div>
            <h3 className="mb-3 text-sm font-semibold text-foreground">
              Financial Trends
            </h3>

            {trendData.length === 0 ? (
              <p className="rounded-md border border-border/60 p-4 text-xs text-muted-foreground">
                No validated, compatible financial figures are available for
                charting. Check the report&apos;s extracted values and review
                status.
              </p>
            ) : (
              <div className="space-y-6">
                {CHART_METRICS.map((metric) => {
                  const data = trendData.filter(
                    (point) => point[metric] !== undefined
                  )

                  if (data.length === 0) return null

                  return (
                    <div
                      key={metric}
                      className="rounded-md border border-border/60 p-4"
                    >
                      <h4 className="mb-4 text-sm font-medium text-foreground">
                        {formatLabel(metric)}
                      </h4>

                      <div className="h-64 w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={data}>
                            <CartesianGrid strokeDasharray="3 3" />
                            <XAxis dataKey="period" fontSize={11} />
                            <YAxis fontSize={11} />
                            <Tooltip
                              formatter={(value) => [
                                Number(value).toLocaleString("en-IN"),
                                formatLabel(metric),
                              ]}
                            />
                            <Line
                              type="monotone"
                              dataKey={metric}
                              stroke="#2563eb"
                              strokeWidth={2}
                              dot={{ r: 4 }}
                              connectNulls={false}
                            />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {/* Financial Ratios */}
          <div>
            <h3 className="mb-3 text-sm font-semibold text-foreground">
              Financial Ratios
            </h3>

            {snapshot.ratios.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No ratio calculations are available in this saved analysis.
              </p>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {snapshot.ratios.map((item, index) => (
                  <CalculationCard
                    key={`${item.metric_key}-${item.fiscal_period}-${index}`}
                    calculation={item}
                  />
                ))}
              </div>
            )}
          </div>

          {/* Year-over-Year Growth */}
          <div>
            <h3 className="mb-3 text-sm font-semibold text-foreground">
              Year-over-Year Growth
            </h3>

            {snapshot.yoy_growth.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No YoY calculations are available in this saved analysis.
              </p>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {snapshot.yoy_growth.map((item, index) => (
                  <CalculationCard
                    key={`${item.metric_key}-${item.fiscal_period}-${index}`}
                    calculation={item}
                  />
                ))}
              </div>
            )}
          </div>

          {/* Detected Anomalies */}
          <div>
            <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground">
              <AlertCircle className="size-4" />
              Detected Anomalies ({snapshot.anomalies.length})
            </h3>

            {snapshot.anomalies.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No anomalies were recorded in this analysis.
              </p>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {snapshot.anomalies.map((item, index) => (
                  <AnomalyCard
                    key={`${item.metric_key}-${item.fiscal_period}-${index}`}
                    anomaly={item}
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      ) : history.length > 0 && !error ? (
        <p className="py-8 text-center text-xs text-muted-foreground">
          The saved analysis does not contain a readable result snapshot.
        </p>
      ) : null}
    </section>
  )
}
