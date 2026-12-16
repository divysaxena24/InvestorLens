
import { apiRequest } from "@/lib/api"

export interface CalculationResult {
  metric_key: string
  value: string | null
  formula: string
  inputs: Record<string, string>
  fiscal_period: string | null
  reporting_basis: string | null
  currency: string | null
  unit: string | null
  status: string
}

export interface Anomaly {
  metric_key: string
  fiscal_period: string | null
  reporting_basis: string | null
  value: string | null
  anomaly_type: string
  severity: string
  message: string
}

export interface FinancialAnalysis {
  document_id: string
  kpi_count: number
  ratios: CalculationResult[]
  yoy_growth: CalculationResult[]
  anomalies: Anomaly[]
}

export interface AnalysisRunSummary {
  id: string
  document_id: string
  version: number
  status: string
  engine_version: string
  created_at: string
  completed_at: string | null
}

export interface AnalysisRunDetail extends AnalysisRunSummary {
  results: Record<string, unknown> | null
}

export async function getDocumentAnalysis(
  getToken: () => Promise<string | null>,
  documentId: string
) {
  return apiRequest<FinancialAnalysis>(
    `/documents/${encodeURIComponent(documentId)}/analysis`,
    { getToken }
  )
}

export async function createAnalysisRun(
  getToken: () => Promise<string | null>,
  documentId: string
) {
  return apiRequest<AnalysisRunDetail>(
    `/documents/${encodeURIComponent(documentId)}/analysis-runs`,
    {
      getToken,
      method: "POST",
    }
  )
}

export async function getAnalysisHistory(
  getToken: () => Promise<string | null>,
  documentId: string
) {
  return apiRequest<AnalysisRunSummary[]>(
    `/documents/${encodeURIComponent(documentId)}/analysis-runs`,
    { getToken }
  )
}

export async function getAnalysisRun(
  getToken: () => Promise<string | null>,
  documentId: string,
  runId: string
) {
  return apiRequest<AnalysisRunDetail>(
    `/documents/${encodeURIComponent(documentId)}/analysis-runs/${encodeURIComponent(runId)}`,
    { getToken }
  )
}
