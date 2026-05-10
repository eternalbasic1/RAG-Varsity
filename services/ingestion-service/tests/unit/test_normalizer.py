from ingestion.pipeline.processors.normalizer import normalize_elements


def _el(text, category="NarrativeText", page=1):
    class Meta:
        page_number = page

    class El:
        pass

    e = El()
    e.text = text
    e.category = category
    e.metadata = Meta()
    return e


def test_filters_short_elements():
    result = normalize_elements([_el("ab")])
    assert result == []


def test_normalizes_to_dict():
    result = normalize_elements([_el("hello world", page=2)])
    assert result[0] == {"type": "NarrativeText", "content": "hello world", "page": 2}


def test_buffers_consecutive_titles():
    elements = [_el("Chapter", "Title"), _el("One", "Title"), _el("body text")]
    result = normalize_elements(elements)
    titles = [r for r in result if r["type"] == "Title"]
    assert len(titles) == 1
    assert "Chapter" in titles[0]["content"] and "One" in titles[0]["content"]
