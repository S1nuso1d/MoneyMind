import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { moneyApi, type ApiAccount, type ApiSpendingCategory, type ApiRecurringPayment, type ApiRecurringForecast, type CreateRecurringPaymentPayload, type DashboardSummary, type TransactionFilters } from "./api";
import {
  Activity, ArrowDownLeft, ArrowLeftRight, ArrowUpRight, CalendarDays,
  Check, Download, Ellipsis, Filter, Pencil, Trash2,
  LayoutDashboard, Menu, Plus, Search, Settings, ShieldCheck,
  Target, Wallet, X,
} from "lucide-react";
import {
  Cell, Pie, PieChart, ResponsiveContainer, Tooltip,
} from "recharts";
import { decimalAdd, decimalCompare, decimalDivide, decimalPercent, decimalSubtract, decimalToNumber, formatMoney } from "./decimal";

type Page = "overview" | "transactions" | "accounts" | "recurring" | "budgets" | "goals" | "wealth" | "analytics" | "settings";
type Kind = "income" | "expense";
type Transaction = {
  id: string;
  accountId: string;
  title: string;
  category: string;
  date: string;
  amount: string;
  kind: Kind;
  icon: string;
  account: string;
  currency: string;
  occurredAt: string;
};

const navItems: { id: Page; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Обзор", icon: LayoutDashboard },
  { id: "transactions", label: "Операции", icon: ArrowLeftRight },
  { id: "accounts", label: "Счета", icon: Wallet },
  { id: "recurring", label: "Регулярные платежи", icon: CalendarDays },
  { id: "budgets", label: "Бюджеты", icon: Target },
  { id: "goals", label: "Финансовые цели", icon: Target },
  { id: "wealth", label: "Капитал и прогноз", icon: Wallet },
  { id: "analytics", label: "Аналитика", icon: Activity },
];

const money = (value: string, currency = "RUB") => formatMoney(value, currency);

function convertAmount(value: string, sourceCurrency: string, displayCurrency: string, rates: Record<string, string>): string | null {
  if (sourceCurrency === displayCurrency) return value;
  const sourcePerDisplayUnit = rates[sourceCurrency];
  if (!sourcePerDisplayUnit) return null;
  try {
    return decimalDivide(value, sourcePerDisplayUnit, currencyFractionDigits(displayCurrency));
  } catch {
    return null;
  }
}

function formatDisplayMoney(value: string, sourceCurrency: string, displayCurrency: string, rates: Record<string, string>): string {
  const converted = convertAmount(value, sourceCurrency, displayCurrency, rates);
  return converted === null ? "Курс недоступен" : money(converted, displayCurrency);
}

const currencyFractionDigits = (currency: string): number =>
  new Intl.NumberFormat("en-US", {
    style: "currency", currency,
  }).resolvedOptions().maximumFractionDigits ?? 2;

function normalizeCurrencyAmount(raw: string, currency: string, allowZero = false): string {
  const normalized = raw.trim().replace(",", ".");
  if (!/^\d+(?:\.\d+)?$/.test(normalized)) {
    throw new Error("Введите сумму в виде обычного десятичного числа.");
  }
  const [whole, fraction = ""] = normalized.split(".");
  const significantFraction = fraction.replace(/0+$/, "");
  const digits = currencyFractionDigits(currency);
  if (fraction.length > 4) {
    throw new Error("Для хранения поддерживается не более 4 знаков после запятой.");
  }
  if (significantFraction.length > digits) {
    throw new Error(currency + " поддерживает не более " + digits + " знаков после запятой.");
  }
  if (whole.replace(/^0+(?=\d)/, "").length > 15) {
    throw new Error("Сумма превышает допустимый размер.");
  }
  if (!allowZero && !/[1-9]/.test(normalized)) {
    throw new Error("Сумма должна быть больше нуля.");
  }
  return normalized;
}

const categoryColors = ["#b9e769", "#83a8f4", "#d7a7f5", "#f4bd75", "#78928a", "#e58f82"];

function toLocalDateTimeInput(value: Date): string {
  const local = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function App() {
  const [page, setPage] = useState<Page>("overview");
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [accounts, setAccounts] = useState<ApiAccount[]>([]);
  const [spendingData, setSpendingData] = useState<ApiSpendingCategory[]>([]);
  const [transactionFilters, setTransactionFilters] = useState<TransactionFilters>({});
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);
  const [displayCurrency, setDisplayCurrency] = useState("");
  const [exchangeRates, setExchangeRates] = useState<Record<string, string>>({});
  const [rateDate, setRateDate] = useState("");
  const [rateError, setRateError] = useState<string | null>(null);
  const [rateStale, setRateStale] = useState(false);
  const [recurringPayments, setRecurringPayments] = useState<ApiRecurringPayment[]>([]);
  const [recurringForecast, setRecurringForecast] = useState<ApiRecurringForecast | null>(null);

  const refreshData = async () => {
    setLoading(true);
    setApiError(null);
    try {
      const [summary, items, accountItems, preferences, recurringItems, forecast] = await Promise.all([
        moneyApi.getDashboard(),
        moneyApi.getTransactions(transactionFilters),
        moneyApi.getAccounts(),
        moneyApi.getPreferences(),
        moneyApi.getRecurringPayments(),
        moneyApi.getRecurringForecast(30),
      ]);
      setDashboard(summary);
      setAccounts(accountItems);
      setDisplayCurrency(preferences.display_currency);
      setRecurringPayments(recurringItems);
      setRecurringForecast(forecast);
      setSelectedAccountId((current) =>
        accountItems.some((account) => account.account_id === current)
          ? current
          : accountItems[0]?.account_id ?? "",
      );

      const sourceCurrencies = [...new Set(accountItems.map((account) => account.currency))]
        .filter((currency) => currency !== preferences.display_currency);
      let nextRates: Record<string, string> = { [preferences.display_currency]: "1" };
      let nextRateError: string | null = null;
      let nextRateDate = "";
      let nextRateStale = false;
      if (sourceCurrencies.length) {
        try {
          const exchange = await moneyApi.getExchangeRates(preferences.display_currency, sourceCurrencies.join(","));
          nextRates = { ...exchange.rates, [preferences.display_currency]: "1" };
          nextRateDate = exchange.date;
          nextRateStale = exchange.stale;
        } catch (error) {
          nextRateError = error instanceof Error ? error.message : "Не удалось загрузить курсы валют.";
        }
      }
      setExchangeRates(nextRates);
      setRateDate(nextRateDate);
      setRateError(nextRateError);
      setRateStale(nextRateStale);
      setSpendingData(await moneyApi.getSpendingByCategory());

      const accountNames = new Map(summary.accounts.map((account) => [account.account_id, account.account_name]));
      const accountCurrencies = new Map(summary.accounts.map((account) => [account.account_id, account.currency]));
      setTransactions(items.map((item) => ({
        id: item.id,
        accountId: item.account_id,
        title: item.description || item.category || (item.kind === "income" ? "Доход" : "Расход"),
        category: item.category || "Без категории",
        date: new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" }).format(new Date(item.occurred_at)),
        amount: item.amount,
        kind: item.kind,
        icon: item.kind === "income" ? "💸" : "🧾",
        account: accountNames.get(item.account_id) ?? "Счёт",
        currency: accountCurrencies.get(item.account_id) ?? "RUB",
        occurredAt: item.occurred_at,
      })));
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "Не удалось загрузить данные.");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    window.Telegram?.WebApp?.ready();
    window.Telegram?.WebApp?.expand();
    void refreshData();
  }, []);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingTransaction, setEditingTransaction] = useState<Transaction | null>(null);
  const [kind, setKind] = useState<Kind>("expense");
  const [query, setQuery] = useState("");
  const [mobileNav, setMobileNav] = useState(false);
  const [title, setTitle] = useState("");
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState("");
  const [occurredAt, setOccurredAt] = useState(() => toLocalDateTimeInput(new Date()));

  const applyTransactionFilters = async (filters: TransactionFilters) => {
    setTransactionFilters(filters);
    setLoading(true);
    setApiError(null);
    try {
      const items = await moneyApi.getTransactions(filters);
      const accountNames = new Map((dashboard?.accounts ?? []).map((account) => [account.account_id, account.account_name]));
      const accountCurrencies = new Map((dashboard?.accounts ?? []).map((account) => [account.account_id, account.currency]));
      setTransactions(items.map((item) => ({
        id: item.id,
        accountId: item.account_id,
        title: item.description || item.category || (item.kind === "income" ? "Доход" : "Расход"),
        category: item.category || "Без категории",
        date: new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" }).format(new Date(item.occurred_at)),
        amount: item.amount,
        kind: item.kind,
        icon: item.kind === "income" ? "💸" : "🧾",
        account: accountNames.get(item.account_id) ?? "Счёт",
        currency: accountCurrencies.get(item.account_id) ?? "RUB",
        occurredAt: item.occurred_at,
      })));
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "Не удалось применить фильтры.");
    } finally {
      setLoading(false);
    }
  };

  const sumInDisplayCurrency = (field: "current_balance" | "income_this_month" | "expenses_this_month") => {
    if (!dashboard) return null;
    const values = dashboard.accounts.map((account) =>
      convertAmount(account[field], account.currency, displayCurrency, exchangeRates),
    );
    if (values.some((value) => value === null)) return null;
    return values.reduce<string>((total, value) => decimalAdd(total, value ?? "0"), "0");
  };
  const balance = sumInDisplayCurrency("current_balance");
  const incomeThisMonth = sumInDisplayCurrency("income_this_month");
  const expensesThisMonth = sumInDisplayCurrency("expenses_this_month");
  const filtered = transactions.filter((item) =>
    [item.title, item.category].join(" ").toLowerCase().includes(query.toLowerCase()),
  );
  const transactionCurrency = accounts.find(
    (account) => account.account_id === selectedAccountId,
  )?.currency ?? editingTransaction?.currency ?? "RUB";
  const transactionStep = 10 ** -currencyFractionDigits(transactionCurrency);

  const addTransaction = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!title.trim()) return;
    setApiError(null);
    try {
      const normalizedAmount = normalizeCurrencyAmount(amount, transactionCurrency);
      if (editingTransaction) {
        await moneyApi.updateTransaction(editingTransaction.id, {
          kind,
          amount: normalizedAmount,
          category: category.trim() || null,
          description: title.trim(),
          occurred_at: new Date(occurredAt).toISOString(),
        });
      } else {
        if (!selectedAccountId) {
          setApiError("Сначала создайте счёт через Telegram-бота, затем повторите попытку.");
          return;
        }
        await moneyApi.createTransaction({
          account_id: selectedAccountId,
          kind,
          amount: normalizedAmount,
          category: category.trim() || undefined,
          description: title.trim(),
          occurred_at: new Date(occurredAt).toISOString(),
        });
      }
      setTitle("");
      setAmount("");
      setCategory("");
      setOccurredAt(toLocalDateTimeInput(new Date()));
      setEditingTransaction(null);
      setModalOpen(false);
      await refreshData();
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "Не удалось сохранить операцию.");
    }
  };

  const openAdd = (nextKind: Kind = "expense") => {
    setEditingTransaction(null);
    setTitle("");
    setAmount("");
    setCategory("");
    setOccurredAt(toLocalDateTimeInput(new Date()));
    setKind(nextKind);
    setModalOpen(true);
  };

  const openEdit = (item: Transaction) => {
    setEditingTransaction(item);
    setKind(item.kind);
    setTitle(item.title);
    setAmount(String(item.amount));
    setCategory(item.category === "Без категории" ? "" : item.category);
    setOccurredAt(toLocalDateTimeInput(new Date(item.occurredAt)));
    setSelectedAccountId(item.accountId);
    setModalOpen(true);
  };

  const removeTransaction = async (item: Transaction) => {
    if (!window.confirm(`Удалить операцию «${item.title}»?`)) return;
    setApiError(null);
    try {
      await moneyApi.deleteTransaction(item.id);
      await refreshData();
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "Не удалось удалить операцию.");
    }
  };

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileNav ? "sidebar-open" : ""}`}>
        <div className="brand"><div className="brand-mark"><Activity size={21} /></div><span>money<span className="brand-light">mind</span></span></div>
        <div className="workspace-label">ЛИЧНОЕ ПРОСТРАНСТВО</div>
        <nav className="side-nav">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button key={id} className={`nav-link ${page === id ? "active" : ""}`} onClick={() => { setPage(id); setMobileNav(false); }}>
              <Icon size={18} strokeWidth={1.8} /><span>{label}</span>{id === "transactions" && <span className="nav-count">{transactions.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button className={`nav-link ${page === "settings" ? "active" : ""}`} onClick={() => { setPage("settings"); setMobileNav(false); }}><Settings size={18} /><span>Настройки</span></button>
        </div>
      </aside>

      {mobileNav && <button className="mobile-scrim" aria-label="Закрыть меню" onClick={() => setMobileNav(false)} />}
      <main className="main-area">
        <header className="topbar">
          <button className="icon-button mobile-menu" aria-label="Открыть меню" onClick={() => setMobileNav(true)}><Menu size={20} /></button>
          <div className="breadcrumb">Моё пространство <span>/</span> <strong>{navItems.find((item) => item.id === page)?.label ?? "Настройки"}</strong></div>
          <div className="top-actions"><span className="date-label"><CalendarDays size={15} /> {new Date().toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" })}</span></div>
        </header>

        <div className="content">
          {loading && <div className="demo-notice"><ShieldCheck size={15} /><span>Загрузка финансовых данных…</span><span className="notice-dot" /></div>}
          {apiError && <div className="demo-notice notice-error"><ShieldCheck size={15} /><span>{apiError}</span><span className="notice-dot" /></div>}
          {!loading && accounts.length === 0 ? (
            <InitialSetup onCreate={async (name, currency, openingBalance) => {
              await moneyApi.createAccount({ name, currency, opening_balance: openingBalance });
              await refreshData();
            }} />
          ) : (
            <>
              <div className="demo-notice"><ShieldCheck size={15} /><span>Данные отображаются в валюте: {displayCurrency}</span><span className="notice-dot" /></div>
              {rateError && <div className="demo-notice notice-error"><ShieldCheck size={15} /><span>{rateError} Суммы в других валютах временно не конвертируются.</span><span className="notice-dot" /></div>}{!rateError && rateStale && <div className="demo-notice notice-error"><ShieldCheck size={15} /><span>Поставщик курсов временно недоступен. Используются сохранённые курсы от {rateDate}; проверьте их актуальность.</span><span className="notice-dot" /></div>}
              {page === "overview" && <Overview transactions={transactions} balance={balance} incomeThisMonth={incomeThisMonth} expensesThisMonth={expensesThisMonth} currency={displayCurrency} rates={exchangeRates} spending={spendingData} primaryAccountName="Сводно" onAdd={openAdd} onEdit={openEdit} onDelete={removeTransaction} onPage={setPage} />}
              {page === "transactions" && <Transactions items={filtered} query={query} onQuery={setQuery} onAdd={openAdd} onEdit={openEdit} onDelete={removeTransaction} accounts={accounts} onApplyFilters={applyTransactionFilters} displayCurrency={displayCurrency} rates={exchangeRates} />}
              {page === "accounts" && <Accounts accounts={accounts} summaries={dashboard?.accounts ?? []} displayCurrency={displayCurrency} rates={exchangeRates} />}
              {page === "recurring" && <RecurringPaymentsPage payments={recurringPayments} forecast={recurringForecast} accounts={accounts} displayCurrency={displayCurrency} rates={exchangeRates} onCreate={async (payload) => { await moneyApi.createRecurringPayment(payload); await refreshData(); }} onUpdate={async (id, payload) => { await moneyApi.updateRecurringPayment(id, payload); await refreshData(); }} onToggle={async (item) => { await moneyApi.updateRecurringPayment(item.id, { is_active: !item.is_active }); await refreshData(); }} onPay={async (item) => { await moneyApi.markRecurringPaymentPaid(item.id); await refreshData(); }} onDelete={async (item) => { if (window.confirm(`Удалить регулярный платёж «${item.name}»?`)) { await moneyApi.deleteRecurringPayment(item.id); await refreshData(); } }} />}
              {page === "budgets" && <Budgets accounts={accounts} onChanged={refreshData} />}
              {page === "goals" && <FinancialGoals accounts={accounts} />}
              {page === "wealth" && <WealthPlanningPage accounts={accounts} />}
              {page === "analytics" && <Analytics summary={dashboard} displayCurrency={displayCurrency} rates={exchangeRates} />}
              {page === "settings" && <SettingsPage accounts={accounts} displayCurrency={displayCurrency} rateDate={rateDate} rateError={rateError} rateStale={rateStale} onSave={async (currency) => { await moneyApi.updatePreferences(currency); await refreshData(); }} />}
            </>
          )}
        </div>
      </main>

      {modalOpen && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) { setModalOpen(false); setEditingTransaction(null); } }}>
        <form className="transaction-modal" onSubmit={addTransaction}>
          <div className="modal-head"><div><span className="eyebrow">{editingTransaction ? "РЕДАКТИРОВАНИЕ" : "НОВАЯ ОПЕРАЦИЯ"}</span><h2>{editingTransaction ? "Изменить операцию" : "Добавить операцию"}</h2></div><button type="button" className="icon-button" onClick={() => { setModalOpen(false); setEditingTransaction(null); }} aria-label="Закрыть"><X size={19} /></button></div>
          <div className="segmented"><button type="button" className={kind === "expense" ? "selected expense-selected" : ""} onClick={() => setKind("expense")}><ArrowUpRight size={16} /> Расход</button><button type="button" className={kind === "income" ? "selected income-selected" : ""} onClick={() => setKind("income")}><ArrowDownLeft size={16} /> Доход</button></div>
          {!editingTransaction && <><label className="field-label" htmlFor="transaction-account">Счёт списания / зачисления</label><select id="transaction-account" className="text-input" value={selectedAccountId} onChange={(event) => setSelectedAccountId(event.target.value)} required disabled={accounts.length === 0}>{accounts.map((account) => <option key={account.account_id} value={account.account_id}>{account.name} · {account.currency}</option>)}</select></>}
          <label className="field-label">Дата и время операции</label><input className="text-input" type="datetime-local" value={occurredAt} onChange={(event) => setOccurredAt(event.target.value)} required />
          <label className="field-label">Сумма</label><div className="amount-input"><input autoFocus type="number" min={transactionStep} step={transactionStep} placeholder="0.00" value={amount} onChange={(event) => setAmount(event.target.value)} required /><span>{accounts.find((account) => account.account_id === selectedAccountId)?.currency ?? "—"}</span></div>
          <label className="field-label" htmlFor="transaction-title">Название</label><input id="transaction-title" className="text-input" placeholder="Например, Продукты" value={title} onChange={(event) => setTitle(event.target.value)} required />
          <label className="field-label" htmlFor="transaction-category">Категория</label><input id="transaction-category" className="text-input" maxLength={80} placeholder="Например, Продукты" value={category} onChange={(event) => setCategory(event.target.value)} />
          {!editingTransaction && accounts.length === 0 && <p className="field-hint">У вас пока нет счетов. Создайте счёт командой /account в Telegram-боте.</p>}
          <div className="modal-actions"><button type="button" className="button-secondary" onClick={() => { setModalOpen(false); setEditingTransaction(null); }}>Отмена</button><button type="submit" className="button-primary" disabled={!editingTransaction && accounts.length === 0}><Check size={16} /> {editingTransaction ? "Сохранить изменения" : "Сохранить операцию"}</button></div>
        </form>
      </div>}
    </div>
  );
}

function InitialSetup({ onCreate }: { onCreate: (name: string, currency: string, openingBalance: string) => Promise<void> }) {
  const [name, setName] = useState("");
  const [currency, setCurrency] = useState("");
  const [openingBalance, setOpeningBalance] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const normalizedBalance = normalizeCurrencyAmount(openingBalance, currency, true);
      await onCreate(name.trim(), currency, normalizedBalance);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось создать счёт.");
    } finally {
      setSaving(false);
    }
  };

  return <section className="setup-wrap">
    <form className="panel setup-card" onSubmit={submit}>
      <div className="setup-mark"><Wallet size={25} /></div>
      <span className="eyebrow">НАЧАЛО РАБОТЫ</span>
      <h1>Добро пожаловать в MoneyMind</h1>
      <p>Настроим ваше финансовое пространство. Выберите основную валюту и создайте первый счёт.</p>
      <label className="field-label" htmlFor="setup-account-name">Название счёта</label>
      <input id="setup-account-name" className="text-input" placeholder="Например, Основной счёт" value={name} onChange={(event) => setName(event.target.value)} maxLength={100} required />
      <label className="field-label" htmlFor="setup-currency">Основная валюта</label>
      <select id="setup-currency" className="text-input" value={currency} onChange={(event) => setCurrency(event.target.value)} required>
        <option value="" disabled>Выберите валюту</option>
        <option value="RUB">Российский рубль (₽)</option>
        <option value="USD">Доллар США ($)</option>
        <option value="EUR">Евро (€)</option>
      </select>
      <label className="field-label" htmlFor="setup-opening-balance">Начальный баланс</label>
      <input id="setup-opening-balance" className="text-input" type="number" min="0" step={currency ? 10 ** -currencyFractionDigits(currency) : 0.01} placeholder="0.00" value={openingBalance} onChange={(event) => setOpeningBalance(event.target.value)} required />
      {error && <p className="setup-error">{error}</p>}
      <button className="button-primary setup-submit" type="submit" disabled={saving || !name.trim() || !currency}>{saving ? "Создаём счёт…" : "Создать счёт и продолжить"} <ArrowUpRight size={16} /></button>
      <span className="setup-footnote">Никакие суммы не будут добавлены автоматически. Вы сами укажете начальный баланс счёта.</span>
    </form>
  </section>;
}

function PageHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action}</div>;
}

function Overview({ transactions, balance, incomeThisMonth, expensesThisMonth, currency, rates, spending, primaryAccountName, onAdd, onEdit, onDelete, onPage }: { transactions: Transaction[]; balance: string | null; incomeThisMonth: string | null; expensesThisMonth: string | null; currency: string; rates: Record<string, string>; spending: ApiSpendingCategory[]; primaryAccountName: string; onAdd: (kind?: Kind) => void; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void; onPage: (page: Page) => void }) {
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Доброе утро" : hour < 18 ? "Добрый день" : "Добрый вечер";
  const grouped = new Map<string, string>();
  for (const item of spending) {
    const value = convertAmount(item.amount, item.currency, currency, rates);
    if (value !== null) grouped.set(item.category, decimalAdd(grouped.get(item.category) ?? "0", value));
  }
  const chartData = [...grouped.entries()].map(([category, value], index) => ({
    category, value: decimalToNumber(value), exactValue: value, color: categoryColors[index % categoryColors.length],
  }));
  const totalSpending = [...grouped.values()].reduce((sum, value) => decimalAdd(sum, value), "0");
  return <>
    <PageHeading eyebrow={new Date().toLocaleDateString("ru-RU", { weekday: "long", day: "numeric", month: "long" }).toUpperCase()} title={greeting} description="Актуальная картина ваших финансов." action={<button className="button-primary" onClick={() => onAdd("expense")}><Plus size={17} /> Новая операция</button>} />
    <section className="summary-grid">
      <div className="balance-card"><div className="card-topline"><span>Баланс всех счетов</span><span className="balance-chip"><span /> {primaryAccountName}</span></div><div className="balance-value">{balance === null ? "—" : money(balance, currency)}</div><div className="balance-caption"><span>Пересчитано в выбранную валюту</span></div></div>
      <div className="metric-card"><div className="metric-icon income-icon"><ArrowDownLeft size={18} /></div><span className="metric-label">Доходы за месяц</span><strong>{incomeThisMonth === null ? "—" : money(incomeThisMonth, currency)}</strong><span className="metric-trend positive">По данным операций всех счетов</span></div>
      <div className="metric-card"><div className="metric-icon expense-icon"><ArrowUpRight size={18} /></div><span className="metric-label">Расходы за месяц</span><strong>{expensesThisMonth === null ? "—" : money(expensesThisMonth, currency)}</strong><span className="metric-trend negative">По данным операций всех счетов</span></div>
    </section>
    <section className="dashboard-grid">
      <div className="panel trend-panel"><div className="panel-heading"><div><h3>Денежный поток</h3><p>История доходов и расходов</p></div></div><div className="empty-state">График появится, когда будет доступна история за несколько периодов.</div></div>
      <div className="panel spending-panel"><div className="panel-heading"><div><h3>Структура расходов</h3><p>Распределение по категориям за текущий месяц</p></div></div>
        {chartData.length ? <>
          <div className="donut-wrap"><ResponsiveContainer width="100%" height="100%"><PieChart margin={{ top: 10, right: 12, bottom: 10, left: 12 }}><Pie data={chartData} dataKey="value" nameKey="category" cx="50%" cy="50%" innerRadius="54%" outerRadius="72%" paddingAngle={2} stroke="none">{chartData.map((item) => <Cell key={item.category} fill={item.color} />)}</Pie><Tooltip formatter={(value, name) => money(chartData.find((item) => item.category === String(name))?.exactValue ?? String(value), currency)} contentStyle={{ background: "#1c2520", border: "1px solid #35443a", borderRadius: 12, color: "#edf4ef" }} /></PieChart></ResponsiveContainer><div className="donut-center"><strong>{money(totalSpending, currency)}</strong><span>расходы</span></div></div>
          <div className="category-legend">{chartData.map((item) => <div key={item.category}><span><i style={{ background: item.color }} />{item.category}</span><strong>{money(item.exactValue, currency)}</strong></div>)}</div>
        </> : <div className="empty-state">В этом месяце пока нет расходов для распределения по категориям.</div>}
      </div>
    </section>
    <section className="panel recent-panel"><div className="panel-heading"><div><h3>Последние операции</h3><p>Недавняя активность по счетам</p></div><button className="text-button" onClick={() => onPage("transactions")}>Все операции <span>→</span></button></div><TransactionRows items={transactions.slice(0, 4)} onEdit={onEdit} onDelete={onDelete} displayCurrency={currency} rates={rates} />{transactions.length === 0 && <div className="empty-state">Операций пока нет. Добавьте первую операцию.</div>}</section>
  </>;
}

function TransactionRows({ items, onEdit, onDelete, displayCurrency, rates }: { items: Transaction[]; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void; displayCurrency: string; rates: Record<string, string> }) {
  return <div className="transaction-list">{items.map((item) => <div className="transaction-row" key={item.id}><div className="transaction-symbol">{item.icon}</div><div className="transaction-main"><strong>{item.title}</strong><span>{item.category} · {item.date}</span></div><div className="transaction-account">{item.account}</div><strong className={`transaction-amount ${item.kind === "income" ? "positive" : ""}`}>{item.kind === "income" ? "+" : "−"}{formatDisplayMoney(item.amount, item.currency, displayCurrency, rates)}</strong><div className="transaction-actions"><button type="button" className="row-action" aria-label="Редактировать операцию" title="Редактировать" onClick={() => onEdit(item)}><Pencil size={14} /></button><button type="button" className="row-action danger-action" aria-label="Удалить операцию" title="Удалить" onClick={() => onDelete(item)}><Trash2 size={14} /></button></div></div>)}</div>;
}

function Transactions({ items, query, onQuery, onAdd, onEdit, onDelete, accounts, onApplyFilters, displayCurrency, rates }: { items: Transaction[]; query: string; onQuery: (value: string) => void; onAdd: (kind?: Kind) => void; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void; accounts: ApiAccount[]; onApplyFilters: (filters: TransactionFilters) => void; displayCurrency: string; rates: Record<string, string> }) {
  const [accountId, setAccountId] = useState("");
  const [kindFilter, setKindFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const submitFilters = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onApplyFilters({
      accountId: accountId || undefined,
      kind: kindFilter ? kindFilter as Kind : undefined,
      category: categoryFilter.trim() || undefined,
      dateFrom: dateFrom || undefined,
      dateTo: dateTo || undefined,
    });
  };

  const clearFilters = () => {
    setAccountId("");
    setKindFilter("");
    setCategoryFilter("");
    setDateFrom("");
    setDateTo("");
    onApplyFilters({});
  };

  return <><PageHeading eyebrow="УПРАВЛЕНИЕ ФИНАНСАМИ" title="Операции" description="Все ваши доходы и расходы в одном месте." action={<button className="button-primary" onClick={() => onAdd()}><Plus size={17} /> Добавить</button>} /><div className="panel transactions-panel"><div className="toolbar"><div className="search-field"><Search size={17} /><input placeholder="Поиск по операциям..." value={query} onChange={(event) => onQuery(event.target.value)} /></div><button className="button-secondary export-button" disabled><Download size={16} /> Экспорт</button></div>
    <form className="transaction-filters" onSubmit={submitFilters}>
      <label className="filter-field"><span>Счёт</span><select className="text-input" value={accountId} onChange={(event) => setAccountId(event.target.value)}><option value="">Все счета</option>{accounts.map((account) => <option key={account.account_id} value={account.account_id}>{account.name}</option>)}</select></label>
      <label className="filter-field"><span>Тип</span><select className="text-input" value={kindFilter} onChange={(event) => setKindFilter(event.target.value)}><option value="">Все операции</option><option value="income">Доходы</option><option value="expense">Расходы</option></select></label>
      <label className="filter-field"><span>Категория</span><input className="text-input" maxLength={80} placeholder="Например, Продукты" value={categoryFilter} onChange={(event) => setCategoryFilter(event.target.value)} /></label>
      <label className="filter-field"><span>С даты</span><input className="text-input" type="date" value={dateFrom} max={dateTo || undefined} onChange={(event) => setDateFrom(event.target.value)} /></label>
      <label className="filter-field"><span>По дату</span><input className="text-input" type="date" value={dateTo} min={dateFrom || undefined} onChange={(event) => setDateTo(event.target.value)} /></label>
      <div className="filter-actions"><button type="submit" className="button-primary"><Filter size={15} /> Применить</button><button type="button" className="button-secondary" onClick={clearFilters}>Сбросить</button></div>
    </form>
    <div className="table-heading"><span>ОПЕРАЦИЯ</span><span>СЧЁТ</span><span>СУММА</span></div><TransactionRows items={items} onEdit={onEdit} onDelete={onDelete} displayCurrency={displayCurrency} rates={rates} />{items.length === 0 && <div className="empty-state">Операции не найдены</div>}</div></>;
}

function Accounts({ accounts, summaries, displayCurrency, rates }: { accounts: ApiAccount[]; summaries: DashboardSummary["accounts"]; displayCurrency: string; rates: Record<string, string> }) {
  return <><PageHeading eyebrow="ВАШИ ДЕНЬГИ" title="Счета" description="Счета, которые подключены к вашему финансовому пространству." /><div className="account-grid">{accounts.map((account) => {
    const summary = summaries.find((item) => item.account_id === account.account_id);
    const balance = summary?.current_balance ?? account.opening_balance;
    return <div className="account-card primary-account" key={account.account_id}>
      <div className="account-card-top"><div className="account-chip"><Wallet size={19} /></div><span>СЧЁТ <Ellipsis size={18} /></span></div>
      <div className="account-number">{account.name}</div>
      <div className="account-bottom"><div><span>Доступный баланс</span><strong>{formatDisplayMoney(balance, account.currency, displayCurrency, rates)}</strong><small>Валюта счёта: {account.currency}</small></div><span className="account-currency">{displayCurrency}</span></div>
    </div>;
  })}{accounts.length === 0 && <div className="add-account-card"><div className="add-account-icon"><Wallet size={21} /></div><strong>Счетов пока нет</strong><span>Создайте первый счёт командой /account в Telegram-боте.</span></div>}</div><div className="panel account-info"><h3>Сводка по счетам</h3><div className="info-row"><span>Всего счетов</span><strong>{accounts.length}</strong></div><div className="info-row"><span>Валюты счетов</span><strong>{[...new Set(accounts.map((account) => account.currency))].join(", ") || "—"}</strong></div><div className="info-row"><span>Валюта отображения</span><strong>{displayCurrency}</strong></div></div></>;
}

function Budgets({ accounts, onChanged }: { accounts: ApiAccount[]; onChanged: () => Promise<void> }) {
  const [items, setItems] = useState<Awaited<ReturnType<typeof moneyApi.getBudgets>>>([]);
  const [category, setCategory] = useState("");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState(accounts[0]?.currency ?? "");
  const [accountId, setAccountId] = useState("");
  const [period, setPeriod] = useState("monthly");
  const [startsOn, setStartsOn] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setItems(await moneyApi.getBudgets());
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось загрузить бюджеты.");
    }
  };
  useEffect(() => { void load(); }, []);

  const reset = () => {
    setCategory("");
    setAmount("");
    setAccountId("");
    setPeriod("monthly");
    setStartsOn("");
    setEditingId(null);
  };
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!category.trim() || !currency || !startsOn) return;
    setSaving(true);
    setError(null);
    try {
      const normalizedAmount = normalizeCurrencyAmount(amount, currency);
      const payload = {
        account_id: accountId || null,
        category: category.trim(),
        amount: normalizedAmount,
        currency,
        period,
        starts_on: startsOn,
      };
      if (editingId) await moneyApi.updateBudget(editingId, payload);
      else await moneyApi.createBudget(payload);
      reset();
      await load();
      await onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось сохранить бюджет.");
    } finally {
      setSaving(false);
    }
  };
  const edit = (item: (typeof items)[number]) => {
    setEditingId(item.id);
    setCategory(item.category);
    setAmount(item.amount);
    setCurrency(item.currency);
    setAccountId(item.account_id ?? "");
    setPeriod(item.period);
    setStartsOn(item.starts_on);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const remove = async (id: string) => {
    if (!window.confirm("Удалить этот бюджет?")) return;
    try {
      await moneyApi.deleteBudget(id);
      await load();
      await onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось удалить бюджет.");
    }
  };

  return <>
    <PageHeading eyebrow="ПЛАНИРОВАНИЕ" title="Бюджеты" description="Устанавливайте лимиты и следите за фактическими расходами по категориям." />
    <form className="panel recurring-form" onSubmit={submit}>
      <div className="panel-heading"><div><h3>{editingId ? "Изменить бюджет" : "Новый бюджет"}</h3><p>Расходы учитываются только в выбранной валюте и периоде.</p></div></div>
      <label className="field-label">Категория расходов<input className="text-input" value={category} onChange={event => setCategory(event.target.value)} maxLength={80} placeholder="Например, продукты" required /></label>
      <div className="recurring-form-grid">
        <label className="field-label">Лимит<input className="text-input" type="number" min={currency ? 10 ** -currencyFractionDigits(currency) : 0.01} step={currency ? 10 ** -currencyFractionDigits(currency) : 0.01} value={amount} onChange={event => setAmount(event.target.value)} placeholder="0.00" required /></label>
        <label className="field-label">Валюта<select className="text-input" value={currency} onChange={event => setCurrency(event.target.value)} required>{[...new Set(accounts.map(account => account.currency))].map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      </div>
      <div className="recurring-form-grid">
        <label className="field-label">Счёт<select className="text-input" value={accountId} onChange={event => { setAccountId(event.target.value); const selected = accounts.find(account => account.account_id === event.target.value); if (selected) setCurrency(selected.currency); }}><option value="">Все счета в выбранной валюте</option>{accounts.map(account => <option key={account.account_id} value={account.account_id}>{account.name} · {account.currency}</option>)}</select></label>
        <label className="field-label">Период<select className="text-input" value={period} onChange={event => setPeriod(event.target.value)}><option value="weekly">Неделя</option><option value="monthly">Месяц</option><option value="yearly">Год</option></select></label>
      </div>
      <label className="field-label">Начало периода<input className="text-input" type="date" value={startsOn} onChange={event => setStartsOn(event.target.value)} required /></label>
      {error && <p className="setup-error">{error}</p>}
      <div className="recurring-form-grid"><button className="button-primary" type="submit" disabled={saving || !accounts.length}>{saving ? "Сохраняем…" : editingId ? "Сохранить изменения" : "Создать бюджет"}</button>{editingId && <button className="button-secondary" type="button" onClick={reset}>Отмена</button>}</div>
    </form>
    <section className="panel recurring-list">
      <div className="panel-heading"><div><h3>Ваши бюджеты</h3><p>Данные рассчитаны по сохранённым операциям, без демонстрационных значений.</p></div></div>
      {items.length ? items.map(item => {
        const percent = Math.max(0, Number(item.usage_percent));
        const exceeded = decimalCompare(item.spent, item.amount) > 0;
        return <article className="recurring-item" key={item.id}>
          <div className="recurring-item-main"><strong>{item.category}</strong><span>{item.account_id ? accounts.find(account => account.account_id === item.account_id)?.name ?? "Счёт" : "Все счета"} · {item.period === "weekly" ? "Неделя" : item.period === "yearly" ? "Год" : "Месяц"} · {new Date(item.current_period_start + "T00:00:00").toLocaleDateString("ru-RU")}–{new Date(item.current_period_end + "T00:00:00").toLocaleDateString("ru-RU")}</span><small>Потрачено {money(item.spent, item.currency)} из {money(item.amount, item.currency)} · Остаток {money(item.remaining, item.currency)}</small><div className="progress-track"><div className={exceeded ? "progress-fill danger" : "progress-fill"} style={{ width: `${Math.min(percent, 100)}%` }} /></div><small>{percent.toFixed(1)}% использовано{percent >= 80 ? percent >= 100 ? " · Лимит превышен" : " · Приближение к лимиту" : ""}</small></div>
          <div className="recurring-item-actions"><button type="button" className="button-secondary" onClick={() => edit(item)}>Изменить</button><button type="button" className="row-action danger-action" aria-label="Удалить бюджет" onClick={() => void remove(item.id)}><Trash2 size={15} /></button></div>
        </article>;
      }) : <div className="empty-state">Бюджеты пока не созданы. Добавьте первый лимит расходов выше.</div>}
    </section>
  </>;
}

function Analytics({ summary, displayCurrency, rates }: { summary: DashboardSummary | null; displayCurrency: string; rates: Record<string, string> }) {
  const aggregate = (field: "income_this_month" | "expenses_this_month") => {
    if (!summary) return null;
    const values = summary.accounts.map((account) =>
      convertAmount(account[field], account.currency, displayCurrency, rates),
    );
    if (values.some((value) => value === null)) return null;
    return values.reduce<string>((total, value) => decimalAdd(total, value ?? "0"), "0");
  };
  const income = aggregate("income_this_month");
  const expenses = aggregate("expenses_this_month");
  const savings = income === null || expenses === null ? null : decimalSubtract(income, expenses);
  const savingsRate = income !== null && decimalCompare(income, "0") > 0 && savings !== null ? decimalPercent(savings, income) : "0";
  return <><PageHeading eyebrow="ФИНАНСОВАЯ КАРТИНА" title="Аналитика" description="Показатели рассчитаны по реальным операциям всех счетов и пересчитаны в выбранную валюту." /><div className="analytics-kpis"><div className="panel"><span>Доходы за месяц</span><strong className="positive">{income === null ? "—" : money(income, displayCurrency)}</strong></div><div className="panel"><span>Расходы за месяц</span><strong>{expenses === null ? "—" : money(expenses, displayCurrency)}</strong></div><div className="panel"><span>Разница</span><strong className={savings !== null && decimalCompare(savings, "0") >= 0 ? "positive" : ""}>{savings === null ? "—" : money(savings, displayCurrency)}</strong><small>{income !== null && decimalCompare(income, "0") > 0 ? `Доля доходов: ${decimalToNumber(savingsRate).toFixed(1)}%` : "Нет данных для расчёта"}</small></div></div><div className="panel analytics-chart-panel"><div className="panel-heading"><div><h3>Динамика финансов</h3><p>Исторический график появится после накопления данных за несколько месяцев.</p></div></div><div className="empty-state">Пока недостаточно истории для достоверного графика.</div></div></>;
}

function SettingsPage({ accounts, displayCurrency, rateDate, rateError, rateStale, onSave }: { accounts: ApiAccount[]; displayCurrency: string; rateDate: string; rateError: string | null; rateStale: boolean; onSave: (currency: string) => Promise<void> }) {
  const currencies = [...new Set(["RUB", "USD", "EUR", "GBP", "KZT", "CNY", ...accounts.map((account) => account.currency)])].sort();
  const [selected, setSelected] = useState(displayCurrency);
  const [saving, setSaving] = useState(false);
  useEffect(() => setSelected(displayCurrency), [displayCurrency]);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    try { await onSave(selected); } finally { setSaving(false); }
  };
  return <><PageHeading eyebrow="ПЕРСОНАЛИЗАЦИЯ" title="Настройки" description="Настройте отображение финансовых данных." />
    <form className="panel settings-list" onSubmit={submit}>
      <div className="settings-item"><div><strong>Валюта отображения</strong><span>Счета, операции, сводки и регулярные платежи пересчитываются в выбранную валюту. Исходные суммы не меняются.</span></div><select className="text-input settings-currency-select" value={selected} onChange={(event) => setSelected(event.target.value)}>{currencies.map((currency) => <option key={currency} value={currency}>{currency}</option>)}</select></div>
      <div className="settings-item"><div><strong>Курс конвертации</strong><span>{rateError ?? (rateDate ? `${rateStale ? "Сохранённый курс (резервный режим): " : "Последнее обновление источника: "}${rateDate}` : "Для счетов в выбранной валюте конвертация не требуется.")}</span></div><span className={rateError || rateStale ? "status-pill status-error" : "status-pill"}>{rateError ? "Недоступен" : rateStale ? "Устаревший" : "Автоматически"}</span></div>
      <div className="settings-item"><div><strong>Валюты счетов</strong><span>Валюта каждого счёта остаётся исходной</span></div><strong>{[...new Set(accounts.map((account) => account.currency))].join(", ") || "—"}</strong></div>
      <div className="settings-item"><div><strong>Безопасность</strong><span>Подключение Telegram и управление сессиями</span></div><ShieldCheck size={19} className="muted-icon" /></div>
      <div className="settings-submit"><button className="button-primary" type="submit" disabled={saving || selected === displayCurrency}>{saving ? "Сохраняем…" : "Сохранить настройки"}</button></div>
    </form></>;
}

function RecurringPaymentsPage({ payments, forecast, accounts, displayCurrency, rates, onCreate, onUpdate, onToggle, onPay, onDelete }: {
  payments: ApiRecurringPayment[];
  forecast: ApiRecurringForecast | null;
  accounts: ApiAccount[];
  displayCurrency: string;
  rates: Record<string, string>;
  onCreate: (payload: CreateRecurringPaymentPayload) => Promise<void>;
  onUpdate: (id: string, payload: CreateRecurringPaymentPayload) => Promise<void>;
  onToggle: (item: ApiRecurringPayment) => Promise<void>;
  onPay: (item: ApiRecurringPayment) => Promise<void>;
  onDelete: (item: ApiRecurringPayment) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState("");
  const [kind, setKind] = useState<"income" | "expense">("expense");
  const [accountId, setAccountId] = useState(accounts[0]?.account_id ?? "");
  const [frequency, setFrequency] = useState<"weekly" | "monthly" | "yearly">("monthly");
  const [interval, setInterval] = useState("1");
  const [nextDueDate, setNextDueDate] = useState("");
  const [timezone, setTimezone] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!accounts.some((account) => account.account_id === accountId)) {
      setAccountId(accounts[0]?.account_id ?? "");
    }
  }, [accounts, accountId]);

  const converted = (forecast?.items ?? []).filter(item => item.kind === "expense").map((item) =>
    convertAmount(item.amount, item.currency, displayCurrency, rates),
  );
  const reserve = converted.some((value) => value === null)
    ? null
    : converted.reduce<string>((total, value) => decimalAdd(total, value ?? "0"), "0");

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (!name.trim() || !nextDueDate || !accountId) {
        throw new Error("Заполните название, счёт, сумму и дату следующего платежа.");
      }
      const accountCurrency = accounts.find((account) => account.account_id === accountId)?.currency ?? "RUB";
      const normalizedAmount = normalizeCurrencyAmount(amount, accountCurrency);
      const payload: CreateRecurringPaymentPayload = {
        account_id: accountId,
        name: name.trim(),
        amount: normalizedAmount,
        category: category.trim() || null,
        kind,
        frequency,
        interval: Number(interval),
        next_due_date: nextDueDate,
        timezone,
      };
      if (editingId) await onUpdate(editingId, payload);
      else await onCreate(payload);
      setEditingId(null);
      setName("");
      setAmount("");
      setCategory("");
      setKind("expense");
      setNextDueDate("");
      setInterval("1");
      setTimezone(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось сохранить регулярный платёж.");
    } finally {
      setSaving(false);
    }
  };

  const frequencyLabel = (item: ApiRecurringPayment) => {
    const unit = item.frequency === "weekly" ? "нед." : item.frequency === "monthly" ? "мес." : "г.";
    if (item.interval !== 1) return `Каждые ${item.interval} ${unit}`;
    return item.frequency === "weekly" ? "Еженедельно" : item.frequency === "monthly" ? "Ежемесячно" : "Ежегодно";
  };

  return <>
    <PageHeading eyebrow="ПЛАНИРОВАНИЕ ОБЯЗАТЕЛЬСТВ" title="Регулярные платежи" description="Планируйте регулярные доходы и расходы, следите за обязательствами и прогнозируйте будущий баланс." />
    <section className="summary-grid recurring-summary">
      <div className="balance-card"><div className="card-topline"><span>К отложению на 30 дней</span><span className="balance-chip"><span /> Прогноз</span></div><div className="balance-value">{reserve === null ? "—" : money(reserve, displayCurrency)}</div><div className="balance-caption"><span>Ожидаемая сумма расходов на 30 дней</span></div></div>
      <div className="metric-card"><div className="metric-icon expense-icon"><CalendarDays size={18} /></div><span className="metric-label">Событий в прогнозе</span><strong>{forecast?.items.length ?? 0}</strong><span className="metric-trend">Ближайшие 30 дней</span></div>
      <div className="metric-card"><div className="metric-icon income-icon"><Check size={18} /></div><span className="metric-label">Активные правила</span><strong>{payments.filter((item) => item.is_active).length}</strong><span className="metric-trend">Из {payments.length} созданных</span></div>
    </section>
    <div className="recurring-layout">
      <form className="panel recurring-form" onSubmit={submit}>
        <div className="panel-heading"><div><h3>{editingId ? "Изменить регулярную операцию" : "Добавить регулярную операцию"}</h3><p>Укажите тип, следующее событие и периодичность.</p></div></div>
        <label className="field-label" htmlFor="recurring-name">Название</label>
        <input id="recurring-name" className="text-input" placeholder="Например, Аренда квартиры" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} required />
        <label className="field-label" htmlFor="recurring-account">Счёт</label>
        <select id="recurring-account" className="text-input" value={accountId} onChange={(event) => setAccountId(event.target.value)} required disabled={!accounts.length}>
          {accounts.map((account) => <option key={account.account_id} value={account.account_id}>{account.name} · {account.currency}</option>)}
        </select>
        <label className="field-label" htmlFor="recurring-amount">Сумма</label>
        <div className="amount-input"><input id="recurring-amount" type="number" min={10 ** -currencyFractionDigits(accounts.find((account) => account.account_id === accountId)?.currency ?? "RUB")} step={10 ** -currencyFractionDigits(accounts.find((account) => account.account_id === accountId)?.currency ?? "RUB")} placeholder="0.00" value={amount} onChange={(event) => setAmount(event.target.value)} required /><span>{accounts.find((account) => account.account_id === accountId)?.currency ?? "—"}</span></div>
        <label className="field-label">Тип операции<select className="text-input" value={kind} onChange={(event) => setKind(event.target.value as typeof kind)}><option value="expense">Расход</option><option value="income">Доход</option></select></label>
        <label className="field-label" htmlFor="recurring-category">Категория</label>
        <input id="recurring-category" className="text-input" placeholder="Например, Жильё или Подписки" value={category} onChange={(event) => setCategory(event.target.value)} maxLength={80} />
        <div className="recurring-form-grid">
          <label className="field-label">Периодичность<select className="text-input" value={frequency} onChange={(event) => setFrequency(event.target.value as typeof frequency)}><option value="weekly">Еженедельно</option><option value="monthly">Ежемесячно</option><option value="yearly">Ежегодно</option></select></label>
          <label className="field-label">Интервал<input className="text-input" type="number" min="1" max="120" value={interval} onChange={(event) => setInterval(event.target.value)} required /></label>
        </div>
        <label className="field-label" htmlFor="recurring-date">Дата следующего события</label>
        <input id="recurring-date" className="text-input" type="date" value={nextDueDate} onChange={(event) => setNextDueDate(event.target.value)} required />
        {error && <p className="setup-error">{error}</p>}
        <button className="button-primary recurring-submit" type="submit" disabled={saving || !accounts.length}>{saving ? "Сохраняем…" : editingId ? "Сохранить изменения" : "Добавить правило"} <Check size={16} /></button>
        {editingId && <button className="button-secondary recurring-cancel" type="button" onClick={() => { setEditingId(null); setName(""); setAmount(""); setCategory(""); setNextDueDate(""); setInterval("1"); }}>Отменить редактирование</button>}
      </form>
      <section className="panel recurring-list">
        <div className="panel-heading"><div><h3>Регулярные операции</h3><p>Фиксируйте событие после фактического получения или оплаты.</p></div></div>
        {payments.length ? payments.map((item) => <article className={`recurring-item ${item.is_active ? "" : "recurring-paused"}`} key={item.id}>
          <div className="recurring-item-main"><strong>{item.name}</strong><span>{item.kind === "income" ? "Доход" : "Расход"} · {item.category || "Без категории"} · {item.account_name} · {frequencyLabel(item)}</span><small>Следующий платёж: {new Date(`${item.next_due_date}T00:00:00`).toLocaleDateString("ru-RU")}</small></div>
          <div className="recurring-item-side"><strong className={item.kind === "income" ? "positive" : ""}>{item.kind === "income" ? "+" : "−"}{formatDisplayMoney(item.amount, item.currency, displayCurrency, rates)}</strong><span>{item.is_active ? "Активен" : "Приостановлен"}</span></div>
          <div className="recurring-item-actions">
            <button type="button" className="button-secondary" onClick={() => { setEditingId(item.id); setName(item.name); setAmount(item.amount); setCategory(item.category ?? ""); setKind(item.kind); setAccountId(item.account_id); setFrequency(item.frequency); setInterval(String(item.interval)); setNextDueDate(item.next_due_date); setTimezone(item.timezone); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Изменить</button>
            <button type="button" className="button-secondary" onClick={() => void onToggle(item)}>{item.is_active ? "Пауза" : "Возобновить"}</button>
            {item.is_active && <button type="button" className="button-primary" onClick={() => void onPay(item)}>{item.kind === "income" ? "Получено" : "Оплачено"}</button>}
            <button type="button" className="row-action danger-action" aria-label="Удалить регулярный платёж" onClick={() => void onDelete(item)}><Trash2 size={15} /></button>
          </div>
        </article>) : <div className="empty-state">Регулярных платежей пока нет. Добавьте подписку, аренду или другое обязательство.</div>}
      </section>
    </div>
    {forecast?.items.some((item) => item.overdue) && <div className="demo-notice notice-error"><ShieldCheck size={15} /><span>Есть просроченные регулярные платежи. Проверьте даты и отметьте оплаченные обязательства.</span></div>}
    <section className="panel recurring-forecast">
      <div className="panel-heading"><div><h3>Ближайшие события</h3><p>Прогноз на {forecast?.days ?? 30} дней. Суммы приведены к {displayCurrency}.</p></div></div>
      {forecast?.items.length ? forecast.items.map((item, index) => <div className="info-row" key={`${item.recurring_payment_id}-${item.due_date}-${index}`}><span>{item.name} · {new Date(`${item.due_date}T00:00:00`).toLocaleDateString("ru-RU")}{item.overdue ? " · Просрочен" : ""}</span><strong className={item.kind === "income" ? "positive" : ""}>{item.kind === "income" ? "+" : "−"}{formatDisplayMoney(item.amount, item.currency, displayCurrency, rates)}</strong></div>) : <div className="empty-state">На ближайшие 30 дней события не запланированы.</div>}
      <p className="field-hint">MoneyMind не проводит банковские операции автоматически. Кнопка «Оплачено» или «Получено» фиксирует соответствующий доход/расход в выбранном счёте и переносит дату следующего события.</p>
    </section>
  </>;
}

export default App;


function FinancialGoals({ accounts }: { accounts: ApiAccount[] }) {
  const [goals, setGoals] = useState<Awaited<ReturnType<typeof moneyApi.getGoals>>>([]);
  const [contributions, setContributions] = useState<Record<string, Awaited<ReturnType<typeof moneyApi.getGoalContributions>>>>({});
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [currency, setCurrency] = useState(accounts[0]?.currency ?? "");
  const [dueDate, setDueDate] = useState("");
  const [selectedGoal, setSelectedGoal] = useState("");
  const [contributionAmount, setContributionAmount] = useState("");
  const [contributionDate, setContributionDate] = useState(new Date().toISOString().slice(0, 10));
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const rows = await moneyApi.getGoals();
      setGoals(rows);
      if (rows.length && !rows.some(goal => goal.id === selectedGoal)) setSelectedGoal(rows[0].id);
      if (!rows.length) setSelectedGoal("");
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось загрузить финансовые цели.");
    }
  };
  useEffect(() => { void load(); }, []);
  useEffect(() => {
    if (!selectedGoal) return;
    moneyApi.getGoalContributions(selectedGoal)
      .then(rows => setContributions(current => ({ ...current, [selectedGoal]: rows })))
      .catch(cause => setError(cause instanceof Error ? cause.message : "Не удалось загрузить историю пополнений."));
  }, [selectedGoal]);

  const create = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim() || !currency) return;
    setBusy(true); setError(null);
    try {
      const targetAmount = normalizeCurrencyAmount(target, currency);
      const goal = await moneyApi.createGoal({ name: name.trim(), target_amount: targetAmount, currency, due_date: dueDate || null });
      setName(""); setTarget(""); setDueDate("");
      await load();
      setSelectedGoal(goal.id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось создать цель.");
    } finally { setBusy(false); }
  };
  const contribute = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedGoal || !contributionDate) return;
    setBusy(true); setError(null);
    try {
      const goalCurrency = goals.find((goal) => goal.id === selectedGoal)?.currency ?? "RUB";
      const contributionValue = normalizeCurrencyAmount(contributionAmount, goalCurrency);
      await moneyApi.contributeGoal(selectedGoal, { amount: contributionValue, contributed_on: contributionDate, note: note.trim() || null });
      setContributionAmount(""); setNote("");
      const [rows, history] = await Promise.all([moneyApi.getGoals(), moneyApi.getGoalContributions(selectedGoal)]);
      setGoals(rows); setContributions(current => ({ ...current, [selectedGoal]: history }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось внести пополнение.");
    } finally { setBusy(false); }
  };
  const remove = async (id: string) => {
    if (!window.confirm("Удалить финансовую цель вместе с историей пополнений?")) return;
    setBusy(true);
    try {
      await moneyApi.deleteGoal(id);
      setContributions(current => { const next = { ...current }; delete next[id]; return next; });
      await load();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось удалить цель."); }
    finally { setBusy(false); }
  };

  return <>
    <PageHeading eyebrow="ФИНАНСОВОЕ ПЛАНИРОВАНИЕ" title="Финансовые цели" description="Создавайте цели накоплений, фиксируйте каждое пополнение и отслеживайте необходимый темп." />
    <form className="panel recurring-form" onSubmit={create}>
      <div className="panel-heading"><div><h3>Новая цель</h3><p>Цель хранится в одной валюте; суммы разных валют не складываются.</p></div></div>
      <label className="field-label">Название<input className="text-input" value={name} onChange={event => setName(event.target.value)} maxLength={120} placeholder="Например, резервный фонд" required /></label>
      <div className="recurring-form-grid">
        <label className="field-label">Целевая сумма<input className="text-input" type="number" min={10 ** -currencyFractionDigits(currency || "RUB")} step={10 ** -currencyFractionDigits(currency || "RUB")} value={target} onChange={event => setTarget(event.target.value)} required /></label>
        <label className="field-label">Валюта<select className="text-input" value={currency} onChange={event => setCurrency(event.target.value)} required>{[...new Set(accounts.map(account => account.currency))].map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      </div>
      <label className="field-label">Желаемая дата достижения<input className="text-input" type="date" value={dueDate} onChange={event => setDueDate(event.target.value)} /></label>
      {error && <p className="setup-error">{error}</p>}
      <button className="button-primary" type="submit" disabled={busy || !accounts.length}>{busy ? "Сохраняем…" : "Создать цель"}</button>
    </form>
    <section className="panel recurring-list">
      <div className="panel-heading"><div><h3>Ваши цели</h3><p>Прогресс основан на истории фактических пополнений.</p></div></div>
      {goals.length ? goals.map(goal => {
        const progress = Math.min(100, decimalToNumber(decimalPercent(goal.current_amount, goal.target_amount)));
        return <article className="recurring-item" key={goal.id}>
          <div className="recurring-item-main">
            <strong>{goal.name}</strong>
            <span>{money(goal.current_amount, goal.currency)} из {money(goal.target_amount, goal.currency)}</span>
            <div className="progress-track"><div className="progress-fill" style={{ width: `${progress}%` }} /></div>
            <small>{progress.toFixed(1)}% · {goal.is_completed ? "Цель достигнута" : goal.monthly_required ? `Рекомендуемый взнос: ${money(goal.monthly_required, goal.currency)} в месяц` : goal.due_date ? "Срок прошёл или цель не требует ежемесячного расчёта" : "Срок достижения не задан"}{goal.due_date ? ` · до ${new Date(goal.due_date + "T00:00:00").toLocaleDateString("ru-RU")}` : ""}</small>
          </div>
          <div className="recurring-item-actions"><button type="button" className="button-secondary" onClick={() => setSelectedGoal(goal.id)}>Пополнить</button><button type="button" className="row-action danger-action" aria-label="Удалить цель" onClick={() => void remove(goal.id)}><Trash2 size={15} /></button></div>
        </article>;
      }) : <div className="empty-state">Целей пока нет. Создайте первую цель накоплений.</div>}
    </section>
    {selectedGoal && goals.some(goal => goal.id === selectedGoal) && <section className="panel recurring-form">
      <div className="panel-heading"><div><h3>Пополнение цели</h3><p>{goals.find(goal => goal.id === selectedGoal)?.name}</p></div></div>
      <form onSubmit={contribute}>
        <label className="field-label">Сумма пополнения<input className="text-input" type="number" min={10 ** -currencyFractionDigits(goals.find((goal) => goal.id === selectedGoal)?.currency ?? "RUB")} step={10 ** -currencyFractionDigits(goals.find((goal) => goal.id === selectedGoal)?.currency ?? "RUB")} value={contributionAmount} onChange={event => setContributionAmount(event.target.value)} required /></label>
        <div className="recurring-form-grid">
          <label className="field-label">Дата<input className="text-input" type="date" value={contributionDate} onChange={event => setContributionDate(event.target.value)} required /></label>
          <label className="field-label">Комментарий<input className="text-input" value={note} onChange={event => setNote(event.target.value)} maxLength={250} placeholder="Необязательно" /></label>
        </div>
        {error && <p className="setup-error">{error}</p>}
        <button className="button-primary" type="submit" disabled={busy || goals.find(goal => goal.id === selectedGoal)?.is_completed}>{busy ? "Сохраняем…" : "Добавить пополнение"}</button>
      </form>
      <div className="panel-heading"><div><h3>История пополнений</h3><p>Все записи привязаны к выбранной цели.</p></div></div>
      {(contributions[selectedGoal] ?? []).length ? contributions[selectedGoal].map(item => <div className="info-row" key={item.id}><span>{new Date(item.contributed_on + "T00:00:00").toLocaleDateString("ru-RU")} · {item.note || "Пополнение"}</span><strong className="positive">+{money(item.amount, goals.find(goal => goal.id === selectedGoal)?.currency)}</strong></div>) : <div className="empty-state">Пополнений пока нет.</div>}
    </section>}
  </>;
}


function WealthPlanningPage({ accounts }: { accounts: ApiAccount[] }) {
  const [netWorth, setNetWorth] = useState<Awaited<ReturnType<typeof moneyApi.getNetWorth>> | null>(null);
  const [cashFlow, setCashFlow] = useState<Awaited<ReturnType<typeof moneyApi.getCashFlow>> | null>(null);
  const [anomalies, setAnomalies] = useState<Awaited<ReturnType<typeof moneyApi.getAnomalies>> | null>(null);
  const [liabilities, setLiabilities] = useState<Awaited<ReturnType<typeof moneyApi.getLiabilities>>>([]);
  const [preferences, setPreferences] = useState<Awaited<ReturnType<typeof moneyApi.getNotificationPreferences>> | null>(null);
  const [name, setName] = useState("");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState(accounts[0]?.currency ?? "");
  const [dueDate, setDueDate] = useState("");
  const [editingLiabilityId, setEditingLiabilityId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [worth, flow, signals, debts, notificationSettings] = await Promise.all([
        moneyApi.getNetWorth(), moneyApi.getCashFlow(90), moneyApi.getAnomalies(),
        moneyApi.getLiabilities(), moneyApi.getNotificationPreferences(),
      ]);
      setNetWorth(worth); setCashFlow(flow); setAnomalies(signals);
      setLiabilities(debts); setPreferences(notificationSettings); setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось загрузить финансовое планирование.");
    }
  };
  useEffect(() => { void load(); }, []);

  const addLiability = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim() || !currency) return;
    setBusy(true); setError(null);
    try {
      const liabilityAmount = normalizeCurrencyAmount(amount, currency, true);
      const payload = { name: name.trim(), amount: liabilityAmount, currency, due_date: dueDate || null };
      if (editingLiabilityId) await moneyApi.updateLiability(editingLiabilityId, payload);
      else await moneyApi.createLiability(payload);
      setName(""); setAmount(""); setDueDate(""); setEditingLiabilityId(null); await load();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось сохранить обязательство."); }
    finally { setBusy(false); }
  };
  const savePreferences = async (next: NonNullable<typeof preferences>) => {
    setBusy(true); setError(null);
    try { setPreferences(await moneyApi.updateNotificationPreferences(next)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось сохранить уведомления."); }
    finally { setBusy(false); }
  };
  const removeLiability = async (id: string) => {
    if (!window.confirm("Удалить обязательство?")) return;
    setBusy(true);
    try { await moneyApi.deleteLiability(id); await load(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось удалить обязательство."); }
    finally { setBusy(false); }
  };
  const toggleLiability = async (id: string, active: boolean) => {
    setBusy(true);
    try { await moneyApi.updateLiability(id, { is_active: active }); await load(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось изменить обязательство."); }
    finally { setBusy(false); }
  };

  return <>
    <PageHeading eyebrow="ФИНАНСОВОЕ ПЛАНИРОВАНИЕ" title="Капитал и прогноз" description="Отслеживайте чистый капитал, будущие регулярные платежи, обязательства и необычные изменения расходов." />
    {error && <p className="setup-error">{error}</p>}
    <section className="panel recurring-list">
      <div className="panel-heading"><div><h3>Чистый капитал</h3><p>Активы минус обязательства. Разные валюты показаны отдельно, без фиктивной конвертации.</p></div></div>
      {netWorth?.by_currency.length ? netWorth.by_currency.map(item => <div className="info-row" key={item.currency}><span>{item.currency} · Активы {money(item.assets, item.currency)} · Долги {money(item.liabilities, item.currency)}</span><strong className={decimalCompare(item.net_worth, "0") >= 0 ? "positive" : "negative"}>{money(item.net_worth, item.currency)}</strong></div>) : <div className="empty-state">Нет данных для расчёта капитала. Добавьте счёт или обязательство.</div>}
    </section>
    <section className="panel recurring-list">
      <div className="panel-heading"><div><h3>Денежный поток на 90 дней</h3><p>{cashFlow ? `Период: ${new Date(cashFlow.from + "T00:00:00").toLocaleDateString("ru-RU")} — ${new Date(cashFlow.to + "T00:00:00").toLocaleDateString("ru-RU")}` : "Загрузка…"}. Прогноз учитывает регулярные доходы и расходы, а также рассчитывает ожидаемый остаток по каждому счёту.</p></div></div>
      {cashFlow?.events.length ? cashFlow.events.map((event,index) => <div className="info-row" key={`${event.date}-${event.name}-${index}`}><span>{new Date(event.date + "T00:00:00").toLocaleDateString("ru-RU")} · {event.name} · {event.account_name}</span><strong className={event.kind === "income" ? "positive" : ""}>{event.kind === "income" ? "+" : "−"}{money(event.amount, event.currency)}<small> · Баланс после события: {money(event.projected_balance_after, event.currency)}</small></strong></div>) : <div className="empty-state">На выбранном горизонте нет запланированных регулярных событий.</div>}
      {cashFlow?.balances.map(balance => <div className="info-row" key={balance.account_id}><span>{balance.account_name} · Текущий баланс {money(balance.current_balance, balance.currency)}</span><strong>Прогноз на конец периода: {money(balance.projected_balance, balance.currency)}</strong></div>)}
      {cashFlow?.month_end_balances.length ? <div className="panel-heading"><div><h3>Ожидаемый баланс на конец месяца</h3><p>Каждый счёт рассчитывается отдельно, в его исходной валюте.</p></div></div> : null}
      {cashFlow?.month_end_balances.map(item => <div className="info-row" key={item.account_id + item.date}><span>{item.account_name} · {new Date(item.date + "T00:00:00").toLocaleDateString("ru-RU")}</span><strong>{money(item.projected_balance, item.currency)}</strong></div>)}
      {cashFlow && <small className="muted-copy">{cashFlow.note}</small>}
    </section>
    <section className="panel recurring-list">
      <div className="panel-heading"><div><h3>Необычные расходы</h3><p>Сравнение последних 7 дней с личным средним за предыдущие 28 дней. Это статистические сигналы, не обнаружение мошенничества.</p></div></div>
      {anomalies?.alerts.length ? anomalies.alerts.map(item => <div className="info-row" key={item.category + item.currency}><span>{item.category} · {Number(item.increase_percent).toFixed(1)}% выше обычного</span><strong>{money(item.recent_7_days, item.currency)}</strong></div>) : <div className="empty-state">Подтверждённых статистических отклонений пока нет.</div>}
    </section>
    <section className="panel recurring-form">
      <div className="panel-heading"><div><h3>{editingLiabilityId ? "Изменить обязательство" : "Обязательства и долги"}</h3><p>Учитывайте кредиты, займы и другие суммы, которые нужно вернуть.</p></div></div>
      <form onSubmit={addLiability}>
        <label className="field-label">Название<input className="text-input" value={name} onChange={event => setName(event.target.value)} maxLength={120} required placeholder="Например, кредит" /></label>
        <div className="recurring-form-grid">
          <label className="field-label">Остаток долга<input className="text-input" type="number" min="0" step={10 ** -currencyFractionDigits(currency || "RUB")} value={amount} onChange={event => setAmount(event.target.value)} required /></label>
          <label className="field-label">Валюта<select className="text-input" value={currency} onChange={event => setCurrency(event.target.value)} required>{[...new Set(accounts.map(account => account.currency))].map(value => <option key={value} value={value}>{value}</option>)}</select></label>
        </div>
        <label className="field-label">Дата платежа (необязательно)<input className="text-input" type="date" value={dueDate} onChange={event => setDueDate(event.target.value)} /></label>
        <button className="button-primary" type="submit" disabled={busy || !accounts.length}>{busy ? "Сохраняем…" : "Добавить регулярную операцию"}</button>
      </form>
      {liabilities.length ? liabilities.map(item => <div className="info-row" key={item.id}><span>{item.name} · {item.due_date ? new Date(item.due_date + "T00:00:00").toLocaleDateString("ru-RU") : "Без срока"} · {item.is_active ? "Активно" : "Закрыто"}</span><div className="recurring-item-actions"><strong>{money(item.amount, item.currency)}</strong><button className="button-secondary" type="button" disabled={busy} onClick={() => { setEditingLiabilityId(item.id); setName(item.name); setAmount(item.amount); setCurrency(item.currency); setDueDate(item.due_date ?? ""); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Изменить</button>{item.is_active && <button className="button-secondary" type="button" disabled={busy} onClick={() => void toggleLiability(item.id,false)}>Закрыть</button>}<button className="row-action danger-action" type="button" aria-label="Удалить обязательство" disabled={busy} onClick={() => void removeLiability(item.id)}><Trash2 size={15}/></button></div></div>) : <div className="empty-state">Обязательств пока нет.</div>}
    </section>
    {preferences && <section className="panel settings-list">
      <div className="panel-heading"><div><h3>Уведомления</h3><p>Настройки сохраняются в профиле. Бот проверяет сроки платежей, достижение 80% бюджета и статистически необычный рост расходов каждые 5 минут.</p></div></div>
      <label className="settings-item"><span><strong>Все уведомления</strong></span><input type="checkbox" checked={preferences.enabled} onChange={event => void savePreferences({...preferences,enabled:event.target.checked})}/></label>
      <label className="settings-item"><span><strong>Напоминания о платежах</strong></span><input type="checkbox" checked={preferences.payment_reminders} onChange={event => void savePreferences({...preferences,payment_reminders:event.target.checked})}/></label>
      <label className="settings-item"><span><strong>Предупреждения о бюджете</strong></span><input type="checkbox" checked={preferences.budget_warnings} onChange={event => void savePreferences({...preferences,budget_warnings:event.target.checked})}/></label>
      <label className="settings-item"><span><strong>Сигналы необычных расходов</strong></span><input type="checkbox" checked={preferences.anomaly_alerts} onChange={event => void savePreferences({...preferences,anomaly_alerts:event.target.checked})}/></label>
      <div className="recurring-form-grid">
        <label className="field-label">За сколько дней напоминать<input className="text-input" type="number" min="0" max="30" value={preferences.days_before_payment} onChange={event => setPreferences({...preferences,days_before_payment:Number(event.target.value)})} onBlur={() => void savePreferences(preferences)} /></label>
        <label className="field-label">Часовой пояс (IANA)<input className="text-input" value={preferences.timezone} onChange={event => setPreferences({...preferences,timezone:event.target.value})} onBlur={() => void savePreferences(preferences)} placeholder="Europe/Amsterdam" /></label>
      </div>
    </section>}
  </>;
}
