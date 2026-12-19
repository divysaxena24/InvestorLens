import React from "react"

interface MetricCardProps {
  title: string
  value: string | number
  delta?: string
  deltaTone?: "positive" | "negative" | "neutral"
}

export function MetricCard({
  title,
  value,
  delta,
  deltaTone = "neutral",
}: MetricCardProps) {
  const deltaClass =
    deltaTone === "positive"
      ? "text-emerald-700 dark:text-emerald-400"
      : deltaTone === "negative"
        ? "text-rose-700 dark:text-rose-400"
        : "text-muted-foreground"

  return (
    <div className="flex flex-col justify-between rounded-md border border-border bg-card px-4 py-3.5">
      <span className="text-[0.6875rem] font-medium uppercase tracking-wider text-muted-foreground">
        {title}
      </span>

      <div className="mt-2 flex items-baseline justify-between gap-2">
        <span className="text-2xl font-semibold tracking-tight tabular-nums text-foreground">
          {value}
        </span>
        {delta && (
          <span className={`text-xs font-medium tabular-nums ${deltaClass}`}>
            {delta}
          </span>
        )}
      </div>
    </div>
  )
}
