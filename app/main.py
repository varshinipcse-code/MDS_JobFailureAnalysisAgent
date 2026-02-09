import asyncio
import logging
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler

from fastapi import APIRouter, FastAPI

from app.config import settings, rca_settings
from app.routers import tasks, rca
from app.services.task_executor import task_executor


def setup_logging():
    """Configure logging with console and file handlers."""
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # File handler with rotation
    file_handler = RotatingFileHandler(
        settings.log_file,
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    file_handler.setFormatter(formatter)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle - start/stop background worker."""
    # Log effective settings on startup
    logger.info("Starting application with settings: %s", settings.get_safe_settings_dict())

    # Startup: launch the task executor
    executor_task = asyncio.create_task(task_executor.start())
    logger.info("Application started, task executor running")

    yield

    # Shutdown: stop the task executor
    await task_executor.stop()
    executor_task.cancel()
    try:
        await executor_task
    except asyncio.CancelledError:
        pass
    logger.info("Application shutdown complete")


app = FastAPI(
    title="Task Service",
    description="API for submitting and managing shell command tasks",
    version="1.0.0",
    lifespan=lifespan,
)

# Create root router with service prefix
api_router = APIRouter(prefix="/mdsutilserv")


@api_router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@api_router.get("/")
async def root():
    """Root endpoint with API info."""
    return {
        "service": "Task Service",
        "version": "1.0.0",
        "docs": "/docs",
    }


# Include routers under the api router
api_router.include_router(tasks.router)
api_router.include_router(rca.router)

# Mount the api router on the app
app.include_router(api_router)
