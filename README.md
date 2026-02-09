# MDS Util Service

A FastAPI-based service for submitting and managing shell command tasks, with integrated Root Cause Analysis (RCA) capabilities for MDS job failures.

## Prerequisites

- Python 3.9+
- MySQL database

## Local Development Setup

### 1. Create and activate virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Set up MySQL database

Start a local MySQL instance (or use Docker):

```bash
docker pull dockerhub.paypalcorp.com/mysql:8.0.39-amd64
docker run --name mds-mysql -e MYSQL_ROOT_PASSWORD=test1234 -p 3306:3306 -d dockerhub.paypalcorp.com/mysql:8.0.39-amd64
```

### 4. Configure environment variables

#### Database Configuration (optional)

Create a `.env` file in the root directory to override default database settings:

```bash
DB_HOST=localhost
DB_PORT=3306
DB_NAME=aimldatasetdb
DB_USER=root
DB_PASSWORD=test1234
```

#### RCA Service Configuration

Set the environment for RCA service configuration:

```bash
# For development
export AGENT_ENV=dev

# For production
export AGENT_ENV=prod
```

The RCA service uses properties files in `config/` directory:
- `config/service.properties` - Base configuration
- `config/service-dev.properties` - Development overrides
- `config/service-prod.properties` - Production overrides

### 5. Run database migrations

```bash
alembic upgrade head
```

### 6. Start the service

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The service will be available at `http://localhost:8000`.

## API Endpoints

### Task Management Endpoints

All task management endpoints are prefixed with `/mdsutilserv`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/mdsutilserv/health` | Health check |
| GET | `/mdsutilserv/` | Service info |
| POST | `/mdsutilserv/tasks` | Submit a new task |
| GET | `/mdsutilserv/tasks` | List tasks (with pagination) |
| GET | `/mdsutilserv/tasks/{task_id}` | Get task details |
| DELETE | `/mdsutilserv/tasks/{task_id}` | Cancel a task |

### Root Cause Analysis (RCA) Endpoints

RCA endpoints provide AI-powered analysis of MDS job failures.

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/mdsutilserv/rca/analyze/{job_id}` | Analyze a failed MDS job |
| GET | `/mdsutilserv/rca/health` | RCA service health check |
| GET | `/mdsutilserv/rca/config` | Get RCA configuration |

## Testing the API

### Task Management API

#### Health check

```bash
curl http://localhost:8000/mdsutilserv/health
```

#### Submit a task

```bash
curl -X POST http://localhost:8000/mdsutilserv/tasks \
  -H "Content-Type: application/json" \
  -d '{"command": "echo", "parameters": ["hello", "world"]}'
```

#### List tasks

```bash
curl http://localhost:8000/mdsutilserv/tasks
```

#### Get task by ID

```bash
curl http://localhost:8000/mdsutilserv/tasks/{task_id}
```

#### Cancel a task

```bash
curl -X DELETE http://localhost:8000/mdsutilserv/tasks/{task_id}
```

### Root Cause Analysis API

#### RCA Health Check

```bash
curl http://localhost:8000/mdsutilserv/rca/health
```

**Response:**
```json
{
  "status": "healthy",
  "service": "RCA Service",
  "agent_library_version": "0.3.0",
  "environment": "dev",
  "github_config": {
    "owner": "AIML-R",
    "repo": "aimldatasetserv",
    "branch": "develop"
  },
  "rca_config": {
    "max_iterations": 3,
    "quality_metrics_enabled": true
  }
}
```

#### Get RCA Configuration

```bash
curl http://localhost:8000/mdsutilserv/rca/config
```

**Response:**
```json
{
  "service": "MDS RCA Service",
  "environment": "dev",
  "configuration": {
    "service_name": "MDS RCA Service",
    "api_host": "0.0.0.0",
    "api_port": 8000,
    "github_owner": "AIML-R",
    "github_repo": "aimldatasetserv",
    "github_branch": "develop",
    "rca_max_iterations": 3,
    "rca_enable_quality_metrics": true
  }
}
```

#### Analyze Job Failure

```bash
# Simple analysis (uses all config defaults)
curl -X POST http://localhost:8000/mdsutilserv/rca/analyze/mds25120823573284179509c

# With optional parameters
curl -X POST http://localhost:8000/mdsutilserv/rca/analyze/mds25120823573284179509c \
  -H "Content-Type: application/json" \
  -d '{
    "max_iterations": 3
  }'
```

**Path Parameters:**
- `job_id` (required): The failed MDS job ID to analyze (in URL)

**Request Body (all optional):**
- `max_iterations`: Maximum analysis iterations (1-10, defaults to config value)
- `github_owner`: GitHub owner/org for quality evaluation (defaults to config)
- `github_repo`: GitHub repository name (defaults to config)
- `github_ref`: Git branch/tag (defaults to config)

**Response:**
```json
{
  "job_id": "mds25120823573284179509c",
  "status": "completed",
  "summary": "Job failed due to insufficient memory allocation...",
  "error_category": "RESOURCE",
  "affected_components": ["Spark", "YARN", "Executor"],
  "affected_files": ["src/jobs/data_processor.py"],
  "root_cause": {
    "primary_failure_reason": "OutOfMemoryError in Spark executor",
    "contributing_factors": [
      "Large dataset size exceeding executor memory",
      "Insufficient memory configuration",
      "Memory-intensive operations without optimization"
    ],
    "impact_assessment": "Job cannot complete successfully until memory is increased"
  },
  "immediate_fixes": [
    {
      "description": "Increase executor memory to 8GB",
      "category": "CONFIGURATION",
      "confidence": 90,
      "implementation_steps": [
        "Update spark.executor.memory to 8g",
        "Update spark.driver.memory to 4g",
        "Restart the job"
      ]
    }
  ],
  "code_changes": [
    {
      "description": "Add data partitioning to reduce memory footprint",
      "category": "CODE",
      "confidence": 85,
      "implementation_steps": [
        "Add .repartition(100) before heavy operations",
        "Use .cache() strategically on reused DataFrames"
      ]
    }
  ],
  "configuration_updates": [...],
  "preventive_measures": [...],
  "confidence": 87,
  "quality_metrics": {
    "overall_quality_score": 0.89,
    "factual_accuracy_score": 0.92,
    "actionability_score": 0.88,
    "confidence_score": 0.87,
    "quality_decision": "PASS",
    "verified_files": ["src/jobs/data_processor.py"],
    "verified_components": ["Spark", "YARN"]
  },
  "execution_time_seconds": 15.67,
  "timestamp": "2025-02-09T12:00:00Z"
}
```

#### Analyze with Custom GitHub Settings

```bash
curl -X POST http://localhost:8000/mdsutilserv/rca/analyze/mds25120823573284179509c \
  -H "Content-Type: application/json" \
  -d '{
    "max_iterations": 5,
    "github_owner": "MyOrg",
    "github_repo": "my-custom-repo",
    "github_ref": "feature-branch"
  }'
```

## API Documentation

FastAPI auto-generates interactive API documentation:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## RCA Configuration Management

The RCA service uses a hierarchical properties-based configuration system.

### Configuration Files

Located in `config/` directory:

1. **`service.properties`** - Base configuration for all environments
2. **`service-dev.properties`** - Development-specific overrides
3. **`service-prod.properties`** - Production-specific overrides

### Key Configuration Options

```properties
# GitHub Integration (for quality evaluation)
github.owner=AIML-R
github.repo=aimldatasetserv
github.branch=main

# RCA Settings
rca.max_iterations=3
rca.enable_quality_metrics=true

# API Server
api.host=0.0.0.0
api.port=8000

# Logging
log.level=INFO
```

### Changing Configuration

To modify RCA settings, edit the appropriate properties file:

**For all environments:**
```bash
vim config/service.properties
```

**For development only:**
```bash
vim config/service-dev.properties
```

**For production only:**
```bash
vim config/service-prod.properties
```

### Environment Selection

Set `AGENT_ENV` to choose configuration:

```bash
# Development
export AGENT_ENV=dev
uvicorn app.main:app --reload

# Production
export AGENT_ENV=prod
uvicorn app.main:app --workers 4
```

## Docker

### Build the image

```bash
docker build -t mdsutilservice .
```

### Run the container

```bash
docker run -d \
  -p 8000:8000 \
  -e DB_HOST=host.docker.internal \
  -e DB_PORT=3306 \
  -e DB_NAME=aimldatasetdb \
  -e DB_USER=root \
  -e DB_PASSWORD=test1234 \
  -e AGENT_ENV=prod \
  mdsutilservice
```

## Additional Documentation

- **RCA Service Details**: See [README_RCA.md](README_RCA.md) for comprehensive RCA service documentation
- **Configuration Guide**: Detailed configuration options and examples in [README_RCA.md](README_RCA.md)
- **Quality Metrics**: Understanding RCA quality evaluation in [README_RCA.md](README_RCA.md)
