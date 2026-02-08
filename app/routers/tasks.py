import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Task, TaskStatus
from app.schemas import (
    TaskCreate,
    TaskResponse,
    TaskSubmitResponse,
    TaskCancelResponse,
    TaskListResponse,
)
from app.services.task_executor import task_executor

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskSubmitResponse)
async def submit_task(
    task_data: TaskCreate,
    db: AsyncSession = Depends(get_db),
):
    """Submit a new task for execution."""
    task_id = str(uuid.uuid4())

    logger.info(
        "Submitting task: task_id=%s, command=%s, parameters=%s",
        task_id, task_data.command, task_data.parameters
    )

    task = Task(
        id=task_id,
        command=task_data.command,
        parameters=task_data.parameters,
        status=TaskStatus.PENDING,
    )

    db.add(task)
    await db.commit()

    logger.info("Task submitted successfully: task_id=%s", task_id)

    return TaskSubmitResponse(
        task_id=task_id,
        message="Task submitted successfully",
    )


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[TaskStatus] = None,
    db: AsyncSession = Depends(get_db),
):
    """List all tasks with pagination."""
    logger.info("Listing tasks: page=%d, page_size=%d, status=%s", page, page_size, status)

    query = select(Task)

    if status:
        query = query.where(Task.status == status)

    # Get total count
    count_query = select(func.count()).select_from(Task)
    if status:
        count_query = count_query.where(Task.status == status)
    total = (await db.execute(count_query)).scalar()

    # Get paginated results
    offset = (page - 1) * page_size
    query = query.order_by(Task.created_at.desc()).offset(offset).limit(page_size)
    result = await db.execute(query)
    tasks = result.scalars().all()

    return TaskListResponse(
        tasks=[TaskResponse.model_validate(t) for t in tasks],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get task status and details."""
    logger.info("Retrieving task: task_id=%s", task_id)

    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    return TaskResponse.model_validate(task)


@router.delete("/{task_id}", response_model=TaskCancelResponse)
async def cancel_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Cancel a pending or running task."""
    logger.info("Cancellation requested: task_id=%s", task_id)

    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()

    if not task:
        logger.warning("Cancel failed - task not found: task_id=%s", task_id)
        raise HTTPException(status_code=404, detail="Task not found")

    if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
        logger.info(
            "Cancel skipped - task in terminal state: task_id=%s, status=%s",
            task_id, task.status.value
        )
        return TaskCancelResponse(
            task_id=task_id,
            status=task.status,
            message=f"Task already in terminal state: {task.status.value}",
        )

    if task.status == TaskStatus.PENDING:
        # Task not yet picked up, just mark as cancelled
        await db.execute(
            update(Task)
            .where(Task.id == task_id)
            .values(status=TaskStatus.CANCELLED)
        )
        await db.commit()
        logger.info("Task cancelled: task_id=%s", task_id)
        return TaskCancelResponse(
            task_id=task_id,
            status=TaskStatus.CANCELLED,
            message="Task cancelled",
        )

    if task.status == TaskStatus.RUNNING:
        # Task is running, request termination
        task_executor.request_cancel(task_id)
        logger.info("Cancellation requested for running task: task_id=%s", task_id)
        return TaskCancelResponse(
            task_id=task_id,
            status=TaskStatus.RUNNING,
            message="Cancellation requested for running task",
        )

    logger.warning("Unable to cancel task: task_id=%s, status=%s", task_id, task.status.value)
    return TaskCancelResponse(
        task_id=task_id,
        status=task.status,
        message="Unable to cancel task",
    )
