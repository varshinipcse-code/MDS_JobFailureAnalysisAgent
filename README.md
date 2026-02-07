# MDS Util Service

A FastAPI-based service for submitting and managing shell command tasks.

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

### 4. Configure environment variables (optional)

Create a `.env` file in the root directory to override default settings:

```bash
DB_HOST=localhost
DB_PORT=3306
DB_NAME=aimldatasetdb
DB_USER=root
DB_PASSWORD=test1234
```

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

All endpoints are prefixed with `/mdsutilserv`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/mdsutilserv/health` | Health check |
| GET | `/mdsutilserv/` | Service info |
| POST | `/mdsutilserv/tasks` | Submit a new task |
| GET | `/mdsutilserv/tasks` | List tasks (with pagination) |
| GET | `/mdsutilserv/tasks/{task_id}` | Get task details |
| DELETE | `/mdsutilserv/tasks/{task_id}` | Cancel a task |

## Testing the API

### Health check

```bash
curl http://localhost:8000/mdsutilserv/health
```

### Submit a task

```bash
curl -X POST http://localhost:8000/mdsutilserv/tasks \
  -H "Content-Type: application/json" \
  -d '{"command": "echo", "parameters": ["hello", "world"]}'
```

### List tasks

```bash
curl http://localhost:8000/mdsutilserv/tasks
```

### Get task by ID

```bash
curl http://localhost:8000/mdsutilserv/tasks/{task_id}
```

### Cancel a task

```bash
curl -X DELETE http://localhost:8000/mdsutilserv/tasks/{task_id}
```

## API Documentation

FastAPI auto-generates interactive API documentation:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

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
  mdsutilservice
```
