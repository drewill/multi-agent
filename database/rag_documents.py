from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from database.init_database import Base

# Base 从你的数据库模块导入。
class RagDocument(Base):
    __tablename__ = "rag_documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20))
    chunk_count: Mapped[int] = mapped_column(default=0)