import logging
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from sqlalchemy import select

from api.conversation import require_conversation
from database.init_database import SessionLocal
from database.rag_documents import RagDocument
from services.retrieval_service import index_pdf

# 从你现有的模块导入 SessionLocal、RagDocument、require_conversation。
router = APIRouter(prefix="/api/documents")
logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

@router.get("")
def list_documents(conversation_id: str):
    require_conversation(conversation_id)
    with SessionLocal() as session:
        documents = session.scalars(
            select(RagDocument)
            .where(RagDocument.conversation_id == conversation_id)
            .order_by(RagDocument.name)
        ).all()
        return {"documents": [
            {"id": doc.id, "name": doc.name, "status": doc.status,
             "chunk_count": doc.chunk_count}
            for doc in documents
        ]}

@router.post("", status_code=201)
def upload_document(
    conversation_id: str = Form(...),
    file: UploadFile = File(...),
):
    require_conversation(conversation_id)
    name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1][:255]
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "PDF 不能超过 10 MB")
    if not name.lower().endswith(".pdf") or b"%PDF-" not in raw[:1024]:
        raise HTTPException(400, "请上传 PDF 文件")

    document_id = uuid4().hex
    with SessionLocal.begin() as session:
        session.add(RagDocument(
            id=document_id,
            conversation_id=conversation_id,
            name=name,
            status="processing",
        ))

    try:
        count = index_pdf(
            raw, conversation_id=conversation_id, document_id=document_id,
        )
    except Exception as exc:
        with SessionLocal.begin() as session:
            session.get(RagDocument, document_id).status = "failed"
        if isinstance(exc, ValueError):
            raise HTTPException(422, str(exc)) from exc
        logger.exception("PDF 入库失败，document_id=%s", document_id)
        raise HTTPException(500, "PDF 入库失败，请查看服务日志") from exc

    with SessionLocal.begin() as session:
        doc = session.get(RagDocument, document_id)
        doc.status = "ready"
        doc.chunk_count = count

    return {"id": document_id, "name": name, "status": "ready", "chunk_count": count}