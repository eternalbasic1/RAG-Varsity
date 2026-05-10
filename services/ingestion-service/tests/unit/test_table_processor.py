from ingestion.pipeline.processors.table_processor import process_tables


def test_skips_empty_tables():
    result = process_tables([{"content": "", "page": 1}])
    assert result == []


def test_processes_markdown_table():
    tables = [{"content": "| Name | Age |\n|------|-----|\n| Alice | 30 |", "page": 1}]
    result = process_tables(tables)
    assert len(result) >= 1
    assert result[0].get("page") == 1
