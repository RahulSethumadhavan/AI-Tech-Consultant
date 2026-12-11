"""Knowledge Brain services: crawling, parsing, embeddings, hybrid retrieval, ingestion, and RAG."""

from app.services.knowledge.crawler import (
    CrawledDocument,
    CrawlResult,
    FailedCrawlItem,
    WebCrawler,
    parse_sitemap_xml,
    validate_crawl_url,
)
from app.services.knowledge.embedder import (
    SUPPORTED_EMBEDDING_MODELS,
    LocalEmbedder,
    get_embedder,
    reindex_chunks,
)
from app.services.knowledge.ingestion import (
    IngestionPipeline,
    ingest_uploaded_file,
    ingest_url,
    run_scheduled_ingestion,
)
from app.services.knowledge.parser import (
    ParsedDocument,
    ParsedPage,
    TextChunk,
    chunk_pages,
    chunk_text,
    clean_text,
    parse_document,
)
from app.services.knowledge.rag import (
    KnowledgeRAGService,
    RAGAnswerResult,
    answer_knowledge_query,
    wrap_untrusted_evidence,
)
from app.services.knowledge.retrieval import (
    RetrievedEvidence,
    reciprocal_rank_fusion,
    retrieve_evidence,
)

__all__ = [
    "CrawledDocument",
    "CrawlResult",
    "FailedCrawlItem",
    "WebCrawler",
    "parse_sitemap_xml",
    "validate_crawl_url",
    "SUPPORTED_EMBEDDING_MODELS",
    "LocalEmbedder",
    "get_embedder",
    "reindex_chunks",
    "ParsedDocument",
    "ParsedPage",
    "TextChunk",
    "chunk_pages",
    "chunk_text",
    "clean_text",
    "parse_document",
    "RetrievedEvidence",
    "reciprocal_rank_fusion",
    "retrieve_evidence",
    "IngestionPipeline",
    "ingest_uploaded_file",
    "ingest_url",
    "run_scheduled_ingestion",
    "KnowledgeRAGService",
    "RAGAnswerResult",
    "answer_knowledge_query",
    "wrap_untrusted_evidence",
]
