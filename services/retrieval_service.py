import os
import re
from functools import lru_cache
from io import BytesIO

import chromadb
import jieba
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from rank_bm25 import BM25Plus

TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*|[\u4e00-\u9fff]+")
SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    separators=["\n\n", "\n", "。", "；", " ", ""],
)

@lru_cache(maxsize=1)
def get_embedder():
    return HuggingFaceEmbeddings(
        model_name=os.environ["RAG_EMBED_MODEL"],
        model_kwargs={"device": "cpu"},
    )

@lru_cache(maxsize=1)
def get_collection():
    client = chromadb.PersistentClient(
        path=os.getenv("RAG_CHROMA_DIR", "data/interview_chroma"),
    )
    return client.get_or_create_collection(
        name="interview_pdf_chunks_v1",
        embedding_function=None,
        metadata={"hnsw:space": "cosine"}
    )

def tokenize(text: str) -> list[str]:
    tokens = []
    for token in TOKEN_PATTERN.findall(text.lower()):
        if token.isascii():
            tokens.append(token)
        else:
            tokens.extend(jieba.cut(token))
    return tokens

def index_pdf(raw: bytes, *, conversation_id: str, document_id: str) -> int:
    reader = PdfReader(BytesIO(raw))
    if reader.is_encrypted:
        raise ValueError("暂不支持加密 PDF")
    if len(reader.pages) > 60:
        raise ValueError("PDF 最多支持 60 页")

    texts, ids, metadata = [], [], []
    for page_number, page in enumerate(reader.pages, start=1):
        content = (page.extract_text() or "").strip()
        for position, chunk in enumerate(SPLITTER.split_text(content)):
            ids.append(f"{document_id}:{page_number}:{position}")
            texts.append(chunk)
            metadata.append({
                "conversation_id": conversation_id,
                "document_id": document_id,
                "page": page_number,
            })
            if len(texts) > 400:
                raise ValueError("PDF 切块超过 400 个，请拆分文件")

    if not texts:
        raise ValueError("没有提取到文字，扫描版 PDF 需要先做 OCR")

    vectors = get_embedder().embed_documents(texts)
    get_collection().upsert(
        ids=ids, documents=texts, metadatas=metadata, embeddings=vectors,
    )
    return len(texts)

def retrieve(
    question: str,
    *,
    conversation_id: str,
    document_names: dict[str, str],
    top_k: int = 4,
) -> list[dict]:
    if not question.strip() or not document_names or top_k < 1:
        return []

    # document_names 来自后端校验通过的文档记录。
    where = {
        "$and": [
            {"conversation_id": conversation_id},
            {"document_id": {"$in": list(document_names)}},
        ],
    }
    collection = get_collection()

    # BM25 候选语料只包含当前面试选中的 PDF。
    rows = collection.get(where=where, include=["documents", "metadatas"])
    if not rows["ids"]:
        return []

    chunks = {
        chunk_id: (content, meta)
        for chunk_id, content, meta in zip(
            rows["ids"], rows["documents"], rows["metadatas"]
        )
    }
    candidate_k = min(12, len(chunks))

    # 向量召回也在 Chroma 内部先过滤，再取 Top K。
    vector_result = collection.query(
        query_embeddings=[get_embedder().embed_query(question)],
        where=where,
        n_results=candidate_k,
        include=["distances"],
    )
    vector_rank = vector_result["ids"][0]

    query_tokens = tokenize(question)
    query_terms = set(query_tokens)
    corpus = [tokenize(content) for content, _ in chunks.values()]
    bm25_rank = []
    if query_terms and any(corpus):
        scores = BM25Plus(corpus).get_scores(query_tokens)
        # 无共同词项的片段不参加 BM25 排名。
        hits = [
            (chunk_id, float(score))
            for chunk_id, tokens, score in zip(chunks, corpus, scores)
            if query_terms.intersection(tokens)
        ]
        hits.sort(key=lambda item: (-item[1], item[0]))
        bm25_rank = [chunk_id for chunk_id, _ in hits[:candidate_k]]

    # RRF 融合的是名次，BM25 分数与向量距离不直接相加。
    fused = {}
    for weight, ranking in [(0.8, vector_rank), (0.2, bm25_rank)]:
        for rank, chunk_id in enumerate(ranking, start=1):
            if chunk_id in chunks:
                fused[chunk_id] = fused.get(chunk_id, 0) + weight / (60 + rank)

    ranked_ids = sorted(fused, key=lambda chunk_id: (-fused[chunk_id], chunk_id))
    evidence = []
    for chunk_id in ranked_ids[:top_k]:
        content, meta = chunks[chunk_id]
        evidence.append({
            "chunk_id": chunk_id,
            "document_id": meta["document_id"],
            "document_name": document_names[meta["document_id"]],
            "page": meta["page"],
            "text": content,
        })
    return evidence