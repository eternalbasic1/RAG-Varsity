class TableLoader:
    def extract(self, file_path: str) -> list[dict]:
        try:
            import camelot
        except ImportError as exc:
            raise RuntimeError("camelot-py is required for table extraction") from exc

        tables = camelot.read_pdf(file_path, pages="all", flavor="stream")
        result = []
        for table in tables:
            df = table.df
            if df.shape[0] < 2 or df.shape[1] < 2:
                continue
            if df.isna().sum().sum() > (df.size * 0.5):
                continue
            result.append({
                "type": "Table",
                "content": df.to_markdown(index=False),
                "page": table.page,
            })
        return result
