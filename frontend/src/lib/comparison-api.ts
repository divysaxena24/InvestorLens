
import { apiRequest } from "@/lib/api"

export interface ComparisonInputEvidence {
  metric_key: string
  value: number | string
  fiscal_period: string | null
  currency: string | null
  unit: string | null
  reporting_basis: string | null
  source_pdf_page: number | null
  source_printed_page: number | null
}

export interface ComparisonValue {
  document_id: string
  company_name: string
  value: number | string | null
  currency: string | null
  unit: string | null
  fiscal_period: string | null
  reporting_basis: string | null
  source_pdf_page: number | null
  source_printed_page: number | null
  status: string
  formula: string | null
  calculation_inputs: ComparisonInputEvidence[]
}

export interface ComparisonMetric {
  metric_key: string
  metric_label: string
  fiscal_period: string | null
  reporting_basis?: string | null
  metric_type: "reported" | "ratio" | "yoy_growth"
  values: ComparisonValue[]
  compatibility_status: string
}

export interface CompanyComparisonResponse {
  documents: {
    document_id: string
    company_name: string
    filename: string
    report_period: string | null
  }[]
  metrics: ComparisonMetric[]
}

export async function compareCompanies(
  getToken: () => Promise<string | null>,
  documentIds: string[]
) {
  return apiRequest<CompanyComparisonResponse>("/comparison", {
    getToken,
    method: "POST",
    body: JSON.stringify({ document_ids: documentIds }),
  })
}
