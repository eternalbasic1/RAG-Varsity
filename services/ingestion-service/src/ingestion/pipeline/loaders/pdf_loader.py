from unstructured.partition.pdf import partition_pdf


class PDFLoader:
    def load(self, file_path: str) -> list:
        return partition_pdf(
            filename=file_path,
            strategy="fast",
            infer_table_structure=True,
            extract_images_in_pdf=False,
        )
