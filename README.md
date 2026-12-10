# MoneyMind

**Personal finance management platform.**

MoneyMind is a personal finance management platform built around Telegram. It combines income and expense tracking, budgeting, financial analytics, and intelligent insights.

## Planned features

- Income and expense tracking
- Custom transaction categories
- Multiple financial accounts
- Budget management
- Recurring transactions
- Financial statistics and analytics
- Telegram Bot integration
- Telegram Mini App
- Receipt recognition (OCR)
- AI-powered financial insights

## Technology stack

| Area | Technology |
|---|---|
| Backend API | Python 3.12, FastAPI |
| Telegram Bot | aiogram 3 |
| Mini App | React, TypeScript |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy 2 |
| Migrations | Alembic |
| Validation | Pydantic 2 |
| Testing | pytest |
| Infrastructure | Docker, Docker Compose |

## Repository structure

```text
backend/
  app/
    api/routes/       # HTTP endpoints
    core/             # Application configuration
    db/               # Database engine and sessions
    main.py           # FastAPI application
  tests/
  Dockerfile
  pyproject.toml
docker-compose.yml
.env.example
```

## Getting started

### Requirements

- Docker Desktop with Docker Compose
- Git

### Run locally

1. Clone the repository:

   ```bash
   git clone https://github.com/S1nuso1d/MoneyMind.git
   cd MoneyMind
   ```

2. Create your local environment file:

   **PowerShell**
   ```powershell
   Copy-Item .env.example .env
   ```

   **macOS / Linux**
   ```bash
   cp .env.example .env
   ```

3. Start the API and PostgreSQL:

   ```bash
   docker compose up --build
   ```

4. Open the API documentation:

   - Swagger UI: http://localhost:8000/docs
   - ReDoc: http://localhost:8000/redoc
   - Liveness: http://localhost:8000/api/v1/health/live
   - Readiness: http://localhost:8000/api/v1/health/ready

### Run tests locally

From the repository root, create and activate a virtual environment, then install the development dependencies:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest
```

## Development status

🚧 Under active development. The initial milestone establishes the FastAPI application, configuration, PostgreSQL connection, Docker environment, and basic health checks.

## License

MIT
