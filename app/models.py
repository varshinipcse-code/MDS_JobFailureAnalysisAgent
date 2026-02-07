import enum
from datetime import datetime
from sqlalchemy import Column, String, Text, Enum, DateTime, JSON
from sqlalchemy.sql import func

from app.database import Base


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Task(Base):
    __tablename__ = "util_tasks"

    id = Column(String(36), primary_key=True)
    command = Column(String(500), nullable=False)
    parameters = Column(JSON, nullable=True)
    status = Column(
        Enum(TaskStatus, values_callable=lambda x: [e.value for e in x]),
        default=TaskStatus.PENDING,
        nullable=False,
        index=True,
    )
    result = Column(Text, nullable=True)
    exit_code = Column(String(10), nullable=True)
    locked_by = Column(String(255), nullable=True)

    created_at = Column(DateTime, default=func.now(), nullable=False)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
