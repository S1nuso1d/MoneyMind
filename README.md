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
frontend/
  src/
    App.tsx
    styles.css
  Dockerfile
  package.json
backend/
  app/
    api/
      routes/
    core/
    db/
    bot/
    models/
    schemas/
    main.py
  alembic/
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

3. Configure Telegram bot access. Create a bot with [@BotFather](https://t.me/BotFather) and add its token to `.env`:

   ```dotenv
   TELEGRAM_BOT_TOKEN=your-telegram-bot-token
   ```

   Keep this token private. Do not commit `.env` or share the token publicly.

4. Start PostgreSQL and the API, then apply database migrations:

   ```bash
   docker compose up --build -d db api
   docker compose exec api alembic upgrade head
   ```

5. Start the Mini App frontend:

   ```bash
   docker compose up --build -d frontend
   ```

   Open http://localhost:5173. The current frontend is an interactive preview with sample data. It is not yet connected to the authenticated transaction API.

6. Start the Telegram bot:

   ```bash
   docker compose --profile telegram up --build -d bot
   docker compose logs -f bot
   ```

   Send `/start` to your bot in Telegram. The first launch creates a user record; repeated `/start` commands reuse the same account.

   Available bot commands:

   | Command | Purpose | Example |
   |---|---|---|
   | `/account` | Create your first account | `/account EUR Main account` |
   | `/income` | Record income | `/income 2500 Salary` |
   | `/expense` | Record an expense | `/expense 18.50 Food Lunch` |
   | `/balance` | Show the current balance | `/balance` |
   | `/history` | Show the latest 10 transactions | `/history` |
   | `/help` | Show available commands | `/help` |

   Amounts support up to four decimal places. The current bot version supports one account per user.

### Transaction API

The authenticated transaction endpoints are:

- `GET /api/v1/transactions` — list the current user's transactions. Supports `limit` (1–100) and `offset`.
- `POST /api/v1/transactions` — create an income or expense for the current user's first account.

Every request must include the `X-Telegram-Init-Data` header provided by Telegram Mini Apps. The API validates Telegram's HMAC signature and `auth_date`, then scopes database queries to the registered Telegram user. A user must send `/start` to the bot and create an account before adding transactions. The frontend preview does not yet send this header or call these endpoints.

API documentation:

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

Under active development. The backend includes PostgreSQL user, account and transaction models, Telegram bot finance commands, Telegram Mini App initData verification, and authenticated transaction endpoints. The responsive React Mini App currently contains interactive screens with demonstration data. Connecting those screens to the authenticated API is the next development step.

## License

MIT
