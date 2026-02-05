import asyncio
import logging
import subprocess
from datetime import datetime
from typing import Dict, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import Task, TaskStatus

logger = logging.getLogger(__name__)


class TaskExecutor:
    def __init__(self):
        self.running = False
        self.running_processes: Dict[str, subprocess.Popen] = {}
        self._cancel_flags: Dict[str, bool] = {}

    async def start(self):
        """Start the background worker loop."""
        self.running = True
        logger.info(f"Task executor started on instance: {settings.instance_id}")
        while self.running:
            try:
                await self._poll_and_execute()
            except Exception as e:
                logger.exception(f"Error in task executor loop: {e}")
            await asyncio.sleep(settings.worker_poll_interval)

    async def stop(self):
        """Stop the background worker and terminate running processes."""
        self.running = False
        for task_id, process in list(self.running_processes.items()):
            logger.info(f"Terminating process for task {task_id}")
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()

    def request_cancel(self, task_id: str):
        """Request cancellation of a running task."""
        self._cancel_flags[task_id] = True
        if task_id in self.running_processes:
            logger.info(f"Terminating process for task {task_id}")
            self.running_processes[task_id].terminate()

    async def _poll_and_execute(self):
        """Poll for pending tasks and execute one if available."""
        async with AsyncSessionLocal() as session:
            task = await self._claim_task(session)
            if task:
                await self._execute_task(session, task)

    async def _claim_task(self, session: AsyncSession) -> Optional[Task]:
        """Atomically claim a pending task using SELECT FOR UPDATE SKIP LOCKED."""
        try:
            # Use FOR UPDATE SKIP LOCKED to ensure only one instance claims the task
            result = await session.execute(
                select(Task)
                .where(Task.status == TaskStatus.PENDING)
                .order_by(Task.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            task = result.scalar_one_or_none()

            if task:
                task.status = TaskStatus.RUNNING
                task.locked_by = settings.instance_id
                task.started_at = datetime.utcnow()
                await session.commit()
                await session.refresh(task)
                logger.info(f"Claimed task {task.id} on instance {settings.instance_id}")
                return task

        except Exception as e:
            await session.rollback()
            logger.exception(f"Error claiming task: {e}")

        return None

    async def _execute_task(self, session: AsyncSession, task: Task):
        """Execute a task command via subprocess."""
        try:
            # Build command
            cmd = [task.command]
            if task.parameters:
                cmd.extend(task.parameters)

            logger.info(f"Executing task {task.id}: {' '.join(cmd)}")

            # Run subprocess in a thread to avoid blocking
            loop = asyncio.get_event_loop()
            result, exit_code = await loop.run_in_executor(
                None,
                self._run_subprocess,
                task.id,
                cmd,
            )

            # Check if cancelled during execution
            if self._cancel_flags.pop(task.id, False):
                final_status = TaskStatus.CANCELLED
                result = "Task was cancelled"
            elif exit_code == 0:
                final_status = TaskStatus.COMPLETED
            else:
                final_status = TaskStatus.FAILED

            # Update task with result
            await session.execute(
                update(Task)
                .where(Task.id == task.id)
                .values(
                    status=final_status,
                    result=result,
                    exit_code=str(exit_code) if exit_code is not None else None,
                    completed_at=datetime.utcnow(),
                )
            )
            await session.commit()
            logger.info(f"Task {task.id} completed with status {final_status}")

        except Exception as e:
            logger.exception(f"Error executing task {task.id}: {e}")
            await session.execute(
                update(Task)
                .where(Task.id == task.id)
                .values(
                    status=TaskStatus.FAILED,
                    result=str(e),
                    completed_at=datetime.utcnow(),
                )
            )
            await session.commit()
        finally:
            self.running_processes.pop(task.id, None)
            self._cancel_flags.pop(task.id, None)

    def _run_subprocess(self, task_id: str, cmd: list) -> tuple:
        """Run subprocess synchronously (called from executor)."""
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            self.running_processes[task_id] = process

            try:
                stdout, _ = process.communicate(timeout=settings.task_timeout)
                return stdout, process.returncode
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                return "Task timed out", -1

        except FileNotFoundError:
            return f"Command not found: {cmd[0]}", 127
        except Exception as e:
            return str(e), -1


# Global executor instance
task_executor = TaskExecutor()
