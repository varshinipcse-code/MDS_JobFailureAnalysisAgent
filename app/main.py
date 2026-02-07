import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app.routers import tasks
from app.services.task_executor import task_executor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle - start/stop background worker."""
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


# Include tasks router under the api router
api_router.include_router(tasks.router)

# Mount the api router on the app
app.include_router(api_router)
