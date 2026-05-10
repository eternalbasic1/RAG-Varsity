from ingestion.pipeline.processors.classifier import classify_elements


def test_classifies_text():
    elements = [{"type": "NarrativeText", "content": "body", "page": 1}]
    result = classify_elements(elements)
    assert len(result["text"]) == 1
    assert result["tables"] == []


def test_classifies_table():
    elements = [{"type": "Table", "content": "| col |", "page": 1}]
    result = classify_elements(elements)
    assert len(result["tables"]) == 1


def test_classifies_image():
    elements = [{"type": "Image", "content": "img", "page": 1}]
    result = classify_elements(elements)
    assert len(result["images"]) == 1
