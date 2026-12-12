
from types import SimpleNamespace

from app.llm.citations import (
    build_evidence_context,
    resolve_citation_ids,
)


def make_point(
    content,
    chunk_id,
    page_start,
    page_end,
):
    return SimpleNamespace(
        payload={
            "content": content,
            "document_id": "document-123",
            "chunk_id": chunk_id,
            "page_start": page_start,
            "page_end": page_end,
            "printed_page": None,
            "section": "Financial Results",
            "content_type": "text",
        }
    )


def test_build_evidence_context_preserves_content_and_metadata():
    points = [
        make_point(
            "Revenue was ₹255,324 crore.",
            "chunk-001",
            70,
            70,
        )
    ]

    context, source_map = build_evidence_context(points)

    assert "Revenue was ₹255,324 crore." in context
    assert "[S1]" in context
    assert source_map["S1"].page_start == 70
    assert source_map["S1"].chunk_id == "chunk-001"


def test_invalid_payload_is_skipped():
    points = [
        make_point("Valid evidence.", "chunk-001", 10, 10),
        SimpleNamespace(payload={"content": "Missing metadata"}),
    ]

    context, source_map = build_evidence_context(points)

    assert "Valid evidence." in context
    assert "Missing metadata" not in context
    assert list(source_map) == ["S1"]


def test_citation_resolution_returns_only_known_sources():
    points = [
        make_point("Revenue evidence.", "chunk-001", 70, 70)
    ]

    _, source_map = build_evidence_context(points)

    valid, unknown = resolve_citation_ids(
        "Revenue was reported [S1].",
        source_map,
    )

    assert len(valid) == 1
    assert valid[0].page_start == 70
    assert unknown == []


def test_unknown_citation_is_detected():
    _, source_map = build_evidence_context([])

    valid, unknown = resolve_citation_ids(
        "Revenue was reported [S99].",
        source_map,
    )

    assert valid == []
    assert unknown == ["S99"]



def test_context_respects_total_character_budget():
    points = [
        make_point("A" * 500, "chunk-001", 10, 10),
        make_point("B" * 500, "chunk-002", 11, 11),
    ]

    context, source_map = build_evidence_context(
        points,
        max_chars=700,
    )

    assert len(context) <= 700
    assert len(source_map) >= 1


def test_context_keeps_citation_metadata_for_included_sources():
    points = [
        make_point("Revenue was ₹255,324 crore.", "chunk-001", 70, 70),
        make_point("Profit was ₹48,553 crore.", "chunk-002", 71, 71),
    ]

    context, source_map = build_evidence_context(
        points,
        max_chars=500,
    )

    for source_id, source in source_map.items():
        assert f"[{source_id}]" in context
        assert source.document_id == "document-123"


def test_context_rejects_invalid_character_budget():
    import pytest

    with pytest.raises(ValueError):
        build_evidence_context([], max_chars=0)

