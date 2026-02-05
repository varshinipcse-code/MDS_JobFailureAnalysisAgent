import os
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import computed_field


class Settings(BaseSettings):
    # Database connection parameters (can be overridden by env vars)
    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str = "taskdb"
    db_user: str = "taskuser"
    db_password: str = "taskpassword"

    # Optional: override entire connection URL (takes precedence if set)
    database_url: Optional[str] = None

    # Worker settings
    worker_poll_interval: float = 2.0  # seconds between polling for new tasks
    task_timeout: int = 3600  # max task execution time in seconds

    # Instance identification (for distributed locking)
    instance_id: str = os.getenv("HOSTNAME", os.getenv("POD_NAME", "local-instance"))

    @computed_field
    @property
    def db_connection_url(self) -> str:
        """Build database URL from individual params, or use override if provided."""
        if self.database_url:
            return self.database_url
        return f"mysql+asyncmy://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
