# MoneyMind

**Personal finance management platform.**

MoneyMind is a personal finance management platform built around Telegram. It combines income and expense tracking, budgeting, financial analytics, and intelligent insights.

## Current product capabilities

- Income and expense tracking across multiple accounts
- Custom transaction categories and historical transaction dates
- Account-specific currencies and currency-aware summaries
- Category budgets with active-period spending, remaining limits and 80% warnings
- Financial goals with target progress and a contribution ledger
- Recurring income and expense rules with weekly, monthly and yearly schedules
- Cash-flow forecast with event-level and end-of-month account balances
- Net-worth calculation with assets and liabilities grouped by currency
- Statistical unusual-spending signals based on the user's own transaction history
- Telegram reminders for recurring events, budget thresholds and unusual spending
- Telegram Bot and authenticated Telegram Mini App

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
   docker compose -p moneymind up --build -d db api
   docker compose -p moneymind exec api alembic upgrade head
   ```

5. Start the Mini App frontend:

   ```bash
   docker compose -p moneymind up --build -d frontend
   ```

   The frontend is served at http://localhost:5173. For authenticated use, open the Mini App from the Telegram bot menu; a normal browser tab does not provide Telegram initData. Set TELEGRAM_WEBAPP_URL to the HTTPS URL exposed by your deployment or development tunnel.

6. Start the Telegram bot:

   ```bash
   docker compose -p moneymind --profile telegram up --build -d bot
   docker compose -p moneymind logs -f bot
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

   Amounts support up to four decimal places. The `/account` command creates the initial account; additional accounts can be managed in the authenticated Mini App.

### Transaction API

The authenticated API includes:

- `/api/v1/transactions` — transaction history and create/update/delete operations.
- `/api/v1/planning/budgets` — create, update and remove category budgets.
- `/api/v1/planning/goals` — goals, contribution history and goal contributions.
- `/api/v1/planning/net-worth` — assets and liabilities grouped by currency.
- `/api/v1/planning/liabilities` — liability management.
- `/api/v1/planning/cash-flow` — recurring cash-flow events, projected balances and month-end checkpoints.
- `/api/v1/planning/anomalies` — personal spending signals with minimum sample-size safeguards.
- `/api/v1/planning/notifications/preferences` — notification preferences.
- `/api/v1/recurring-payments` — recurring income and expense rules, forecasts and occurrence recording.

Every Mini App request includes the `X-Telegram-Init-Data` header. The API validates Telegram's HMAC signature and `auth_date`, then scopes data access to the authenticated Telegram user. The bot's background worker checks payment reminders, budget warnings and unusual-spending alerts every five minutes. Notification delivery records prevent repeat alerts for the same event.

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

The financial-planning feature set is implemented on the `feat/financial-planning-suite` branch. Backend CI applies all Alembic migrations, checks migration drift, runs the test suite with coverage enforcement, and runs Ruff. Frontend CI builds the React application. The branch is not merged into the default branch; review and deployment configuration are still required before a public release.

## License

MIT
