"""Deterministic financial KPI extraction utilities."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.ingestion.models import PageExtraction

METRIC_ALIASES: dict[str, tuple[str, ...]] = {
    "revenue_from_operations": (
        "revenue from operations",
        "revenue from operation",
    ),
    "total_expenses": (
        "total expenses",
        "total expenditure",
    ),
    "operating_profit": (
        "operating profit",
        "profit from operations",
        "operating income",
    ),
    "ebit_before_other_income": (
        "earnings before interest and tax(ebit)(before other income)",
        "earnings before interest and tax (ebit) (before other income)",
    ),
    "profit_before_tax": (
        "profit before tax",
        "pbt",
    ),
    "profit_after_tax": (
        "profit for the year",
        "profit for the period",
        "profit after tax",
        "pat",
    ),
    "profit_attributable_to_owners": (
        "profit for the year attributable to owners",
        "profit attributable to owners of the company",
        "profit attributable to shareholders",
        "profit attributable to equity shareholders",
    ),
    "earnings_per_share": (
        "earnings per share",
        "basic earnings per share",
        "diluted earnings per share",
        "earnings per equity share - basic and diluted (₹)",
        "eps",
    ),
    "total_assets": ("total assets",),
    "total_liabilities": ("total liabilities",),
    "total_equity": (
        "total equity",
        "total shareholders' equity",
        "total stockholders' equity",
        "shareholders' funds",
    ),
    "cash_and_cash_equivalents": ("cash and cash equivalents",),
    "total_borrowings": (
        "total borrowings",
        "borrowings",
    ),
}


@dataclass
class KPIExtractionResult:
    metric_key: str
    metric_label: str
    value: Decimal | None
    raw_value: str
    currency: str | None
    unit: str | None
    fiscal_period: str | None
    reporting_basis: str | None
    source_pdf_page: int
    source_printed_page: int | None
    source_section: str | None
    source_text: str
    extraction_method: str
    review_required: bool


def parse_numeric_value(raw_value: str) -> tuple[Decimal | None, bool]:
    """Parse clean financial numbers without guessing corrupted values."""
    raw = raw_value.strip()

    if not raw:
        return None, True

    if any(marker in raw for marker in ("\ufffd", "ï¿½", "Ã¯Â¿Â½", "â–¡", "?")):
        return None, True

    negative = raw.startswith("(") and raw.endswith(")")

    if raw.startswith("(") != raw.endswith(")"):
        return None, True

    if negative:
        raw = raw[1:-1].strip()

    raw = re.sub(
        r"^(?:₹|INR|Rs\.?|\$|USD|€|EUR|£|GBP)\s*",
        "",
        raw,
        flags=re.IGNORECASE,
    )
    raw = re.sub(r"\s*,\s*", ",", raw)

    valid_number = (
        re.fullmatch(r"\d+(?:\.\d+)?", raw)
        or re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw)
        or re.fullmatch(r"\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d+)?", raw)
    )

    if not valid_number:
        return None, True

    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None, True

    return (-value if negative else value), False


def identify_metric(label: str) -> str | None:
    """Identify supported KPIs using conservative OCR label normalization."""
    normalized = re.sub(r"<br\s*/?>", " ", label, flags=re.IGNORECASE)
    normalized = normalized.replace("**", "").replace("`", "")
    normalized = re.sub(r"\s+", " ", normalized.lower()).strip()
    normalized = normalized.rstrip(":.")

    # Remove leading non-letter OCR artifacts.
    normalized = re.sub(r"^[^a-z]+", "", normalized)

    # Repair known split-word OCR patterns.
    normalized = normalized.replace("y ear", "year")
    normalized = normalized.replace("equ ity", "equity")

    # Remove trailing OCR replacement characters.
    normalized = re.sub(r"[\ufffd ]+$", "", normalized).strip()

    for metric_key, aliases in METRIC_ALIASES.items():
        if normalized in aliases:
            return metric_key

        # Handle one isolated leading OCR character.
        without_ocr_prefix = re.sub(r"^[a-z]\s+", "", normalized)

        if without_ocr_prefix in aliases:
            return metric_key

    return None


def parse_markdown_table_row(line: str) -> list[str]:
    """Split a Markdown table row into cleaned cells."""
    if not line.strip().startswith("|"):
        return []

    parts = line.strip().split("|")
    cells = parts[1:-1] if line.strip().endswith("|") else parts[1:]

    cleaned = []

    for cell in cells:
        cell = re.sub(r"<br\s*/?>", " ", cell, flags=re.IGNORECASE)
        cell = re.sub(r"\*\*", "", cell)
        cell = re.sub(r"`", "", cell)
        cell = re.sub(r"\s+", " ", cell).strip()
        cleaned.append(cell)

    return cleaned


def identify_fiscal_period(text: str) -> str | None:
    """Identify a fiscal year from financial table text."""
    normalized = re.sub(r"\s+", " ", text.lower())

    patterns = (
        r"\bfy\s*[- ]?(\d{4})\b",
        r"\byear ended march 31,?\s*(\d{4})\b",
        r"\bas at march 31,?\s*(\d{4})\b",
    )

    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            return f"FY{match.group(1)}"

    return None


def identify_reporting_basis(text: str) -> str | None:
    """Identify reporting basis only when the text is unambiguous."""
    normalized = re.sub(r"\s+", " ", text.lower())

    has_consolidated = "consolidated" in normalized
    has_standalone = "standalone" in normalized

    if has_consolidated and has_standalone:
        return None

    if has_consolidated:
        return "consolidated"

    if has_standalone:
        return "standalone"

    return None


def identify_fiscal_periods(text: str) -> list[str]:
    """Identify all fiscal years present in financial table text."""
    normalized = re.sub(r"\s+", " ", text.lower())

    patterns = (
        r"\bfy\s*[- ]?(\d{4})\b",
        r"\byear ended march 31,?\s*(\d{4})\b",
        r"\bas at march 31,?\s*(\d{4})\b",
    )

    years = []

    for pattern in patterns:
        for match in re.finditer(pattern, normalized):
            period = f"FY{match.group(1)}"

            if period not in years:
                years.append(period)

    return years


def identify_currency_and_unit(text: str) -> tuple[str | None, str | None]:
    """Identify currency and reporting unit from explicit source evidence."""
    normalized = text.lower()

    currency = None
    unit = None

    if any(
        marker in normalized
        for marker in ("₹", "â‚¹", "Ã¢â€šÂ¹", "inr", "rs.", "rupee")
    ) or re.search(r"(?:\bin|\()\s*`\s*(?:crores?|lakhs?)\b", normalized):
        currency = "INR"
    elif "usd" in normalized:
        currency = "USD"
    elif any(marker in normalized for marker in ("€", "â‚¬", "Ã¢â€šÂ¬", "eur")):
        currency = "EUR"
    elif any(marker in normalized for marker in ("£", "Â£", "Ã‚Â£", "gbp")):
        currency = "GBP"

    unit_patterns = (
        (r"\bcrores?\b", "crore"),
        (r"\blakhs?\b", "lakh"),
        (r"\bmillions?\b", "million"),
        (r"\bbillions?\b", "billion"),
        (r"\bthousands?\b", "thousand"),
    )

    for pattern, detected_unit in unit_patterns:
        if re.search(pattern, normalized):
            unit = detected_unit
            break

    return currency, unit


def identify_table_period_columns(
    header_cells: list[str],
) -> dict[int, str]:
    """Map financial table column indexes to fiscal periods."""
    period_columns = {}

    combined_context = " ".join(header_cells).lower()
    combined_context = re.sub(r"\s+", " ", combined_context)

    has_split_year_header = (
        any(
            phrase in combined_context
            for phrase in (
                "year ended",
                "as at",
                "as on",
                "fiscal",
                "fy",
            )
        )
        or (
            re.search(r"\bmar(?:ch)?\b", combined_context) is not None
            and re.search(r"\b31(?:st)?\b", combined_context) is not None
        )
    )

    for index, cell in enumerate(header_cells):
        normalized = re.sub(r"\s+", "", cell.lower())

        # Match FY2024-25 or FY2025 or FY-2025
        fy_range_match = re.search(r"fy-?(?:20)?\d{2}[-–](\d{2})", normalized)
        if fy_range_match:
            period_columns[index] = f"FY20{fy_range_match.group(1)}"
            continue

        match = re.search(r"fy-?(\d{4})", normalized)
        if not match:
            short_fy = re.search(r"fy-?(\d{2})(?!\d)", normalized)
            if short_fy:
                period_columns[index] = f"FY20{short_fy.group(1)}"
                continue

        if not match:
            range_match = re.search(r"(?<!\d)20\d{2}[-–](\d{2})(?!\d)", normalized)
            if range_match:
                period_columns[index] = f"FY20{range_match.group(1)}"
                continue

        if not match:
            match = re.search(
                r"(?:asat|ason|yearended|ended)?(?:31(?:st)?)?march(?:31(?:st)?)?,?(\d{4})",
                normalized,
            )

        if not match:
            match = re.search(r"31[./-]03[./-](\d{4})", normalized)

        if match:
            period_columns[index] = f"FY{match.group(1)}"
            continue

        if has_split_year_header:
            year_match = re.search(
                r"(?<!\d)(?:19|20)\d{2}(?!\d)",
                cell,
            )

            if year_match:
                period_columns[index] = f"FY{year_match.group()}"

    return period_columns


def extract_kpi_row(
    cells: list[str],
    period_columns: dict[int, str],
    basis_columns: dict[int, str] | None = None,
) -> dict | None:
    """Extract KPI values mapped to fiscal periods and reporting bases."""
    if not cells:
        return None

    metric_label = cells[0].strip()
    metric_key = identify_metric(metric_label)

    if not metric_key:
        return None

    values = {}

    for column_index, fiscal_period in period_columns.items():
        if column_index >= len(cells):
            continue

        raw_value = cells[column_index].strip()
        value, review_required = parse_numeric_value(raw_value)

        reporting_basis = basis_columns.get(column_index) if basis_columns else None

        value_key = (
            f"{reporting_basis}:{fiscal_period}" if reporting_basis else fiscal_period
        )

        values[value_key] = {
            "value": value,
            "raw_value": raw_value,
            "review_required": review_required,
            "reporting_basis": reporting_basis,
            "fiscal_period": fiscal_period,
        }

    if not values:
        return None

    return {
        "metric_key": metric_key,
        "metric_label": metric_label,
        "values": values,
    }


def combine_table_header_rows(
    header_rows: list[list[str]],
) -> list[str]:
    """Combine multi-row Markdown headers while preserving column positions."""
    if not header_rows:
        return []

    column_count = max(len(row) for row in header_rows)
    combined = []

    for column_index in range(column_count):
        parts = []

        for row in header_rows:
            if column_index < len(row):
                cell = row[column_index].strip()

                if cell and cell not in parts:
                    parts.append(cell)

        combined.append(" ".join(parts))

    return combined


def identify_reporting_basis_columns(
    header_rows: list[list[str]],
) -> dict[int, str]:
    """Map financial value columns to standalone or consolidated basis."""
    if not header_rows:
        return {}

    basis_row = header_rows[0]

    normalized_cells = [re.sub(r"[^a-z]", "", cell.lower()) for cell in basis_row]

    combined = ""
    positions = []

    for index, cell in enumerate(normalized_cells):
        combined += cell
        positions.extend([index] * len(cell))

    matches = list(re.finditer(r"standalone|consolidated|consolidate", combined))

    result = {}

    for match_index, match in enumerate(matches):
        basis = "standalone" if match.group() == "standalone" else "consolidated"
        start_column = positions[match.start()]

        if match_index + 1 < len(matches):
            end_column = positions[matches[match_index + 1].start()]
        else:
            end_column = len(basis_row)

        for column_index in range(start_column, end_column):
            if column_index > 0:
                result[column_index] = basis

    return result


def map_financial_table_headers(
    header_rows: list[list[str]],
) -> dict[str, dict[int, str]]:
    """Map fiscal periods and reporting bases from multi-row headers."""
    if not header_rows:
        return {
            "period_columns": {},
            "basis_columns": {},
        }

    combined_headers = combine_table_header_rows(header_rows)

    return {
        "period_columns": identify_table_period_columns(combined_headers),
        "basis_columns": identify_reporting_basis_columns(header_rows),
    }


STATEMENT_HEADING_KEYWORDS = (
    "statement of profit and loss",
    "statements of profit and loss",
    "statement of income",
    "income statement",
    "statement of operations",
    "profit and loss account",
    "balance sheet",
    "statement of financial position",
)


def _is_financial_statement_heading(line: str) -> bool:
    """Return True if a non-table line looks like a financial statement title."""
    stripped = line.strip()
    if not stripped or stripped.startswith("|") or len(stripped) > 140:
        return False

    cleaned = re.sub(r"^[#*\s`]+|[*\s`:]+$", "", stripped)
    compact = re.sub(r"\s+", "", cleaned.lower())

    if "contd" in compact:
        return False

    return any(
        keyword.replace(" ", "") in compact
        for keyword in STATEMENT_HEADING_KEYWORDS
    )


def _clean_metric_label(label: str) -> str:
    """Normalize a raw extracted metric label for clean display."""
    cleaned = re.sub(r"<br\s*/?>", " ", label, flags=re.IGNORECASE)
    cleaned = cleaned.replace("**", "").replace("`", "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"^[a-z]\s+(?=[A-Z]{2,})", "", cleaned)
    cleaned = re.sub(r"\bY\s+EAR\b", "YEAR", cleaned)
    cleaned = re.sub(r"\by\s+ear\b", "year", cleaned)
    return cleaned


def extract_financial_kpis(
    pages: list[PageExtraction],
) -> list[KPIExtractionResult]:
    """Extract supported company-level P&L and Balance Sheet KPIs from PDF pages."""
    results: list[KPIExtractionResult] = []

    for page in pages:
        lines = page.text.splitlines()

        heading_indices = [
            index
            for index, line in enumerate(lines)
            if _is_financial_statement_heading(line)
        ]

        if not heading_indices:
            continue

        for pos_idx, heading_index in enumerate(heading_indices):
            next_heading = (
                heading_indices[pos_idx + 1]
                if pos_idx + 1 < len(heading_indices)
                else len(lines)
            )

            table_lines = []
            table_started = False

            for line in lines[heading_index + 1 : next_heading]:
                if line.strip().startswith("|"):
                    table_started = True
                    table_lines.append(line)
                elif table_started and line.strip():
                    break

            if not table_lines:
                continue

            header_rows = []
            data_rows = []

            for line in table_lines:
                cells = parse_markdown_table_row(line)

                if not cells:
                    continue

                if all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells):
                    continue

                if identify_metric(cells[0]):
                    data_rows.append((cells, line))
                elif not data_rows:
                    header_rows.append(cells)

            header_map = map_financial_table_headers(header_rows)
            period_columns = header_map["period_columns"]

            if not period_columns:
                continue

            header_context = " ".join(" | ".join(row) for row in header_rows)
            page_context = " ".join(
                lines[max(0, heading_index - 5) : min(len(lines), heading_index + 12)]
            )

            context_basis = (
                identify_reporting_basis(lines[heading_index])
                or identify_reporting_basis(page.section or "")
                or identify_reporting_basis(page_context)
                or identify_reporting_basis(page.text)
            )
            basis_columns = header_map["basis_columns"]

            if not basis_columns and context_basis:
                basis_columns = {
                    index: context_basis for index in period_columns
                }

            currency, unit = identify_currency_and_unit(
                f"{page_context} {header_context}"
            )

            for cells, original_line in data_rows:
                extracted = extract_kpi_row(
                    cells,
                    period_columns,
                    basis_columns,
                )

                if not extracted:
                    continue

                metric_key = extracted["metric_key"]
                metric_label = _clean_metric_label(extracted["metric_label"])

                for item in extracted["values"].values():
                    raw_value = item["raw_value"]
                    value = item["value"]

                    results.append(
                        KPIExtractionResult(
                            metric_key=metric_key,
                            metric_label=metric_label,
                            value=value,
                            raw_value=raw_value,
                            currency=currency,
                            unit=(
                                "per share"
                                if metric_key == "earnings_per_share"
                                else unit
                            ),
                            fiscal_period=item["fiscal_period"],
                            reporting_basis=(
                                item["reporting_basis"] or context_basis
                            ),
                            source_pdf_page=page.pdf_page,
                            source_printed_page=page.printed_page,
                            source_section=page.section,
                            source_text=f"{header_context}\n{original_line}",
                            extraction_method="deterministic",
                            review_required=item["review_required"],
                        )
                    )

    return results
