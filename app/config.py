import os
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import computed_field


class Settings(BaseSettings):
    # Database connection parameters (can be overridden by env vars)
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "aimldatasetdb"
    db_user: str = "root"
    db_password: str = "test1234"

    # Logging settings
    log_file: str = "app.log"
    log_level: str = "INFO"

    # Optional: override entire connection URL (takes precedence if set)
    database_url: Optional[str] = None

    # SSL settings for database connection
    db_ssl_ca: Optional[str] = None  # Path to CA certificate
    db_ssl_cert: Optional[str] = None  # Path to client certificate
    db_ssl_key: Optional[str] = None  # Path to client key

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
        return f"mysql+mysqldb://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4&ssl_mode=REQUIRED"

    def get_ssl_args(self) -> dict:
        """Build SSL connect_args dict if SSL is configured."""
        if self.db_ssl_ca or self.db_ssl_cert or self.db_ssl_key:
            ssl_config = {}
            if self.db_ssl_ca:
                ssl_config["ca"] = self.db_ssl_ca
            if self.db_ssl_cert:
                ssl_config["cert"] = self.db_ssl_cert
            if self.db_ssl_key:
                ssl_config["key"] = self.db_ssl_key
            return {"ssl": ssl_config}
        return {}

    def get_safe_settings_dict(self) -> dict:
        """Return settings dict with sensitive values masked."""
        return {
            "db_host": self.db_host,
            "db_port": self.db_port,
            "db_name": self.db_name,
            "db_user": self.db_user,
            "db_password": "****",
            "db_ssl_ca": self.db_ssl_ca,
            "db_ssl_cert": self.db_ssl_cert,
            "db_ssl_key": self.db_ssl_key,
            "worker_poll_interval": self.worker_poll_interval,
            "task_timeout": self.task_timeout,
            "instance_id": self.instance_id,
            "log_file": self.log_file,
            "log_level": self.log_level,
        }

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
