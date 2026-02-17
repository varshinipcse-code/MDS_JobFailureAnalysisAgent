import asyncio
import logging
import subprocess
from datetime import datetime
from typing import Dict, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db_session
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
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._poll_and_execute_sync)

    def _poll_and_execute_sync(self):
        """Synchronous poll and execute."""
        session = get_db_session()
        try:
            task = self._claim_task(session)
            if task:
                self._execute_task(session, task)
        finally:
            session.close()

    def _claim_task(self, session: Session) -> Optional[Task]:
        """Atomically claim a pending task using SELECT FOR UPDATE SKIP LOCKED."""
        try:
            # Use FOR UPDATE SKIP LOCKED to ensure only one instance claims the task
            result = session.execute(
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
                session.commit()
                session.refresh(task)
                logger.info(f"Claimed task {task.id} on instance {settings.instance_id}")
                return task

        except Exception as e:
            session.rollback()
            logger.exception(f"Error claiming task: {e}")

        return None

    def _execute_task(self, session: Session, task: Task):
        """Execute a task command via subprocess OR run DASH eval/hash in-process."""
        try:
            # If cancellation was requested before we start
            if self._cancel_flags.get(task.id, False):
                final_status = TaskStatus.CANCELLED
                result = "Task was cancelled before start"
                exit_code = None
                self._finalize_task(session, task.id, final_status, result, exit_code)
                return

            # Dispatch: treat command="eval" or command="hash" as DASH tasks
            if task.command in ("eval", "hash"):
                logger.info(f"Executing DASH task {task.id}: {task.command} {task.parameters or []}")
                result, exit_code = self._run_dash_task(task)
            else:
                # Existing subprocess execution
                cmd = [task.command] if task.command else []
                if task.parameters:
                    cmd.extend(task.parameters)

                if not cmd:
                    result, exit_code = ("Command not provided", 127)
                else:
                    logger.info(f"Executing task {task.id}: {' '.join(cmd)}")
                    result, exit_code = self._run_subprocess(task.id, cmd)

            # Check if cancelled during execution
            # NOTE: For subprocess tasks, we can terminate the process.
            # For in-process DASH tasks, we cannot reliably interrupt; cancellation will apply only if requested before start.
            if self._cancel_flags.pop(task.id, False) and task.id in self.running_processes:
                final_status = TaskStatus.CANCELLED
                result = "Task was cancelled"
            elif exit_code == 0:
                final_status = TaskStatus.COMPLETED
            else:
                final_status = TaskStatus.FAILED

            self._finalize_task(session, task.id, final_status, result, exit_code)
            logger.info(f"Task {task.id} completed with status {final_status}")

        except Exception as e:
            logger.exception(f"Error executing task {task.id}: {e}")
            self._finalize_task(session, task.id, TaskStatus.FAILED, str(e), None)
        finally:
            self.running_processes.pop(task.id, None)
            self._cancel_flags.pop(task.id, None)

    def _finalize_task(self, session: Session, task_id: str, status: TaskStatus, result: str, exit_code: Optional[int]):
        session.execute(
            update(Task)
            .where(Task.id == task_id)
            .values(
                status=status,
                result=result,
                exit_code=str(exit_code) if exit_code is not None else None,
                completed_at=datetime.utcnow(),
            )
        )
        session.commit()

    def _run_dash_task(self, task: Task) -> tuple[str, int]:
        """
        Run DASH EVAL or HASH in-process.

        command:
          "eval"  -> runs run_eval()
          "hash"  -> runs run_hash()

        parameters:
          CLI-style flags (same format as DPS dash.py expects)
        """

        import argparse
        import os

        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--task_id", default=task.id)
        parser.add_argument("--source_table", required=True)

        # EVAL args
        parser.add_argument("--eval_output_path")
        parser.add_argument("--eval_report_path")
        parser.add_argument("--is_reattestation", default="false")

        # HASH args
        parser.add_argument("--target_table")
        parser.add_argument("--approve_input_path")
        parser.add_argument("--approve_output_path")
        parser.add_argument("--approve_report_path")
        parser.add_argument("--dash_zip_path")

        args = parser.parse_args(task.parameters or [])

        from mdlc.mds.cloud.gcp_logging import config_global_logger
        from mdlc.mds.cloud.config import (
            PiiConfig,
            DashEvalJobConfig,
            DashHashJobConfig,
            SplunkLogConfig,
        )

        splunk_cfg = SplunkLogConfig(
            source="mdsutil",
            splunk_url=os.getenv("SPLUNK_URL"),
            service_component=os.getenv("SERVICE_NAME", "mdsutil"),
            task_id=args.task_id,
        )

        dash_logger = config_global_logger(splunk_cfg)
        dash_logger.info(f"Starting DASH {task.command.upper()} task_id={args.task_id}")

        if task.command == "eval":

            if not args.eval_output_path or not args.eval_report_path:
                return "Missing --eval_output_path or --eval_report_path for eval", 2

            pii_cfg = PiiConfig(
                dlp_base_url=os.getenv("DLP_URL"),
                pii_threshold_k=int(os.getenv("DASH_PII_THRESHOLD_K", "6")),
                sample_size_per_column=int(os.getenv("DASH_SAMPLE_COUNT", "100")),
            )

            eval_cfg = DashEvalJobConfig(
                source_table=args.source_table,
                gcs_output=args.eval_output_path,
                report_path=args.eval_report_path,
                max_line_per_file=2000000,
                is_reattestation=str(args.is_reattestation).lower() == "true",
                min_unique_cnt=10000,
                pii_config=pii_cfg,
            )

            from mdlc.mds.cloud.dash_sanity_check import run_eval

            dash_logger.info(f"Running EVAL with config={eval_cfg}")
            run_eval(eval_cfg, splunk_cfg)
            dash_logger.info("EVAL completed successfully")

            return "EVAL completed", 0

        elif task.command == "hash":

            missing = [
                name for name, value in [
                    ("--target_table", args.target_table),
                    ("--approve_input_path", args.approve_input_path),
                    ("--approve_output_path", args.approve_output_path),
                    ("--approve_report_path", args.approve_report_path),
                    ("--dash_zip_path", args.dash_zip_path),
                ]
                if not value
            ]

            if missing:
                return f"Missing required hash args: {missing}", 2

            hash_cfg = DashHashJobConfig(
                input_gcs_path=args.approve_input_path,
                output_gcs_path=args.approve_output_path,
                source_table=args.source_table,
                output_table=args.target_table,
                report_path=args.approve_report_path,
                dash_zip_path=args.dash_zip_path,
            )

            from mdlc.mds.cloud.dash_driver_enhance import run_hash

            dash_logger.info(f"Running HASH with config={hash_cfg}")
            run_hash(hash_cfg, splunk_cfg)
            dash_logger.info("HASH completed successfully")

            return "HASH completed", 0
        else:
            return f"Unsupported DASH command: {task.command}", 2

    def _run_subprocess(self, task_id: str, cmd: list) -> tuple:
        """Run subprocess synchronously."""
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
