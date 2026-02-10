import os
import re
from pathlib import Path
from typing import Optional, List
from pydantic_settings import BaseSettings
from pydantic import computed_field
from jproperties import Properties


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


class RCAServiceSettings:
    """RCA Service configuration loaded from properties files."""

    def __init__(self, env: str = "dev"):
        """
        Initialize settings by loading properties files.

        Args:
            env: Environment name (dev or prod). Defaults to 'dev'.
        """
        self.env = env
        self._properties = Properties()
        self._load_properties()

    def _load_properties(self):
        """Load properties files in order: base -> environment-specific."""
        # Get the config directory (relative to this file)
        config_dir = Path(__file__).parent.parent / "config"

        # Load base properties
        base_file = config_dir / "service.properties"
        if base_file.exists():
            with open(base_file, "rb") as f:
                self._properties.load(f)

        # Load environment-specific properties (overrides base)
        env_file = config_dir / f"service-{self.env}.properties"
        if env_file.exists():
            with open(env_file, "rb") as f:
                self._properties.load(f)

    def _get_property(self, key: str, default: str = "") -> str:
        """Get property value, with environment variable expansion."""
        value = self._properties.get(key)
        if value is None:
            return default

        # Get the actual value from the PropertyTuple
        prop_value = value.data

        # Handle environment variable substitution ${VAR:default}
        if "${" in prop_value:
            pattern = r'\$\{([^:}]+)(?::([^}]*))?\}'

            def replace_env(match):
                env_var = match.group(1)
                default_val = match.group(2) if match.group(2) is not None else ""
                return os.getenv(env_var, default_val)

            prop_value = re.sub(pattern, replace_env, prop_value)

        return prop_value

    # API Server Configuration
    @property
    def api_host(self) -> str:
        return self._get_property("api.host", "0.0.0.0")

    @property
    def api_port(self) -> int:
        return int(self._get_property("api.port", "8000"))

    @property
    def api_title(self) -> str:
        return self._get_property("api.title", "MDS RCA Service")

    @property
    def api_description(self) -> str:
        return self._get_property("api.description", "Root Cause Analysis service")

    @property
    def api_version(self) -> str:
        return self._get_property("api.version", "1.0.0")

    # CORS Configuration
    @property
    def cors_origins(self) -> List[str]:
        origins_str = self._get_property("cors.origins", "*")
        if origins_str == "*":
            return ["*"]
        return [origin.strip() for origin in origins_str.split(",")]

    @property
    def cors_allow_credentials(self) -> bool:
        return self._get_property("cors.allow_credentials", "true").lower() == "true"

    # Logging Configuration
    @property
    def log_level(self) -> str:
        return self._get_property("log.level", "INFO")

    @property
    def log_format(self) -> str:
        return self._get_property(
            "log.format",
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )

    # Service Metadata
    @property
    def service_name(self) -> str:
        return self._get_property("service.name", "MDS RCA Service")

    @property
    def service_environment(self) -> str:
        return self.env

    # GitHub Configuration
    @property
    def github_owner(self) -> str:
        return self._get_property("github.owner", "AIML-R")

    @property
    def github_repo(self) -> str:
        return self._get_property("github.repo", "aimldatasetserv")

    @property
    def github_branch(self) -> str:
        return self._get_property("github.branch", "main")

    # RCA Configuration
    @property
    def rca_max_iterations(self) -> int:
        return int(self._get_property("rca.max_iterations", "3"))

    @property
    def rca_enable_quality_metrics(self) -> bool:
        return self._get_property("rca.enable_quality_metrics", "true").lower() == "true"

    def get_info(self) -> dict:
        """Get configuration info (safe for logging)."""
        return {
            "service_name": self.service_name,
            "environment": self.service_environment,
            "api_host": self.api_host,
            "api_port": self.api_port,
            "api_version": self.api_version,
            "log_level": self.log_level,
            "cors_origins": self.cors_origins,
            "github_owner": self.github_owner,
            "github_repo": self.github_repo,
            "github_branch": self.github_branch,
            "rca_max_iterations": self.rca_max_iterations,
            "rca_enable_quality_metrics": self.rca_enable_quality_metrics,
        }


def get_rca_settings(env: str = None) -> RCAServiceSettings:
    """
    Get RCA service settings based on environment.

    Args:
        env: Environment name. If None, reads from AGENT_ENV environment variable.

    Returns:
        RCAServiceSettings instance with loaded configuration.
    """
    if env is None:
        env = os.getenv("AGENT_ENV", "dev")

    return RCAServiceSettings(env)


# Global settings instances
settings = Settings()
rca_settings = get_rca_settings()
