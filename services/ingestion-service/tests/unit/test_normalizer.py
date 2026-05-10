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


def test_flushes_title_buffer_at_eof():
    elements = [_el("Appendix", "Title", page=5), _el("A", "Title", page=5)]
    result = normalize_elements(elements)
    assert len(result) == 1
    assert result[0]["type"] == "Title"
    assert "Appendix" in result[0]["content"] and "A" in result[0]["content"]
    assert result[0]["page"] == 5


def test_title_page_uses_title_element_page():
    elements = [_el("Heading", "Title", page=3), _el("body", page=4)]
    result = normalize_elements(elements)
    title = next(r for r in result if r["type"] == "Title")
    assert title["page"] == 3
