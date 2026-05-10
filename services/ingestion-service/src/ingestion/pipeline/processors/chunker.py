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
                "type": "Table",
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
    def _tokens_len(tokens: list[str]) -> int:
        """Content chars + one space between each adjacent pair of tokens."""
        return sum(len(t) for t in tokens) + max(0, len(tokens) - 1)

    def _flush(tokens: list[str], page: int | None) -> dict:
        return {"content": " ".join(tokens), "page": page}

    chunks: list[dict] = []
    current_tokens: list[str] = []
    current_page: int | None = None

    for el in elements:
        text = str(el["content"]).strip()

        if not text:
            continue

        # Title → flush before processing this element
        if el.get("type") == "Title":
            if current_tokens:
                chunks.append(_flush(current_tokens, current_page))
                current_tokens = []

        # Page change → flush
        if current_page is not None and el["page"] != current_page:
            if current_tokens:
                chunks.append(_flush(current_tokens, current_page))
                current_tokens = []

        current_page = el["page"]

        # Accumulate or emit — handle elements that are themselves longer than chunk_size
        remaining = text
        while remaining:
            current_len = _tokens_len(current_tokens)
            # +1 for the space that would be added before remaining
            space_left = chunk_size - current_len - (1 if current_tokens else 0)
            if len(remaining) <= space_left:
                # Fits entirely
                current_tokens.append(remaining)
                remaining = ""
            else:
                # Take as much as fits, emit, carry overlap
                take = remaining[:space_left].strip()
                if take:
                    current_tokens.append(take)
                if current_tokens:
                    chunks.append(_flush(current_tokens, current_page))
                # Carry overlap: reconstruct the tail of the joined string
                joined = " ".join(current_tokens)
                overlap_text = joined[-overlap:].strip()
                current_tokens = [overlap_text] if overlap_text else []
                remaining = remaining[space_left:].strip()

    # Flush remaining
    if current_tokens:
        chunks.append(_flush(current_tokens, current_page))

    # Filter out very short / empty chunks
    chunks = [c for c in chunks if len(c["content"]) >= 20]

    return chunks
