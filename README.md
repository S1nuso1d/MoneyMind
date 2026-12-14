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
    bot/              # Telegram bot handlers and polling entry point
    models/           # SQLAlchemy models
    main.py           # FastAPI application
  alembic/            # Database migrations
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

3. (Optional) Configure Telegram bot access. Create a bot with [@BotFather](https://t.me/BotFather) and add its token to `.env`:

   ```dotenv
   TELEGRAM_BOT_TOKEN=your-telegram-bot-token
   ```

   Keep this token private. Do not commit `.env` or share the token publicly.

4. Start PostgreSQL and the API:

   ```bash
   docker compose up --build -d
   docker compose exec api alembic upgrade head
   ```

5. If you configured the Telegram token, start the bot profile:

   ```bash
   docker compose --profile telegram up --build -d
   docker compose logs -f bot
   ```

   Send `/start` to your bot in Telegram. The first launch creates a user record; repeated `/start` commands reuse the same account.\n\n   The first finance commands are available:\n\n   | Command | Purpose | Example |\n   |---|---|---|\n   | `/account` | Create your first account | `/account EUR Main account` |\n   | `/income` | Record income | `/income 2500 Salary` |\n   | `/expense` | Record an expense | `/expense 18.50 Food Lunch` |\n   | `/balance` | Show the current balance | `/balance` |\n   | `/history` | Show the latest 10 transactions | `/history` |\n   | `/help` | Show available commands | `/help` |\n\n   Amounts support up to four decimal places. The current bot version supports one account per user; multi-account selection is planned.

6. Open the API documentation:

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

🚧 Under active development. The backend foundation, PostgreSQL user and account models, transaction storage, and first Telegram finance commands are implemented. Budgets, analytics, multi-account support, and the Mini App are planned next.

## License

MIT
