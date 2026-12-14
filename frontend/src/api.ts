export type ApiTransaction = {
  id: string;
  account_id: string;
  kind: "income" | "expense";
  amount: string;
  category: string | null;
  description: string | null;
  occurred_at: string;
};

export type ApiAccount = {
  account_id: string;
  name: string;
  currency: string;
  opening_balance: string;
};

export type AccountSummary = {
  account_id: string;
  account_name: string;
  currency: string;
  opening_balance: string;
  current_balance: string;
  income_this_month: string;
  expenses_this_month: string;
  transactions_count: number;
};

export type DashboardSummary = {
  accounts: AccountSummary[];
};

type CreateTransaction = {
  account_id: string;
  kind: "income" | "expense";
  amount: string;
  category?: string;
  description?: string;
};

type UpdateTransaction = {
  kind?: "income" | "expense";
  amount?: string;
  category?: string | null;
  description?: string | null;
  occurred_at?: string;
};

declare global {
  interface Window {
    Telegram?: {
      WebApp?: {
        initData: string;
        ready: () => void;
        expand: () => void;
      };
    };
  }
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

function authHeaders(): HeadersInit {
  const initData = window.Telegram?.WebApp?.initData;
  if (!initData) {
    throw new Error(
      "Откройте MoneyMind через Telegram. Для защищённого доступа требуется Telegram initData.",
    );
  }
  return {
    "Content-Type": "application/json",
    "X-Telegram-Init-Data": initData,
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(authHeaders());
  new Headers(init?.headers).forEach((value, key) => headers.set(key, value));
  const response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
    ...init,
    headers,
  });

  if (response.status === 401) {
    throw new Error("Telegram-сессия недействительна или устарела. Перезапустите Mini App.");
  }
  if (response.status === 403) {
    throw new Error("Сначала отправьте команду /start боту MoneyMind и создайте счёт.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Ошибка API: ${response.status}`);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const moneyApi = {
  getAccounts: () => request<ApiAccount[]>("/accounts"),
  getDashboard: () => request<DashboardSummary>("/dashboard/summary"),
  getTransactions: () => request<ApiTransaction[]>("/transactions?limit=50&offset=0"),
  createTransaction: (payload: CreateTransaction) =>
    request<ApiTransaction>("/transactions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateTransaction: (id: string, payload: UpdateTransaction) =>
    request<ApiTransaction>(`/transactions/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteTransaction: (id: string) =>
    request<void>(`/transactions/${id}`, { method: "DELETE" }),
};
