from typing import Any


def normalize_elements(elements: list[Any]) -> list[dict]:
    normalized: list[dict] = []
    title_buffer = ""
    title_page = 0

    for el in elements:
        text = el.text.strip() if el.text else ""

        if len(text) < 3:
            continue

        page = el.metadata.page_number or 0

        if el.category == "Title":
            title_buffer += " " + text
            title_page = page
            continue
        else:
            if title_buffer:
                normalized.append(
                    {"type": "Title", "content": title_buffer.strip(), "page": title_page}
                )
                title_buffer = ""
                title_page = 0

        normalized.append({"type": el.category, "content": text, "page": page})

    if title_buffer:
        normalized.append(
            {"type": "Title", "content": title_buffer.strip(), "page": title_page}
        )

    return normalized
