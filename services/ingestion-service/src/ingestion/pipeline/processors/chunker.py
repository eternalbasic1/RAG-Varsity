"""
Chunker — ported from the canonical
src/chunking/chunker.py in the reference project.

Provides:
  merge_elements(text_elements, table_elements) -> list[dict]
  chunk_elements(elements, chunk_size=500, overlap=100) -> list[dict]
"""


def merge_elements(text_elements: list[dict], table_elements: list[dict]) -> list[dict]:
    """
    Merge text and table element lists, then sort by page number.

    Table element content is expected to be a list of row strings;
    they are joined into a single space-separated string.
    """
    merged: list[dict] = []

    for el in text_elements:
        merged.append(
            {
                "type": el["type"],
                "content": el["content"],
                "page": el["page"],
            }
        )

    for table in table_elements:
        content = table["content"]
        # content may be a list of row strings (from table_processor) or a plain string
        if isinstance(content, list):
            content = " ".join(content)
        merged.append(
            {
                "type": "table",
                "content": content,
                "page": table["page"],
            }
        )

    # Sort by page — critical for reading order
    merged.sort(key=lambda x: x["page"])
    return merged


def chunk_elements(
    elements: list[dict],
    chunk_size: int = 500,
    overlap: int = 100,
) -> list[dict]:
    """
    Slide a window over elements and produce fixed-size text chunks.

    Flushing rules:
      - Title element encountered  → flush current chunk, start fresh
      - Page boundary crossed      → flush current chunk, start fresh
      - Accumulated text >= chunk_size → emit chunk, carry overlap forward
    Very short chunks (< 20 chars after stripping) are discarded.
    """
    chunks: list[dict] = []
    current_chunk = ""
    current_page: int | None = None

    for el in elements:
        text = str(el["content"]).strip()

        if not text:
            continue

        # Title → flush before processing this element
        if el.get("type") == "Title":
            if current_chunk:
                chunks.append({"content": current_chunk.strip(), "page": current_page})
                current_chunk = ""

        # Page change → flush
        if current_page is not None and el["page"] != current_page:
            if current_chunk:
                chunks.append({"content": current_chunk.strip(), "page": current_page})
                current_chunk = ""

        current_page = el["page"]

        # Accumulate or emit — handle elements that are themselves longer than chunk_size
        remaining = text
        while remaining:
            space_left = chunk_size - len(current_chunk)
            if len(remaining) < space_left:
                # Fits entirely
                current_chunk += " " + remaining
                remaining = ""
            else:
                # Take as much as fits, emit, carry overlap
                take = remaining[:space_left].strip()
                current_chunk = (current_chunk + " " + take).strip()
                if current_chunk:
                    chunks.append({"content": current_chunk, "page": current_page})
                current_chunk = current_chunk[-overlap:]
                remaining = remaining[space_left:].strip()

    # Flush remaining
    if current_chunk:
        chunks.append({"content": current_chunk.strip(), "page": current_page})

    # Filter out very short / empty chunks
    chunks = [c for c in chunks if len(c["content"]) >= 20]

    return chunks
