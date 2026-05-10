from typing import Any


def normalize_elements(elements: list[Any]) -> list[dict]:
    """
    Normalize raw unstructured elements into dicts.

    - Filters elements with fewer than 3 characters.
    - Buffers consecutive Title elements, flushing them as a single
      merged Title when a non-Title element is encountered.
    - Returns a list of {"type", "content", "page"} dicts.
    """
    normalized: list[dict] = []
    buffer = ""

    for el in elements:
        text = el.text.strip() if el.text else ""

        # Skip garbage / too-short elements
        if len(text) < 3:
            continue

        # Merge consecutive titles into the buffer
        if el.category == "Title":
            buffer += " " + text
            continue
        else:
            if buffer:
                normalized.append(
                    {
                        "type": "Title",
                        "content": buffer.strip(),
                        "page": el.metadata.page_number,
                    }
                )
                buffer = ""

        normalized.append(
            {
                "type": el.category,
                "content": text,
                "page": el.metadata.page_number,
            }
        )

    return normalized
