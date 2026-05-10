from ingestion.pipeline.processors.chunker import chunk_elements, merge_elements


def test_chunks_long_text():
    elements = [{"type": "NarrativeText", "content": "word " * 200, "page": 1}]
    chunks = chunk_elements(elements, chunk_size=500, overlap=100)
    assert len(chunks) >= 2
    for c in chunks:
        assert "content" in c and "page" in c


def test_flushes_on_title():
    elements = [
        {"type": "NarrativeText", "content": "body text " * 20, "page": 1},
        {"type": "Title", "content": "New Section", "page": 2},
        {"type": "NarrativeText", "content": "after title content here", "page": 2},
    ]
    chunks = chunk_elements(elements, chunk_size=500, overlap=100)
    pages = [c["page"] for c in chunks]
    assert 1 in pages and 2 in pages


def test_merge_combines_and_sorts():
    text = [{"type": "NarrativeText", "content": "body", "page": 2}]
    tables = [{"type": "Table", "content": "row data", "page": 1}]
    merged = merge_elements(text, tables)
    assert len(merged) == 2
    assert merged[0]["page"] == 1  # sorted by page
