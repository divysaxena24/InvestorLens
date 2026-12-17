
from app.ingestion.company_extractor import extract_company_identity
from app.ingestion.models import PageExtraction


def test_extract_listed_entity_name_and_pdf_page():
    pages = [
        PageExtraction(
            pdf_page=129,
            text="- **Name of the Listed Entity** : Tata Consultancy Services Limited (TCS)",
        )
    ]

    result = extract_company_identity(pages)

    assert result.company_name == "Tata Consultancy Services Limited (TCS)"
    assert result.source_pdf_page == 129
    assert result.ambiguous is False


def test_higher_priority_label_wins():
    pages = [
        PageExtraction(
            pdf_page=10,
            text="Company Name: Wrong Company Limited",
        ),
        PageExtraction(
            pdf_page=129,
            text="Name of the Listed Entity: Tata Consultancy Services Limited",
        ),
    ]

    result = extract_company_identity(pages)

    assert result.company_name == "Tata Consultancy Services Limited"
    assert result.source_pdf_page == 129


def test_conflicting_names_at_same_priority_are_ambiguous():
    pages = [
        PageExtraction(
            pdf_page=10,
            text="Name of the Listed Entity: Company A Limited",
        ),
        PageExtraction(
            pdf_page=20,
            text="Name of the Listed Entity: Company B Limited",
        ),
    ]

    result = extract_company_identity(pages)

    assert result.company_name is None
    assert result.source_pdf_page is None
    assert result.ambiguous is True


def test_missing_identity_label_returns_no_company():
    pages = [
        PageExtraction(
            pdf_page=1,
            text="Tata Consultancy Services Limited Annual Report 2025",
        )
    ]

    result = extract_company_identity(pages)

    assert result.company_name is None
    assert result.source_pdf_page is None
    assert result.ambiguous is False


def test_company_name_label_is_supported():
    pages = [
        PageExtraction(
            pdf_page=5,
            text="Name of the Company: Example Technologies Limited",
        )
    ]

    result = extract_company_identity(pages)

    assert result.company_name == "Example Technologies Limited"
    assert result.source_pdf_page == 5
