# MoneyMind Mini App

React + TypeScript frontend workspace for the MoneyMind personal finance application.

## Requirements

- Node.js 20.19 or newer
- npm

## Run with Docker Compose

From the repository root:

```powershell
docker compose --profile frontend up -d web
docker compose logs -f web
```

Open http://localhost:5173. Stop the frontend with:

```powershell
docker compose --profile frontend stop web
```

## Run with local Node.js

From the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (normally http://localhost:5173).

## Current status

The first responsive interface foundation is in place:

- Overview dashboard with balance, income/expense summary and weekly chart
- Navigation between overview, transactions, accounts, budgets and analytics
- Transaction search
- Add transaction form with income/expense selection
- Responsive desktop and mobile layouts

**Important:** this first iteration is a frontend prototype. It uses clearly marked demo data and local React state. It is not connected to FastAPI or PostgreSQL yet. The budget and analytics sections are placeholders. Do not enter real financial information.

## Next integration steps

1. Add Telegram Mini App SDK and validate Telegram `initData` on the backend.
2. Add authenticated API endpoints for accounts and transactions.
3. Replace demo data with API queries and mutations.
4. Implement budgets and analytics against persisted backend data.
