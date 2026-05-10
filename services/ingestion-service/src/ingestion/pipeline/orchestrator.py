import uuid
from typing import Optional

from shared_contracts.documents import DocumentChunk, IngestionJob, ProcessingStage
from shared_contracts.interfaces import VectorStoreProvider

from .loaders.pdf_loader import PDFLoader
from .loaders.table_loader import TableLoader
from .processors.normalizer import normalize_elements
from .processors.classifier import classify_elements
from .processors.table_processor import process_tables
from .processors.chunker import merge_elements, chunk_elements
from .embedder.sentence_transformer import SentenceTransformerEmbedder
from ..providers.azure_vector_store import AzureVectorStore


class IngestionPipeline:
    def __init__(
        self,
        azure_endpoint: str = "",
        azure_key: str = "",
        index: str = "rag-index",
        model_name: str = "all-MiniLM-L6-v2",
        chunk_size: int = 500,
        overlap: int = 100,
        enable_table_extraction: bool = True,
        vector_store_override: Optional[VectorStoreProvider] = None,
    ) -> None:
        self._pdf_loader = PDFLoader()
        self._table_loader = TableLoader()
        self._embedder = SentenceTransformerEmbedder(model_name)
        self._chunk_size = chunk_size
        self._overlap = overlap
        self._enable_tables = enable_table_extraction
        self._vector_store: VectorStoreProvider = vector_store_override or AzureVectorStore(
            azure_endpoint, azure_key, index
        )

    async def run(self, file_path: str, filename: str) -> IngestionJob:
        document_id = str(uuid.uuid4())
        job = IngestionJob(filename=filename)

        try:
            job.stage = ProcessingStage.PARSING
            elements = self._pdf_loader.load(file_path)
            normalized = normalize_elements(elements)
            classified = classify_elements(normalized)

            raw_tables: list[dict] = []
            if self._enable_tables:
                try:
                    raw_tables = self._table_loader.extract(file_path)
                    raw_tables = process_tables(raw_tables)
                except Exception:
                    pass  # table extraction is best-effort

            job.stage = ProcessingStage.CHUNKING
            merged = merge_elements(classified["text"], raw_tables)
            raw_chunks = chunk_elements(merged, self._chunk_size, self._overlap)

            job.stage = ProcessingStage.EMBEDDING
            texts = [c["content"] for c in raw_chunks]
            embeddings = await self._embedder.embed_texts(texts)

            chunks = [
                DocumentChunk(
                    content=c["content"],
                    page=c["page"] if c["page"] is not None else 0,
                    document_id=document_id,
                    embedding=emb,
                )
                for c, emb in zip(raw_chunks, embeddings)
            ]

            job.stage = ProcessingStage.INDEXING
            await self._vector_store.upload(chunks)

            job.stage = ProcessingStage.COMPLETED
            job.chunks_count = len(chunks)
        except Exception as exc:
            job.stage = ProcessingStage.FAILED
            job.error = str(exc)
            raise

        return job
