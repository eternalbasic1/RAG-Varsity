"""
Table processor — ported from
src/processors/table_processor.py in the reference project.

Converts table markdown / content strings into semantic row descriptions,
filtering out empty or trivially small tables.
"""
import re

_SEPARATOR_RE = re.compile(r'^[\s|:\-]+$')


def process_tables(tables: list[dict]) -> list[dict]:
    """
    Process a list of table dicts (each with at least "content" and "page").

    Each table's content is parsed line-by-line:
      - Separator rows ("---") and empty lines are skipped.
      - Numeric-only rows are skipped.
      - Rows with < 5 total characters are skipped.
      - Rows with 2+ cells become "col0 refers to col1" descriptions.
      - Single-cell rows are kept as-is.

    Tables that produce zero valid rows are dropped entirely.
    """
    processed: list[dict] = []

    for table in tables:
        content = table.get("content")
        rows: list[str] = []

        if isinstance(content, str):
            lines = content.split("\n")

            for line in lines:
                line = line.strip()

                # Skip empty lines and markdown separator rows
                if not line or _SEPARATOR_RE.match(line):
                    continue

                cells = [c.strip() for c in line.split("|") if c.strip()]

                # Skip numeric-only rows (e.g. pure data without headers)
                if all(c.replace(".", "").isdigit() for c in cells):
                    continue

                # Skip tiny / junk rows
                if len(" ".join(cells)) < 5:
                    continue

                if len(cells) >= 2:
                    rows.append(f"{cells[0]} refers to {cells[1]}")
                elif len(cells) == 1:
                    rows.append(cells[0])

        # Drop empty tables
        if not rows:
            continue

        processed.append(
            {
                "type": "table",
                "content": rows,
                "page": table.get("page"),
                "source": table.get("source", ""),
            }
        )

    return processed
