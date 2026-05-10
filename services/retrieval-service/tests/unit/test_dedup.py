from retrieval.services.retrieval_service import deduplicate


def test_removes_duplicate_content():
    results = [
        {"content": "dup", "score": 0.9, "chunk_id": "a", "document_id": "d", "page": 1},
        {"content": "dup", "score": 0.8, "chunk_id": "b", "document_id": "d", "page": 1},
        {"content": "unique", "score": 0.7, "chunk_id": "c", "document_id": "d", "page": 2},
    ]
    assert len(deduplicate(results)) == 2


def test_preserves_insertion_order():
    results = [
        {"content": "first", "score": 0.9, "chunk_id": "a", "document_id": "d", "page": 1},
        {"content": "second", "score": 0.8, "chunk_id": "b", "document_id": "d", "page": 2},
    ]
    deduped = deduplicate(results)
    assert deduped[0]["content"] == "first"
    assert deduped[1]["content"] == "second"


def test_empty_list():
    assert deduplicate([]) == []
