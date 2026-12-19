from decimal import Decimal

import pytest

from app.ingestion.kpi_extractor import (
    combine_table_header_rows,
    extract_financial_kpis,
    extract_kpi_row,
    identify_currency_and_unit,
    identify_fiscal_period,
    identify_fiscal_periods,
    identify_metric,
    identify_reporting_basis,
    identify_reporting_basis_columns,
    identify_table_period_columns,
    map_financial_table_headers,
    parse_markdown_table_row,
    parse_numeric_value,
)
from app.ingestion.models import PageExtraction


@pytest.mark.parametrize(
    ("raw", "expected", "review"),
    [
        ("255,324", Decimal(255324), False),
        ("1, 93, 955", Decimal(193955), False),
        ("2,55,324", Decimal(255324), False),
        ("(12,450)", Decimal(-12450), False),
        ("125.75", Decimal("125.75"), False),
        ("2,55,32 ", None, True),
        ("N/A", None, True),
        ("1 2", None, True),
        ("25,5", None, True),
        ("", None, True),
    ],
)
def test_parse_numeric_value(raw, expected, review):
    value, review_required = parse_numeric_value(raw)

    assert value == expected
    assert review_required is review


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Revenue from operations", "revenue_from_operations"),
        ("TOTAL EXPENSES", "total_expenses"),
        ("EBIT", None),
        ("Profit Before Tax", "profit_before_tax"),
        ("Profit for the year", "profit_after_tax"),
        ("Earnings per share", "earnings_per_share"),
        ("Total assets", "total_assets"),
        ("Total liabilities", "total_liabilities"),
        ("Cash and cash equivalents", "cash_and_cash_equivalents"),
        ("Total borrowings", "total_borrowings"),
        ("Random financial text", None),
    ],
)
def test_identify_metric(label, expected):
    assert identify_metric(label) == expected


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            "|Revenue from operations|255,324|240,893|",
            ["Revenue from operations", "255,324", "240,893"],
        ),
        (
            "|**TOTAL ASSETS**||**1, 59, 629**|**1, 46, 449**|",
            ["TOTAL ASSETS", "", "1, 59, 629", "1, 46, 449"],
        ),
        (
            "|FY 2025<br>Amount|FY 2024|",
            ["FY 2025 Amount", "FY 2024"],
        ),
        (
            "This is not a table row",
            [],
        ),
    ],
)
def test_parse_markdown_table_row(line, expected):
    assert parse_markdown_table_row(line) == expected


def test_parse_numeric_value_rejects_ocr_corruption():
    value, review_required = parse_numeric_value("1,5ï¿½6")

    assert value is None
    assert review_required is True


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("FY 2025", "FY2025"),
        ("FY-2024", "FY2024"),
        ("Year ended March 31, 2025", "FY2025"),
        ("As at March 31, 2024", "FY2024"),
        ("No fiscal year mentioned", None),
    ],
)
def test_identify_fiscal_period(text, expected):
    assert identify_fiscal_period(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Consolidated Balance Sheet", "consolidated"),
        ("Standalone Statement of Profit and Loss", "standalone"),
        ("Consolidated and Standalone Financial Results", None),
        ("Financial Statements", None),
    ],
)
def test_identify_reporting_basis(text, expected):
    assert identify_reporting_basis(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "As at March 31, 2025 | As at March 31, 2024",
            ["FY2025", "FY2024"],
        ),
        (
            "FY2025 | FY2024",
            ["FY2025", "FY2024"],
        ),
        (
            "FY2025 | FY2025",
            ["FY2025"],
        ),
        (
            "No period available",
            [],
        ),
    ],
)
def test_identify_fiscal_periods(text, expected):
    assert identify_fiscal_periods(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("(₹ crore)", ("INR", "crore")),
        ("(In ` crore, except equity share data)", ("INR", "crore")),
        ("Revenue ` crore", (None, "crore")),
        ("USD million", ("USD", "million")),
    ],
)
def test_identify_currency_and_unit(text, expected):
    assert identify_currency_and_unit(text) == expected


@pytest.mark.parametrize(
    ("header_cells", "expected"),
    [
        (
            ["", "Note", "As at March 31, 2025", "As at March 31, 2024"],
            {2: "FY2025", 3: "FY2024"},
        ),
        (
            ["Metric", "FY2025", "FY2024"],
            {1: "FY2025", 2: "FY2024"},
        ),
        (
            ["Metric", "Note", "FY2025", "FY2024"],
            {2: "FY2025", 3: "FY2024"},
        ),
        (
            ["Metric", "Note", "Amount"],
            {},
        ),
    ],
)
def test_identify_table_period_columns(header_cells, expected):
    assert identify_table_period_columns(header_cells) == expected


def test_extract_kpi_row_maps_values_to_correct_periods():
    cells = [
        "Total assets",
        "10(a)",
        "1, 59, 629",
        "1, 46, 449",
    ]

    result = extract_kpi_row(
        cells,
        {2: "FY2025", 3: "FY2024"},
    )

    assert result["metric_key"] == "total_assets"
    assert result["values"]["FY2025"]["value"] == Decimal(159629)
    assert result["values"]["FY2024"]["value"] == Decimal(146449)


def test_extract_kpi_row_preserves_multiple_reporting_bases():
    cells = [
        "Total assets",
        "1,59,629",
        "1,46,449",
    ]

    result = extract_kpi_row(
        cells,
        {1: "FY2025", 2: "FY2024"},
        {1: "consolidated", 2: "standalone"},
    )

    assert result["values"]["consolidated:FY2025"]["value"] == Decimal(159629)
    assert result["values"]["standalone:FY2024"]["value"] == Decimal(146449)

    assert result["values"]["consolidated:FY2025"]["reporting_basis"] == "consolidated"
    assert result["values"]["standalone:FY2024"]["fiscal_period"] == "FY2024"


def test_extract_kpi_row_flags_corrupted_value():
    cells = [
        "Cash and cash equivalents",
        "8(c)",
        "8,3ï¿½2",
        "9,016",
    ]

    result = extract_kpi_row(
        cells,
        {2: "FY2025", 3: "FY2024"},
    )

    assert result["values"]["FY2025"]["value"] is None
    assert result["values"]["FY2025"]["review_required"] is True
    assert result["values"]["FY2025"]["raw_value"] == "8,3ï¿½2"
    assert result["values"]["FY2024"]["value"] == Decimal(9016)


def test_extract_kpi_row_skips_unknown_metrics():
    result = extract_kpi_row(
        ["Property, plant and equipment", "10(a)", "10,978", "9,376"],
        {2: "FY2025", 3: "FY2024"},
    )

    assert result is None


@pytest.mark.parametrize(
    ("header_rows", "expected"),
    [
        (
            [
                ["", "Note", "Amount", "Amount"],
                [
                    "",
                    "",
                    "Year ended March 31, 2025",
                    "Year ended March 31, 2024",
                ],
            ],
            [
                "",
                "Note",
                "Amount Year ended March 31, 2025",
                "Amount Year ended March 31, 2024",
            ],
        ),
        (
            [["Metric", "FY2025", "FY2024"]],
            ["Metric", "FY2025", "FY2024"],
        ),
        ([], []),
    ],
)
def test_combine_table_header_rows(header_rows, expected):
    assert combine_table_header_rows(header_rows) == expected


def test_identify_period_columns_with_ocr_spaced_header():
    header_rows = [
        ["", "Note", "(₹ crore)", "(₹ crore)"],
        [
            "",
            "",
            "Y ear en d ed Marc h 31, 2025",
            "Y ear en d ed Marc h 31, 2024",
        ],
    ]

    combined = combine_table_header_rows(header_rows)

    assert identify_table_period_columns(combined) == {
        2: "FY2025",
        3: "FY2024",
    }


def test_identify_eps_from_tcs_annual_report_label():
    label = "Earnings per equity share - Basic and diluted (₹)"

    assert identify_metric(label) == "earnings_per_share"


def test_identify_metric_does_not_match_unrelated_eps_label():
    assert identify_metric("Earnings per equity share growth") is None


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Profit for the year", "profit_after_tax"),
        ("Profit for the period", "profit_after_tax"),
        (
            "Profit attributable to shareholders",
            "profit_attributable_to_owners",
        ),
        (
            "Profit for the year attributable to owners",
            "profit_attributable_to_owners",
        ),
        (
            "Profit attributable to equity shareholders",
            "profit_attributable_to_owners",
        ),
    ],
)
def test_profit_metrics_preserve_semantic_distinction(label, expected):
    assert identify_metric(label) == expected


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Operating profit", "operating_profit"),
        ("Profit from operations", "operating_profit"),
        (
            "Earnings before interest and tax (EBIT) (Before other income)",
            "ebit_before_other_income",
        ),
        (
            "Earnings before interest and tax (EBIT)",
            None,
        ),
    ],
)
def test_ebit_metric_semantics(label, expected):
    assert identify_metric(label) == expected


def test_extract_tcs_profit_and_loss_statement_rows():
    period_columns = {2: "FY2025", 3: "FY2024"}

    expenses = extract_kpi_row(
        ["TOTAL EXPENSES", "19", "1,93,955", "1,82,360"],
        period_columns,
    )

    profit_before_tax = extract_kpi_row(
        ["PROFIT BEFORE TAX", "20", "65,331", "61,997"],
        period_columns,
    )

    profit_for_year = extract_kpi_row(
        ["PROFIT FOR THE YEAR", "21", "48,797", "46,099"],
        period_columns,
    )

    eps = extract_kpi_row(
        [
            "Earnings per equity share - Basic and diluted (₹)",
            "18",
            "13 .19",
            "125.88",
        ],
        period_columns,
    )

    assert expenses["values"]["FY2025"]["value"] == Decimal(193955)
    assert profit_before_tax["values"]["FY2025"]["value"] == Decimal(65331)

    assert profit_for_year["metric_key"] == "profit_after_tax"
    assert profit_for_year["values"]["FY2025"]["value"] == Decimal(48797)

    assert eps["metric_key"] == "earnings_per_share"
    assert eps["values"]["FY2025"]["value"] is None
    assert eps["values"]["FY2025"]["review_required"] is True
    assert eps["values"]["FY2024"]["value"] == Decimal("125.88")


def test_identify_reporting_basis_columns_from_tcs_header():
    header_rows = [
        ["", "Standalone", "", "Consolidated", ""],
        [
            "",
            "FY2025",
            "FY2024",
            "FY2025",
            "FY2024",
        ],
    ]

    assert identify_reporting_basis_columns(header_rows) == {
        1: "standalone",
        2: "standalone",
        3: "consolidated",
        4: "consolidated",
    }


def test_identify_reporting_basis_columns_with_tcs_ocr_header():
    header_rows = [
        [
            "",
            "**Stan d al**",
            "**o n e**",
            "**Co n s o lid a**",
            "**te**",
        ],
        [
            "",
            "FY2025",
            "FY2024",
            "FY2025",
            "FY2024",
        ],
    ]

    assert identify_reporting_basis_columns(header_rows) == {
        1: "standalone",
        2: "standalone",
        3: "consolidated",
        4: "consolidated",
    }


def test_map_financial_table_headers_with_tcs_ocr():
    header_rows = [
        [
            "",
            "**Stan d al**",
            "**o n e**",
            "**Co n s o lid a**",
            "**te**",
        ],
        ["", "FY2025", "FY2024", "FY2025", "FY2024"],
    ]

    result = map_financial_table_headers(header_rows)

    assert result["period_columns"] == {
        1: "FY2025",
        2: "FY2024",
        3: "FY2025",
        4: "FY2024",
    }

    assert result["basis_columns"] == {
        1: "standalone",
        2: "standalone",
        3: "consolidated",
        4: "consolidated",
    }


def test_extract_financial_kpis_from_consolidated_pnl():
    page = PageExtraction(
        pdf_page=180,
        printed_page=179,
        section="Consolidated Financial Statements",
        text="""
# Consolidated Statement of Profit and Loss

|i||dd|(crore)|
|---|---|---|---|
||Note|Year ended March 31, 2025|Year ended March 31, 2024|
|Revenue from operations|12|2,55,32ï¿½|2,ï¿½0,893|
|TOTAL EXPENSES||1, 93, 955|1, 82, 360|
|PROFIT BEFORE TAX||65, 331|61, 997|
""",
    )

    results = extract_financial_kpis([page])

    assert results

    revenue = [item for item in results if item.metric_key == "revenue_from_operations"]

    assert len(revenue) == 2
    assert all(item.reporting_basis == "consolidated" for item in revenue)
    assert all(item.review_required for item in revenue)
    assert all(item.value is None for item in revenue)

    pbt_2025 = next(
        item
        for item in results
        if item.metric_key == "profit_before_tax" and item.fiscal_period == "FY2025"
    )

    assert pbt_2025.value == Decimal(65331)
    assert pbt_2025.reporting_basis == "consolidated"
    assert pbt_2025.source_pdf_page == 180
    assert pbt_2025.source_printed_page == 179

    expenses_2025 = next(
        item
        for item in results
        if item.metric_key == "total_expenses" and item.fiscal_period == "FY2025"
    )

    assert expenses_2025.value == Decimal(193955)


def test_extract_infosys_split_year_headers_and_financial_kpis():
    page = PageExtraction(
        pdf_page=33,
        printed_page=64,
        section="Statutory Reports",
        text="""
(In ₹ crore)

# Statement of Profit and Loss

|**Particulars**|**Standalone**||**Consolidated**|||
|---|---|---|---|---|---|
||**For the year ended March**|**31,**|**For the year ended March**|**31,**|
||**2026**|**2025**|**2026**|**2025**|
|Revenue from operations|1,48,819|1,36,592|1,78,650|1,62,990|
|Total expenses|1,15,200|1,05,712|1,41,272|1,28,566|
|Profit before tax|38,757|35,441|39,995|37,608|
|Profit after tax|29,211|25,568|29,474|26,750|
""",
    )

    results = extract_financial_kpis([page])

    assert results

    revenue = [item for item in results if item.metric_key == "revenue_from_operations"]

    assert len(revenue) == 4
    assert any(
        item.value == Decimal(148819)
        and item.fiscal_period == "FY2026"
        and item.reporting_basis == "standalone"
        for item in revenue
    )
    assert any(
        item.value == Decimal(178650)
        and item.fiscal_period == "FY2026"
        and item.reporting_basis == "consolidated"
        for item in revenue
    )
    assert all(item.currency == "INR" for item in results)
    assert all(item.unit == "crore" for item in results)


def test_extract_balance_sheet_bold_heading_and_diverse_periods():
    page = PageExtraction(
        pdf_page=178,
        printed_page=176,
        section="Consolidated Financial Statements",
        text="""
(in ₹ crore)

**Consolidated Balance Sheet**

|Particulars|As on March 31, 2025|31.03.2024|
|---|---|---|
|Total assets|1,59,629|1,46,449|
|Total liabilities|64,000|58,000|
|Total equity|95,629|88,449|
|Total borrowings|9,392|8,021|
""",
    )

    results = extract_financial_kpis([page])

    assert len(results) == 8
    assets_2025 = next(
        item
        for item in results
        if item.metric_key == "total_assets" and item.fiscal_period == "FY2025"
    )
    assert assets_2025.value == Decimal(159629)
    assert assets_2025.reporting_basis == "consolidated"
    assert assets_2025.currency == "INR"
    assert assets_2025.unit == "crore"

    borrowings_2024 = next(
        item
        for item in results
        if item.metric_key == "total_borrowings" and item.fiscal_period == "FY2024"
    )
    assert borrowings_2024.value == Decimal(8021)


def test_clean_rows_not_poisoned_by_page_review_flag_and_footnote_basis():
    page = PageExtraction(
        pdf_page=181,
        printed_page=179,
        section="Consolidated Financial Statements",
        review_required=True,
        text="""
# Consolidated Statement of Profit and Loss

|Particulars|FY2024-25|FY24|
|---|---|---|
|Revenue from operations|2,55,32ï¿½|2,40,893|
|t PROFIT BEFORE TAX|65,331|61,997|
|PROFIT FOR THE Y EAR|48,797|46,099|

Note: Refer to Standalone Financial Statements for parent company disclosures.
""",
    )

    results = extract_financial_kpis([page])

    rev_2025 = next(
        item
        for item in results
        if item.metric_key == "revenue_from_operations"
        and item.fiscal_period == "FY2025"
    )
    assert rev_2025.value is None
    assert rev_2025.review_required is True
    assert rev_2025.reporting_basis == "consolidated"

    pbt_2025 = next(
        item
        for item in results
        if item.metric_key == "profit_before_tax" and item.fiscal_period == "FY2025"
    )
    assert pbt_2025.value == Decimal(65331)
    assert pbt_2025.review_required is False
    assert pbt_2025.metric_label == "PROFIT BEFORE TAX"
    assert pbt_2025.reporting_basis == "consolidated"

    pat_2024 = next(
        item
        for item in results
        if item.metric_key == "profit_after_tax" and item.fiscal_period == "FY2024"
    )
    assert pat_2024.value == Decimal(46099)
    assert pat_2024.review_required is False
    assert pat_2024.metric_label == "PROFIT FOR THE YEAR"
