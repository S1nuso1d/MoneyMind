import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { moneyApi, type ApiAccount, type ApiSpendingCategory, type DashboardSummary, type TransactionFilters } from "./api";
import {
  Activity, ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Bell, CalendarDays,
  Check, ChevronDown, Download, Ellipsis, Filter, Pencil, Trash2,
  LayoutDashboard, Menu, Plus, Search, Settings, ShieldCheck,
  Sparkles, Target, TrendingDown, TrendingUp, Wallet, X,
} from "lucide-react";
import {
  Cell, Pie, PieChart, ResponsiveContainer, Tooltip,
} from "recharts";

type Page = "overview" | "transactions" | "accounts" | "budgets" | "analytics" | "settings";
type Kind = "income" | "expense";
type Transaction = {
  id: string;
  accountId: string;
  title: string;
  category: string;
  date: string;
  amount: number;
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
  { id: "budgets", label: "Бюджеты", icon: Target },
  { id: "analytics", label: "Аналитика", icon: Activity },
];

const money = (value: number, currency = "RUB") => new Intl.NumberFormat("ru-RU", {
  style: "currency", currency, maximumFractionDigits: 2,
}).format(value);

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

  const refreshData = async () => {
    setLoading(true);
    setApiError(null);
    try {
      const [summary, items, accountItems] = await Promise.all([
        moneyApi.getDashboard(),
        moneyApi.getTransactions(transactionFilters),
        moneyApi.getAccounts(),
      ]);
      const spendingItems = accountItems[0]
        ? await moneyApi.getSpendingByCategory(accountItems[0].account_id)
        : [];
      setDashboard(summary);
      setAccounts(accountItems);
      setSpendingData(spendingItems);
      setSelectedAccountId((current) =>
        accountItems.some((account) => account.account_id === current)
          ? current
          : accountItems[0]?.account_id ?? "",
      );
      const accountNames = new Map(summary.accounts.map((account) => [account.account_id, account.account_name]));
      const accountCurrencies = new Map(summary.accounts.map((account) => [account.account_id, account.currency]));
      setTransactions(items.map((item) => ({
        id: item.id,
        accountId: item.account_id,
        title: item.description || item.category || (item.kind === "income" ? "Доход" : "Расход"),
        category: item.category || "Без категории",
        date: new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" }).format(new Date(item.occurred_at)),
        amount: Number(item.amount),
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
        amount: Number(item.amount),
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

  const primaryAccount = dashboard?.accounts[0];
  const balance = Number(primaryAccount?.current_balance ?? 0);
  const incomeThisMonth = Number(primaryAccount?.income_this_month ?? 0);
  const expensesThisMonth = Number(primaryAccount?.expenses_this_month ?? 0);
  const filtered = transactions.filter((item) =>
    [item.title, item.category].join(" ").toLowerCase().includes(query.toLowerCase()),
  );

  const addTransaction = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const parsed = Number(amount.replace(",", "."));
    if (!title.trim() || !Number.isFinite(parsed) || parsed <= 0) return;
    setApiError(null);
    try {
      if (editingTransaction) {
        await moneyApi.updateTransaction(editingTransaction.id, {
          kind,
          amount: parsed.toFixed(2),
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
          amount: parsed.toFixed(2),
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
          <div className="upgrade-card"><div className="upgrade-icon"><Sparkles size={17} /></div><strong>Финансы под контролем</strong><p>Маленькие шаги сегодня — большие цели завтра.</p><span>MoneyMind · Preview</span></div>
          <button className={`nav-link ${page === "settings" ? "active" : ""}`} onClick={() => { setPage("settings"); setMobileNav(false); }}><Settings size={18} /><span>Настройки</span></button>
          <div className="profile-row"><div className="avatar">D</div><div className="profile-copy"><strong>Мой профиль</strong><span>Личный аккаунт</span></div><Ellipsis size={18} className="muted-icon" /></div>
        </div>
      </aside>

      {mobileNav && <button className="mobile-scrim" aria-label="Закрыть меню" onClick={() => setMobileNav(false)} />}
      <main className="main-area">
        <header className="topbar">
          <button className="icon-button mobile-menu" aria-label="Открыть меню" onClick={() => setMobileNav(true)}><Menu size={20} /></button>
          <div className="breadcrumb">Моё пространство <span>/</span> <strong>{navItems.find((item) => item.id === page)?.label ?? "Настройки"}</strong></div>
          <div className="top-actions"><span className="date-label"><CalendarDays size={15} /> {new Date().toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" })}</span><button className="icon-button notification" aria-label="Уведомления"><Bell size={18} /><i /></button><div className="top-avatar">D</div></div>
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
              <div className="demo-notice"><ShieldCheck size={15} /><span>Баланс и операции загружаются из вашего аккаунта</span><span className="notice-dot" /></div>
              {page === "overview" && <Overview transactions={transactions} balance={balance} incomeThisMonth={incomeThisMonth} expensesThisMonth={expensesThisMonth} currency={primaryAccount?.currency ?? "RUB"} spending={spendingData} onAdd={openAdd} onEdit={openEdit} onDelete={removeTransaction} onPage={setPage} />}
              {page === "transactions" && <Transactions items={filtered} query={query} onQuery={setQuery} onAdd={openAdd} onEdit={openEdit} onDelete={removeTransaction} accounts={accounts} onApplyFilters={applyTransactionFilters} />}
              {page === "accounts" && <Accounts accounts={accounts} summaries={dashboard?.accounts ?? []} />}
              {page === "budgets" && <Budgets />}
              {page === "analytics" && <Analytics summary={dashboard} currency={primaryAccount?.currency ?? "RUB"} />}
              {page === "settings" && <SettingsPage accounts={accounts} />}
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
          <label className="field-label">Сумма</label><div className="amount-input"><input autoFocus type="number" min="0.01" step="0.01" placeholder="0.00" value={amount} onChange={(event) => setAmount(event.target.value)} required /><span>{accounts.find((account) => account.account_id === selectedAccountId)?.currency ?? "—"}</span></div>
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
  const [name, setName] = useState("Основной счёт");
  const [currency, setCurrency] = useState("RUB");
  const [openingBalance, setOpeningBalance] = useState("0");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const parsed = Number(openingBalance.replace(",", "."));
      if (!Number.isFinite(parsed) || parsed < 0) throw new Error("Начальный баланс должен быть неотрицательным числом.");
      await onCreate(name.trim(), currency, parsed.toFixed(4));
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
      <input id="setup-account-name" className="text-input" value={name} onChange={(event) => setName(event.target.value)} maxLength={100} required />
      <label className="field-label" htmlFor="setup-currency">Основная валюта</label>
      <select id="setup-currency" className="text-input" value={currency} onChange={(event) => setCurrency(event.target.value)}>
        <option value="RUB">Российский рубль (₽)</option>
        <option value="USD">Доллар США ($)</option>
        <option value="EUR">Евро (€)</option>
      </select>
      <label className="field-label" htmlFor="setup-opening-balance">Начальный баланс</label>
      <input id="setup-opening-balance" className="text-input" type="number" min="0" step="0.0001" value={openingBalance} onChange={(event) => setOpeningBalance(event.target.value)} required />
      {error && <p className="setup-error">{error}</p>}
      <button className="button-primary setup-submit" type="submit" disabled={saving || !name.trim()}>{saving ? "Создаём счёт…" : "Создать счёт и продолжить"} <ArrowUpRight size={16} /></button>
      <span className="setup-footnote">По умолчанию выбраны рубли. Валюту и баланс можно будет учитывать отдельно для каждого счёта.</span>
    </form>
  </section>;
}

function PageHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action}</div>;
}

function Overview({ transactions, balance, incomeThisMonth, expensesThisMonth, currency, spending, onAdd, onEdit, onDelete, onPage }: { transactions: Transaction[]; balance: number; incomeThisMonth: number; expensesThisMonth: number; currency: string; spending: ApiSpendingCategory[]; onAdd: (kind?: Kind) => void; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void; onPage: (page: Page) => void }) {
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Доброе утро" : hour < 18 ? "Добрый день" : "Добрый вечер";
  const totalSpending = spending.reduce((sum, item) => sum + Number(item.amount), 0);
  const chartData = spending.map((item, index) => ({ ...item, value: Number(item.amount), color: categoryColors[index % categoryColors.length] }));
  return <>
    <PageHeading eyebrow={new Date().toLocaleDateString("ru-RU", { weekday: "long", day: "numeric", month: "long" }).toUpperCase()} title={greeting} description="Актуальная картина ваших финансов." action={<button className="button-primary" onClick={() => onAdd("expense")}><Plus size={17} /> Новая операция</button>} />
    <section className="summary-grid">
      <div className="balance-card"><div className="card-topline"><span>Баланс счёта</span><span className="balance-chip"><span /> Основной счёт</span></div><div className="balance-value">{money(balance, currency)}</div><div className="balance-caption"><span>Текущий доступный остаток</span></div></div>
      <div className="metric-card"><div className="metric-icon income-icon"><ArrowDownLeft size={18} /></div><span className="metric-label">Доходы за месяц</span><strong>{money(incomeThisMonth, currency)}</strong><span className="metric-trend positive">По данным операций</span></div>
      <div className="metric-card"><div className="metric-icon expense-icon"><ArrowUpRight size={18} /></div><span className="metric-label">Расходы за месяц</span><strong>{money(expensesThisMonth, currency)}</strong><span className="metric-trend negative">По данным операций</span></div>
    </section>
    <section className="dashboard-grid">
      <div className="panel trend-panel"><div className="panel-heading"><div><h3>Денежный поток</h3><p>История доходов и расходов</p></div></div><div className="empty-state">График появится, когда будет доступна история за несколько периодов.</div></div>
      <div className="panel spending-panel"><div className="panel-heading"><div><h3>Структура расходов</h3><p>Распределение по категориям за текущий месяц</p></div></div>
        {chartData.length ? <>
          <div className="donut-wrap"><ResponsiveContainer width="100%" height="100%"><PieChart margin={{ top: 10, right: 12, bottom: 10, left: 12 }}><Pie data={chartData} dataKey="value" nameKey="category" cx="50%" cy="50%" innerRadius="54%" outerRadius="72%" paddingAngle={2} stroke="none">{chartData.map((item) => <Cell key={item.category} fill={item.color} />)}</Pie><Tooltip formatter={(value) => money(Number(value), currency)} contentStyle={{ background: "#1c2520", border: "1px solid #35443a", borderRadius: 12, color: "#edf4ef" }} /></PieChart></ResponsiveContainer><div className="donut-center"><strong>{money(totalSpending, currency)}</strong><span>расходы</span></div></div>
          <div className="category-legend">{chartData.map((item) => <div key={item.category}><span><i style={{ background: item.color }} />{item.category}</span><strong>{money(item.value, currency)}</strong></div>)}</div>
        </> : <div className="empty-state">В этом месяце пока нет расходов для распределения по категориям.</div>}
      </div>
    </section>
    <section className="panel recent-panel"><div className="panel-heading"><div><h3>Последние операции</h3><p>Недавняя активность по счетам</p></div><button className="text-button" onClick={() => onPage("transactions")}>Все операции <span>→</span></button></div><TransactionRows items={transactions.slice(0, 4)} onEdit={onEdit} onDelete={onDelete} />{transactions.length === 0 && <div className="empty-state">Операций пока нет. Добавьте первую операцию.</div>}</section>
  </>;
}

function TransactionRows({ items, onEdit, onDelete }: { items: Transaction[]; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void }) {
  return <div className="transaction-list">{items.map((item) => <div className="transaction-row" key={item.id}><div className="transaction-symbol">{item.icon}</div><div className="transaction-main"><strong>{item.title}</strong><span>{item.category} · {item.date}</span></div><div className="transaction-account">{item.account}</div><strong className={`transaction-amount ${item.kind === "income" ? "positive" : ""}`}>{item.kind === "income" ? "+" : "−"}{money(item.amount, item.currency)}</strong><div className="transaction-actions"><button type="button" className="row-action" aria-label="Редактировать операцию" title="Редактировать" onClick={() => onEdit(item)}><Pencil size={14} /></button><button type="button" className="row-action danger-action" aria-label="Удалить операцию" title="Удалить" onClick={() => onDelete(item)}><Trash2 size={14} /></button></div></div>)}</div>;
}

function Transactions({ items, query, onQuery, onAdd, onEdit, onDelete, accounts, onApplyFilters }: { items: Transaction[]; query: string; onQuery: (value: string) => void; onAdd: (kind?: Kind) => void; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void; accounts: ApiAccount[]; onApplyFilters: (filters: TransactionFilters) => void }) {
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
    <div className="table-heading"><span>ОПЕРАЦИЯ</span><span>СЧЁТ</span><span>СУММА</span></div><TransactionRows items={items} onEdit={onEdit} onDelete={onDelete} />{items.length === 0 && <div className="empty-state">Операции не найдены</div>}</div></>;
}

function Accounts({ accounts, summaries }: { accounts: ApiAccount[]; summaries: DashboardSummary["accounts"] }) {
  return <><PageHeading eyebrow="ВАШИ ДЕНЬГИ" title="Счета" description="Счета, которые подключены к вашему финансовому пространству." /><div className="account-grid">{accounts.map((account, index) => {
    const summary = summaries.find((item) => item.account_id === account.account_id);
    const balance = Number(summary?.current_balance ?? account.opening_balance);
    return <div className="account-card primary-account" key={account.account_id}>
      <div className="account-card-top"><div className="account-chip"><Wallet size={19} /></div><span>{index === 0 ? "ОСНОВНОЙ СЧЁТ" : "СЧЁТ"} <Ellipsis size={18} /></span></div>
      <div className="account-number">{account.name}</div>
      <div className="account-bottom"><div><span>Доступный баланс</span><strong>{new Intl.NumberFormat("ru-RU", { style: "currency", currency: account.currency }).format(balance)}</strong></div><span className="account-currency">{account.currency}</span></div>
    </div>;
  })}{accounts.length === 0 && <div className="add-account-card"><div className="add-account-icon"><Wallet size={21} /></div><strong>Счетов пока нет</strong><span>Создайте первый счёт командой /account в Telegram-боте.</span></div>}</div><div className="panel account-info"><h3>Сводка по счетам</h3><div className="info-row"><span>Всего счетов</span><strong>{accounts.length}</strong></div><div className="info-row"><span>Валюты счетов</span><strong>{[...new Set(accounts.map((account) => account.currency))].join(", ") || "—"}</strong></div><div className="info-row"><span>Баланс отображается отдельно по каждой валюте</span><strong>Без конвертации</strong></div></div></>;
}

function Budgets() {
  return <><PageHeading eyebrow="ПЛАНИРОВАНИЕ" title="Бюджеты" description="Здесь будут ваши реальные лимиты расходов." /><div className="panel empty-state">Бюджеты ещё не настроены. Демо-лимиты не отображаются, чтобы не смешивать примеры с вашими финансами.</div></>;
}

function Analytics({ summary, currency }: { summary: DashboardSummary | null; currency: string }) {
  const account = summary?.accounts[0];
  const income = Number(account?.income_this_month ?? 0);
  const expenses = Number(account?.expenses_this_month ?? 0);
  const savings = income - expenses;
  const savingsRate = income > 0 ? (savings / income) * 100 : 0;
  return <><PageHeading eyebrow="ФИНАНСОВАЯ КАРТИНА" title="Аналитика" description="Показатели рассчитаны по реальным операциям основного счёта." /><div className="analytics-kpis"><div className="panel"><span>Доходы за месяц</span><strong className="positive">{money(income, currency)}</strong></div><div className="panel"><span>Расходы за месяц</span><strong>{money(expenses, currency)}</strong></div><div className="panel"><span>Разница</span><strong className={savings >= 0 ? "positive" : ""}>{money(savings, currency)}</strong><small>{income > 0 ? `Доля доходов: ${savingsRate.toFixed(1)}%` : "Нет доходов за текущий месяц"}</small></div></div><div className="panel analytics-chart-panel"><div className="panel-heading"><div><h3>Динамика финансов</h3><p>Исторический график появится после накопления данных за несколько месяцев.</p></div></div><div className="empty-state">Пока недостаточно истории для достоверного графика.</div></div></>;
}

function SettingsPage({ accounts }: { accounts: ApiAccount[] }) {
  const currencies = [...new Set(accounts.map((account) => account.currency))];
  return <><PageHeading eyebrow="ПЕРСОНАЛИЗАЦИЯ" title="Настройки" description="Настройте MoneyMind под себя." /><div className="panel settings-list"><div className="settings-item"><div><strong>Валюты счетов</strong><span>Каждый счёт хранит сумму в своей валюте</span></div><strong>{currencies.join(", ") || "—"}</strong></div><div className="settings-item"><div><strong>Конвертация валют</strong><span>Единая валюта отображения и пересчёт по курсу будут добавлены следующим этапом.</span></div><span className="status-pill">В разработке</span></div><div className="settings-item"><div><strong>Уведомления</strong><span>Напоминания и важные события</span></div><span className="status-pill">Скоро</span></div><div className="settings-item"><div><strong>Экспорт данных</strong><span>Выгрузка истории операций</span></div><button className="button-secondary" disabled><Download size={15} /> Скоро</button></div><div className="settings-item"><div><strong>Безопасность</strong><span>Подключение Telegram и управление сессиями</span></div><ShieldCheck size={19} className="muted-icon" /></div></div></>;
}

export default App;
