from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field

from app.models import TaskStatus


class TaskCreate(BaseModel):
    command: str = Field(..., max_length=500, description="Command to execute")
    parameters: Optional[List[str]] = Field(default=None, description="Command parameters/arguments")


class TaskResponse(BaseModel):
    id: str
    command: str
    parameters: Optional[List[str]]
    status: TaskStatus
    result: Optional[str]
    exit_code: Optional[str]
    locked_by: Optional[str]
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class TaskSubmitResponse(BaseModel):
    task_id: str
    message: str


class TaskCancelResponse(BaseModel):
    task_id: str
    status: TaskStatus
    message: str


class TaskListResponse(BaseModel):
    tasks: List[TaskResponse]
    total: int
    page: int
    page_size: int
