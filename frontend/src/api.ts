export type ApiTransaction = {
  id: string;
  account_id: string;
  kind: "income" | "expense";
  amount: string;
  category: string | null;
  description: string | null;
  occurred_at: string;
};

export type ApiSpendingCategory = {
  account_id: string;
  category: string;
  currency: string;
  amount: string;
};

export type CreateAccountPayload = {
  name: string;
  currency: string;
  opening_balance: string;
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

export type ApiPreferences = { display_currency: string };
export type ApiExchangeRates = { base: string; date: string; rates: Record<string, number> };
export type ApiRecurringPayment = {
  id: string; account_id: string; account_name: string; currency: string; name: string;
  amount: string; category: string | null; frequency: "weekly" | "monthly" | "yearly";
  interval: number; next_due_date: string; timezone: string; is_active: boolean;
};
export type ApiRecurringForecast = {
  days: number;
  items: { recurring_payment_id: string; name: string; amount: string; currency: string; due_date: string; overdue: boolean }[];
  totals: { currency: string; amount: string }[];
};
export type CreateRecurringPaymentPayload = {
  account_id: string; name: string; amount: string; category: string | null;
  frequency: "weekly" | "monthly" | "yearly"; interval: number; next_due_date: string; timezone: string;
};

type UpdateRecurringPayment = Partial<Omit<CreateRecurringPaymentPayload, "category">> & {
  category?: string | null; is_active?: boolean;
};

type CreateTransaction = {
  account_id: string;
  kind: "income" | "expense";
  amount: string;
  category?: string;
  description?: string;
  occurred_at?: string;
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

export type TransactionFilters = {
  accountId?: string;
  kind?: "income" | "expense";
  category?: string;
  dateFrom?: string;
  dateTo?: string;
};

function transactionQuery(filters: TransactionFilters = {}): string {
  const params = new URLSearchParams({ limit: "100", offset: "0" });
  if (filters.accountId) params.set("account_id", filters.accountId);
  if (filters.kind) params.set("kind", filters.kind);
  if (filters.category?.trim()) params.set("category", filters.category.trim());
  if (filters.dateFrom) params.set("date_from", `${filters.dateFrom}T00:00:00Z`);
  if (filters.dateTo) params.set("date_to", `${filters.dateTo}T23:59:59.999999Z`);
  return params.toString();
}

export const moneyApi = {
  getAccounts: () => request<ApiAccount[]>("/accounts"),
  createAccount: (payload: CreateAccountPayload) =>
    request<ApiAccount>("/accounts", { method: "POST", body: JSON.stringify(payload) }),
  getDashboard: () => request<DashboardSummary>("/dashboard/summary"),
  getPreferences: () => request<ApiPreferences>("/settings/preferences"),
  updatePreferences: (display_currency: string) =>
    request<ApiPreferences>("/settings/preferences", { method: "PATCH", body: JSON.stringify({ display_currency }) }),
  getExchangeRates: (base: string, symbols: string) =>
    request<ApiExchangeRates>(`/settings/exchange-rates?base=${encodeURIComponent(base)}&symbols=${encodeURIComponent(symbols)}`),
  getRecurringPayments: () => request<ApiRecurringPayment[]>("/recurring-payments"),
  getRecurringForecast: (days = 30) => request<ApiRecurringForecast>(`/recurring-payments/forecast?days=${days}`),
  createRecurringPayment: (payload: CreateRecurringPaymentPayload) =>
    request<ApiRecurringPayment>("/recurring-payments", { method: "POST", body: JSON.stringify(payload) }),
  updateRecurringPayment: (id: string, payload: UpdateRecurringPayment) =>
    request<ApiRecurringPayment>(`/recurring-payments/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteRecurringPayment: (id: string) => request<void>(`/recurring-payments/${id}`, { method: "DELETE" }),
  markRecurringPaymentPaid: (id: string) =>
    request<{ transaction_id: string; next_due_date: string }>(`/recurring-payments/${id}/pay`, { method: "POST" }),
  getSpendingByCategory: (accountId?: string) => {
    const query = accountId ? `?account_id=${encodeURIComponent(accountId)}` : "";
    return request<ApiSpendingCategory[]>(`/dashboard/spending-by-category${query}`);
  },
  getTransactions: (filters?: TransactionFilters) =>
    request<ApiTransaction[]>(`/transactions?${transactionQuery(filters)}`),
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
