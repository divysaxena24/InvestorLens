"use client"

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"
import { BarChart3, Info, TrendingUp } from "lucide-react"

import type { ComparisonMetric, ComparisonValue } from "@/lib/comparison-api"

export const VALID_COMPARISON_STATUSES = new Set([
  "comparable",
  "calculated",
  "valid",
])

export type NormalizedBasis = "consolidated" | "standalone" | "unspecified"

export function normalizeReportingBasis(
  basis: string | null | undefined
): NormalizedBasis {
  if (!basis) return "unspecified"
  const lower = basis.trim().toLowerCase()
  if (lower === "consolidated") return "consolidated"
  if (lower === "standalone") return "standalone"
  return "unspecified"
}

export function formatReportingBasisLabel(
  basis: string | null | undefined
): string {
  const normalized = normalizeReportingBasis(basis)
  if (normalized === "consolidated") return "Consolidated"
  if (normalized === "standalone") return "Standalone"
  return basis?.trim() || "Basis unspecified"
}

export function parseNumericValue(
  value: number | string | null | undefined
): number | null {
  if (value === null || value === undefined) {
    return null
  }
  if (typeof value === "number") {
    return Number.isFinite(value) ? value : null
  }
  if (typeof value === "string") {
    const trimmed = value.trim()
    if (trimmed === "") {
      return null
    }
    const parsed = Number(trimmed)
    return Number.isFinite(parsed) ? parsed : null
  }
  return null
}

export function isChartEligibleValue(item: ComparisonValue): boolean {
  const numericValue = parseNumericValue(item.value)
  if (numericValue === null) {
    return false
  }
  if (!VALID_COMPARISON_STATUSES.has(item.status)) {
    return false
  }
  const basis = normalizeReportingBasis(item.reporting_basis)
  return basis === "consolidated" || basis === "standalone"
}

export function formatUnitDescriptor(
  currency: string | null,
  unit: string | null,
  metricType: ComparisonMetric["metric_type"]
): string {
  if (metricType === "yoy_growth") {
    return unit || "%"
  }
  const parts = [currency, unit].filter(Boolean)
  if (parts.length > 0) {
    return parts.join(" · ")
  }
  return metricType === "ratio" ? "Ratio" : "Unit unspecified"
}

export function formatNumericValue(
  value: number | string | null | undefined,
  currency: string | null,
  unit: string | null,
  metricType?: ComparisonMetric["metric_type"]
): string {
  const numericValue = parseNumericValue(value)
  if (numericValue === null) return "Not available"

  const formatted = new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(numericValue)

  if (metricType === "yoy_growth") {
    const sign = numericValue > 0 ? "+" : ""
    return `${sign}${formatted}%`
  }

  const compactUnit =
    unit === "crore"
      ? "Cr"
      : unit === "lakh"
        ? "L"
        : unit === "million"
          ? "M"
          : unit === "billion"
            ? "B"
            : unit === "percent"
              ? "%"
              : unit

  if (compactUnit === "%") {
    return `${formatted}%`
  }

  return [currency, formatted, compactUnit].filter(Boolean).join(" ")
}

export interface ChartDataPoint {
  company: string
  value: number
  currency: string | null
  unit: string | null
  reportingBasis: string
  status: string
}

export interface ChartGroup {
  id: string
  metricKey: string
  metricLabel: string
  fiscalPeriod: string
  metricType: ComparisonMetric["metric_type"]
  reportingBasis: "consolidated" | "standalone"
  unitDescriptor: string
  currency: string | null
  unit: string | null
  data: ChartDataPoint[]
  excludedCount: number
}

/**
 * Build strictly segregated chart groups by (metric, fiscal_period, reporting_basis, currency, unit).
 * Never mixes Consolidated and Standalone data or invalid/missing/duplicate/manual-review values.
 */
export function buildComparableChartGroups(
  metrics: ComparisonMetric[]
): ChartGroup[] {
  const groups: ChartGroup[] = []

  for (const metric of metrics) {
    if (metric.compatibility_status === "incompatible_metadata") {
      continue
    }

    const eligible = metric.values.filter(isChartEligibleValue)
    const excludedCount = metric.values.length - eligible.length

    if (eligible.length < 2) {
      continue
    }

    // Partition strictly by normalized reporting_basis + currency + unit
    const buckets = new Map<string, ComparisonValue[]>()

    for (const item of eligible) {
      const basis = normalizeReportingBasis(item.reporting_basis)
      if (basis !== "consolidated" && basis !== "standalone") continue

      const key = `${basis}::${item.currency ?? ""}::${item.unit ?? ""}`
      const existing = buckets.get(key)
      if (existing) {
        existing.push(item)
      } else {
        buckets.set(key, [item])
      }
    }

    for (const [bucketKey, items] of buckets.entries()) {
      if (items.length < 2) continue

      const [basis] = bucketKey.split("::") as [
        "consolidated" | "standalone",
        string,
        string,
      ]

      const first = items[0]
      const fiscalPeriod = metric.fiscal_period || "Period unspecified"

      groups.push({
        id: `${metric.metric_key}-${fiscalPeriod}-${metric.metric_type}-${bucketKey}`,
        metricKey: metric.metric_key,
        metricLabel: metric.metric_label,
        fiscalPeriod,
        metricType: metric.metric_type,
        reportingBasis: basis,
        unitDescriptor: formatUnitDescriptor(
          first.currency,
          first.unit,
          metric.metric_type
        ),
        currency: first.currency,
        unit: first.unit,
        data: items.map((item) => ({
          company: item.company_name,
          value: parseNumericValue(item.value) ?? 0,
          currency: item.currency,
          unit: item.unit,
          reportingBasis: formatReportingBasisLabel(item.reporting_basis),
          status: item.status,
        })),
        excludedCount,
      })
    }
  }

  return groups
}

const CHART_COLORS = [
  "#0f172a",
  "#059669",
  "#0284c7",
  "#d97706",
]

function truncateLabel(label: string, maxLength = 14): string {
  if (label.length <= maxLength) return label
  return `${label.slice(0, maxLength - 1)}…`
}

interface CustomTooltipProps {
  active?: boolean
  payload?: Array<{
    payload: ChartDataPoint
  }>
  metricType: ComparisonMetric["metric_type"]
}

function ComparisonTooltip({
  active,
  payload,
  metricType,
}: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) {
    return null
  }

  const point = payload[0].payload

  return (
    <div className="rounded-md border border-border bg-card px-3 py-2 text-xs">
      <p className="font-semibold text-foreground">{point.company}</p>
      <p className="mt-0.5 font-medium tabular-nums text-foreground">
        {formatNumericValue(
          point.value,
          point.currency,
          point.unit,
          metricType
        )}
      </p>
      <p className="mt-0.5 text-[0.6875rem] text-muted-foreground">
        {point.reportingBasis}
      </p>
    </div>
  )
}

interface ComparisonChartsSectionProps {
  metrics: ComparisonMetric[]
}

export function ComparisonChartsSection({
  metrics,
}: ComparisonChartsSectionProps) {
  const allGroups = buildComparableChartGroups(metrics)
  const metricGroups = allGroups.filter(
    (group) => group.metricType !== "yoy_growth"
  )
  const yoyGroups = allGroups.filter(
    (group) => group.metricType === "yoy_growth"
  )

  if (allGroups.length === 0) {
    return (
      <div className="rounded-lg border border-border/70 bg-card p-5">
        <div className="flex items-start gap-2.5 text-sm text-muted-foreground">
          <Info className="mt-0.5 size-4 shrink-0" />
          <div>
            <p className="font-medium text-foreground">
              No chartable comparisons available
            </p>
            <p className="mt-1 text-xs">
              Charts require at least two companies with valid, comparable
              values sharing the same reporting basis (Consolidated or
              Standalone), currency, and unit. Missing, duplicate, or
              manual-review values are excluded.
            </p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {metricGroups.length > 0 && (
        <section
          aria-label="Comparable Financial Metrics Charts"
          className="flex flex-col gap-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BarChart3 className="size-4 text-emerald-700 dark:text-emerald-400" />
              <h3 className="text-base font-semibold">
                Comparable Financial Metrics
              </h3>
            </div>
            <p className="text-xs text-muted-foreground">
              Strictly grouped by metric, fiscal year, reporting basis, and unit
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {metricGroups.map((group) => (
              <div
                key={group.id}
                className="flex flex-col rounded-lg border border-border bg-card p-4"
              >
                <div className="mb-3 flex flex-wrap items-start justify-between gap-2 border-b border-border/60 pb-3">
                  <div>
                    <h4 className="text-sm font-semibold">
                      {group.metricLabel}
                    </h4>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {group.fiscalPeriod} · {group.unitDescriptor}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <span className="rounded border border-border/60 bg-muted/20 px-1.5 py-0.5 text-[0.625rem] font-medium text-muted-foreground">
                      {group.metricType === "ratio" ? "Ratio" : "Reported"}
                    </span>
                    <span className="rounded border border-border/70 bg-muted/40 px-2 py-0.5 text-[0.6875rem] font-semibold text-foreground">
                      {formatReportingBasisLabel(group.reportingBasis)}
                    </span>
                  </div>
                </div>

                <div className="h-64 w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={group.data}
                      margin={{ top: 8, right: 12, left: 4, bottom: 8 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                        stroke="currentColor"
                        strokeOpacity={0.35}
                        className="text-border"
                      />
                      <XAxis
                        dataKey="company"
                        tick={{ fontSize: 11 }}
                        interval={0}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(val: string) => truncateLabel(val)}
                      />
                      <YAxis
                        tick={{ fontSize: 11 }}
                        tickLine={false}
                        axisLine={false}
                        width={64}
                        tickFormatter={(val: number) =>
                          new Intl.NumberFormat("en-IN", {
                            notation: "compact",
                            maximumFractionDigits: 1,
                          }).format(val)
                        }
                      />
                      <Tooltip
                        cursor={{ fill: "rgba(148, 163, 184, 0.12)" }}
                        content={
                          <ComparisonTooltip metricType={group.metricType} />
                        }
                      />
                      <Bar dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={56}>
                        {group.data.map((entry, idx) => (
                          <Cell
                            key={`${entry.company}-${idx}`}
                            fill={CHART_COLORS[idx % CHART_COLORS.length]}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                {group.excludedCount > 0 && (
                  <p className="mt-2 text-[0.6875rem] text-muted-foreground">
                    {group.excludedCount} non-comparable or review-flagged{" "}
                    {group.excludedCount === 1 ? "entry" : "entries"} excluded
                    from chart.
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {yoyGroups.length > 0 && (
        <section
          aria-label="Year-over-Year Growth Charts"
          className="flex flex-col gap-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <TrendingUp className="size-4 text-emerald-700 dark:text-emerald-400" />
              <h3 className="text-base font-semibold">
                Year-over-Year (YoY) Growth
              </h3>
            </div>
            <p className="text-xs text-muted-foreground">
              Percentage growth calculated strictly from verified same-basis
              periods
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {yoyGroups.map((group) => (
              <div
                key={group.id}
                className="flex flex-col rounded-lg border border-border bg-card p-4"
              >
                <div className="mb-3 flex flex-wrap items-start justify-between gap-2 border-b border-border/60 pb-3">
                  <div>
                    <h4 className="text-sm font-semibold">
                      {group.metricLabel}
                    </h4>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {group.fiscalPeriod} · {group.unitDescriptor}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <span className="rounded border border-border/60 bg-muted/20 px-1.5 py-0.5 text-[0.625rem] font-medium text-muted-foreground">
                      {group.metricType === "ratio" ? "Ratio" : "Reported"}
                    </span>
                    <span className="rounded border border-border/70 bg-muted/40 px-2 py-0.5 text-[0.6875rem] font-semibold text-foreground">
                      {formatReportingBasisLabel(group.reportingBasis)}
                    </span>
                  </div>
                </div>

                <div className="h-64 w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={group.data}
                      margin={{ top: 8, right: 12, left: 4, bottom: 8 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                        stroke="currentColor"
                        strokeOpacity={0.35}
                        className="text-border"
                      />
                      <XAxis
                        dataKey="company"
                        tick={{ fontSize: 11 }}
                        interval={0}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(val: string) => truncateLabel(val)}
                      />
                      <YAxis
                        tick={{ fontSize: 11 }}
                        tickLine={false}
                        axisLine={false}
                        width={56}
                        tickFormatter={(val: number) =>
                          `${new Intl.NumberFormat("en-IN", {
                            maximumFractionDigits: 1,
                          }).format(val)}%`
                        }
                      />
                      <ReferenceLine y={0} stroke="#94a3b8" />
                      <Tooltip
                        cursor={{ fill: "rgba(148, 163, 184, 0.12)" }}
                        content={
                          <ComparisonTooltip metricType="yoy_growth" />
                        }
                      />
                      <Bar dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={56}>
                        {group.data.map((entry, idx) => (
                          <Cell
                            key={`${entry.company}-${idx}`}
                            fill={entry.value >= 0 ? "#059669" : "#dc2626"}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                {group.excludedCount > 0 && (
                  <p className="mt-2 text-[0.6875rem] text-muted-foreground">
                    {group.excludedCount} non-comparable or review-flagged{" "}
                    {group.excludedCount === 1 ? "entry" : "entries"} excluded
                    from chart.
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}

