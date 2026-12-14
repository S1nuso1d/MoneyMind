import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { moneyApi, type ApiAccount, type DashboardSummary, type TransactionFilters } from "./api";
import {
  Activity, ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Bell, CalendarDays,
  Check, ChevronDown, Download, Ellipsis, Filter, Pencil, Trash2,
  LayoutDashboard, Menu, Plus, Search, Settings, ShieldCheck,
  Sparkles, Target, TrendingDown, TrendingUp, Wallet, X,
} from "lucide-react";
import {
  Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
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
};

const spending = [
  { name: "Покупки", value: 420, color: "#b9e769" },
  { name: "Жильё", value: 310, color: "#83a8f4" },
  { name: "Кафе", value: 185, color: "#d7a7f5" },
  { name: "Транспорт", value: 120, color: "#f4bd75" },
  { name: "Другое", value: 95, color: "#78928a" },
];

const trend = [
  { month: "Июл", income: 3100, expenses: 2100 },
  { month: "Авг", income: 3400, expenses: 2350 },
  { month: "Сен", income: 3250, expenses: 2200 },
  { month: "Окт", income: 3900, expenses: 2500 },
  { month: "Ноя", income: 3600, expenses: 2400 },
  { month: "Дек", income: 4100, expenses: 2180 },
];

const navItems: { id: Page; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Обзор", icon: LayoutDashboard },
  { id: "transactions", label: "Операции", icon: ArrowLeftRight },
  { id: "accounts", label: "Счета", icon: Wallet },
  { id: "budgets", label: "Бюджеты", icon: Target },
  { id: "analytics", label: "Аналитика", icon: Activity },
];

const money = (value: number) => new Intl.NumberFormat("ru-RU", {
  style: "currency", currency: "EUR", maximumFractionDigits: 2,
}).format(value);

function App() {
  const [page, setPage] = useState<Page>("overview");
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [accounts, setAccounts] = useState<ApiAccount[]>([]);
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
      setDashboard(summary);
      setAccounts(accountItems);
      setSelectedAccountId((current) =>
        accountItems.some((account) => account.account_id === current)
          ? current
          : accountItems[0]?.account_id ?? "",
      );
      const accountNames = new Map(summary.accounts.map((account) => [account.account_id, account.account_name]));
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
  const [category, setCategory] = useState("Покупки");

  const applyTransactionFilters = async (filters: TransactionFilters) => {
    setTransactionFilters(filters);
    setLoading(true);
    setApiError(null);
    try {
      const items = await moneyApi.getTransactions(filters);
      const accountNames = new Map((dashboard?.accounts ?? []).map((account) => [account.account_id, account.account_name]));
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
          category,
          description: title.trim(),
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
          category,
          description: title.trim(),
        });
      }
      setTitle("");
      setAmount("");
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
    setCategory("Покупки");
    setKind(nextKind);
    setModalOpen(true);
  };

  const openEdit = (item: Transaction) => {
    setEditingTransaction(item);
    setKind(item.kind);
    setTitle(item.title);
    setAmount(String(item.amount));
    setCategory(item.category);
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
          <div className="top-actions"><span className="date-label"><CalendarDays size={15} /> 14 декабря 2026</span><button className="icon-button notification" aria-label="Уведомления"><Bell size={18} /><i /></button><div className="top-avatar">D</div></div>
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
              {page === "overview" && <Overview transactions={transactions} balance={balance} incomeThisMonth={incomeThisMonth} expensesThisMonth={expensesThisMonth} onAdd={openAdd} onEdit={openEdit} onDelete={removeTransaction} onPage={setPage} />}
              {page === "transactions" && <Transactions items={filtered} query={query} onQuery={setQuery} onAdd={openAdd} onEdit={openEdit} onDelete={removeTransaction} accounts={accounts} onApplyFilters={applyTransactionFilters} />}
              {page === "accounts" && <Accounts accounts={accounts} summaries={dashboard?.accounts ?? []} />}
              {page === "budgets" && <Budgets />}
              {page === "analytics" && <Analytics />}
              {page === "settings" && <SettingsPage />}
            </>
          )}
        </div>
      </main>

      <nav className="mobile-bottom-nav" aria-label="Основная навигация">
        {navItems.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className={`mobile-nav-item ${page === id ? "active" : ""}`}
            aria-current={page === id ? "page" : undefined}
            onClick={() => setPage(id)}
          >
            <Icon size={19} strokeWidth={1.9} />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      {modalOpen && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) { setModalOpen(false); setEditingTransaction(null); } }}>
        <form className="transaction-modal" onSubmit={addTransaction}>
          <div className="modal-head"><div><span className="eyebrow">{editingTransaction ? "РЕДАКТИРОВАНИЕ" : "НОВАЯ ОПЕРАЦИЯ"}</span><h2>{editingTransaction ? "Изменить операцию" : "Добавить операцию"}</h2></div><button type="button" className="icon-button" onClick={() => { setModalOpen(false); setEditingTransaction(null); }} aria-label="Закрыть"><X size={19} /></button></div>
          <div className="segmented"><button type="button" className={kind === "expense" ? "selected expense-selected" : ""} onClick={() => setKind("expense")}><ArrowUpRight size={16} /> Расход</button><button type="button" className={kind === "income" ? "selected income-selected" : ""} onClick={() => setKind("income")}><ArrowDownLeft size={16} /> Доход</button></div>
          {!editingTransaction && <><label className="field-label" htmlFor="transaction-account">Счёт списания / зачисления</label><select id="transaction-account" className="text-input" value={selectedAccountId} onChange={(event) => setSelectedAccountId(event.target.value)} required disabled={accounts.length === 0}>{accounts.map((account) => <option key={account.account_id} value={account.account_id}>{account.name} · {account.currency}</option>)}</select></>}
          <label className="field-label">Сумма</label><div className="amount-input"><input autoFocus type="number" min="0.01" step="0.01" placeholder="0.00" value={amount} onChange={(event) => setAmount(event.target.value)} required /><span>{accounts.find((account) => account.account_id === selectedAccountId)?.currency ?? "—"}</span></div>
          <label className="field-label" htmlFor="transaction-title">Название</label><input id="transaction-title" className="text-input" placeholder="Например, Продукты" value={title} onChange={(event) => setTitle(event.target.value)} required />
          <label className="field-label" htmlFor="transaction-category">Категория</label><select id="transaction-category" className="text-input" value={category} onChange={(event) => setCategory(event.target.value)}>{!["Покупки", "Жильё", "Кафе", "Транспорт", "Работа", "Другое"].includes(category) && <option value={category}>{category}</option>}<option>Покупки</option><option>Жильё</option><option>Кафе</option><option>Транспорт</option><option>Работа</option><option>Другое</option></select>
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

function Overview({ transactions, balance, incomeThisMonth, expensesThisMonth, onAdd, onEdit, onDelete, onPage }: { transactions: Transaction[]; balance: number; incomeThisMonth: number; expensesThisMonth: number; onAdd: (kind?: Kind) => void; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void; onPage: (page: Page) => void }) {
  return <>
    <PageHeading eyebrow="ВОСКРЕСЕНЬЕ, 14 ДЕКАБРЯ" title="Добрый вечер 👋" description="Вот что происходит с вашими финансами." action={<button className="button-primary" onClick={() => onAdd("expense")}><Plus size={17} /> Новая операция</button>} />
    <section className="summary-grid">
      <div className="balance-card"><div className="card-topline"><span>Общий баланс</span><span className="balance-chip"><span /> Все счета</span></div><div className="balance-value">{money(balance)}</div><div className="balance-caption"><span className="positive"><TrendingUp size={14} /> +8,2%</span><span>по сравнению с прошлым месяцем</span></div><div className="balance-chart"><svg viewBox="0 0 420 75" preserveAspectRatio="none"><path d="M0 58 C28 53 36 61 60 45 S92 50 115 38 S150 50 175 31 S205 38 230 25 S260 33 286 20 S320 29 346 13 S390 18 420 4" /><path className="chart-fill" d="M0 58 C28 53 36 61 60 45 S92 50 115 38 S150 50 175 31 S205 38 230 25 S260 33 286 20 S320 29 346 13 S390 18 420 4 L420 75 L0 75 Z" /></svg></div><div className="balance-footer"><span>01 ДЕК</span><span>07 ДЕК</span><span>14 ДЕК</span></div></div>
      <div className="metric-card"><div className="metric-icon income-icon"><ArrowDownLeft size={18} /></div><span className="metric-label">Доходы за месяц</span><strong>{money(incomeThisMonth)}</strong><span className="metric-trend positive"><TrendingUp size={13} /> +12,4% <span className="muted">к прошлому месяцу</span></span><div className="mini-bars income-bars"><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div></div>
      <div className="metric-card"><div className="metric-icon expense-icon"><ArrowUpRight size={18} /></div><span className="metric-label">Расходы за месяц</span><strong>{money(expensesThisMonth)}</strong><span className="metric-trend negative"><TrendingDown size={13} /> −4,8% <span className="muted">к прошлому месяцу</span></span><div className="mini-bars expense-bars"><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div></div>
    </section>
    <section className="dashboard-grid">
      <div className="panel trend-panel"><div className="panel-heading"><div><h3>Денежный поток</h3><p>Доходы и расходы за последние 6 месяцев</p></div><button className="select-button">Последние 6 мес. <ChevronDown size={14} /></button></div><div className="chart-legend"><span><i className="legend-income" /> Доходы</span><span><i className="legend-expense" /> Расходы</span></div><div className="line-chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={trend} margin={{ top: 8, right: 4, left: -22, bottom: 0 }}><defs><linearGradient id="incomeGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#b9e769" stopOpacity={0.2} /><stop offset="100%" stopColor="#b9e769" stopOpacity={0} /></linearGradient><linearGradient id="expenseGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#83a8f4" stopOpacity={0.16} /><stop offset="100%" stopColor="#83a8f4" stopOpacity={0} /></linearGradient></defs><CartesianGrid stroke="#28312d" strokeDasharray="3 5" vertical={false} /><XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: "#829089", fontSize: 11 }} dy={10} /><YAxis axisLine={false} tickLine={false} tick={{ fill: "#829089", fontSize: 10 }} tickFormatter={(value: number) => `€${value / 1000}k`} /><Tooltip contentStyle={{ background: "#1c2520", border: "1px solid #35443a", borderRadius: 12, color: "#edf4ef" }} /><Area type="monotone" dataKey="income" name="Доходы" stroke="#b9e769" strokeWidth={2.5} fill="url(#incomeGradient)" /><Area type="monotone" dataKey="expenses" name="Расходы" stroke="#83a8f4" strokeWidth={2.5} fill="url(#expenseGradient)" /></AreaChart></ResponsiveContainer></div></div>
      <div className="panel spending-panel"><div className="panel-heading"><div><h3>Структура расходов</h3><p>Распределение по категориям</p></div><button className="icon-button" aria-label="Дополнительно"><Ellipsis size={19} /></button></div><div className="donut-wrap"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={spending} dataKey="value" nameKey="name" innerRadius={66} outerRadius={88} paddingAngle={4} stroke="none">{spending.map((item) => <Cell key={item.name} fill={item.color} />)}</Pie><Tooltip contentStyle={{ background: "#1c2520", border: "1px solid #35443a", borderRadius: 12, color: "#edf4ef" }} /></PieChart></ResponsiveContainer><div className="donut-center"><strong>€1 130</strong><span>всего</span></div></div><div className="category-legend">{spending.map((item) => <div key={item.name}><span><i style={{ background: item.color }} />{item.name}</span><strong>{money(item.value)}</strong></div>)}</div></div>
    </section>
    <section className="panel recent-panel"><div className="panel-heading"><div><h3>Последние операции</h3><p>Недавняя активность по всем счетам</p></div><button className="text-button" onClick={() => onPage("transactions")}>Все операции <span>→</span></button></div><TransactionRows items={transactions.slice(0, 4)} onEdit={onEdit} onDelete={onDelete} /></section>
  </>;
}

function TransactionRows({ items, onEdit, onDelete }: { items: Transaction[]; onEdit: (item: Transaction) => void; onDelete: (item: Transaction) => void }) {
  return <div className="transaction-list">{items.map((item) => <div className="transaction-row" key={item.id}><div className="transaction-symbol">{item.icon}</div><div className="transaction-main"><strong>{item.title}</strong><span>{item.category} · {item.date}</span></div><div className="transaction-account">{item.account}</div><strong className={`transaction-amount ${item.kind === "income" ? "positive" : ""}`}>{item.kind === "income" ? "+" : "−"}{money(item.amount)}</strong><div className="transaction-actions"><button type="button" className="row-action" aria-label="Редактировать операцию" title="Редактировать" onClick={() => onEdit(item)}><Pencil size={14} /></button><button type="button" className="row-action danger-action" aria-label="Удалить операцию" title="Удалить" onClick={() => onDelete(item)}><Trash2 size={14} /></button></div></div>)}</div>;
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
  const budgets = [{ name: "Продукты", spent: 420, limit: 600, color: "#b9e769", icon: "🛒" }, { name: "Кафе и рестораны", spent: 185, limit: 250, color: "#d7a7f5", icon: "☕" }, { name: "Транспорт", spent: 120, limit: 200, color: "#83a8f4", icon: "🚆" }, { name: "Развлечения", spent: 90, limit: 150, color: "#f4bd75", icon: "🎬" }];
  return <><PageHeading eyebrow="ПЛАНИРОВАНИЕ" title="Бюджеты" description="Следите за лимитами и управляйте расходами." action={<button className="button-primary"><Plus size={17} /> Новый бюджет</button>} /><div className="budget-summary"><div><span>Общий лимит</span><strong>€1 200,00</strong></div><div><span>Потрачено</span><strong>€815,00</strong></div><div><span>Осталось</span><strong className="positive">€385,00</strong></div></div><div className="budget-list">{budgets.map((item) => <div className="panel budget-card" key={item.name}><div className="budget-card-top"><div className="budget-name"><span>{item.icon}</span><div><strong>{item.name}</strong><small>Месячный бюджет</small></div></div><button className="icon-button"><Ellipsis size={18} /></button></div><div className="budget-numbers"><strong>{money(item.spent)}</strong><span>из {money(item.limit)}</span><b>{Math.round(item.spent / item.limit * 100)}%</b></div><div className="progress-track"><i style={{ width: `${item.spent / item.limit * 100}%`, background: item.color }} /></div></div>)}</div></>;
}

function Analytics() {
  return <><PageHeading eyebrow="ФИНАНСОВАЯ КАРТИНА" title="Аналитика" description="Изучайте привычки и динамику ваших финансов." action={<button className="button-secondary"><CalendarDays size={16} /> Этот месяц <ChevronDown size={14} /></button>} /><div className="analytics-kpis"><div className="panel"><span>Доходы</span><strong className="positive">€4 282,50</strong><small>+12,4% к ноябрю</small></div><div className="panel"><span>Расходы</span><strong>€2 164,59</strong><small>−4,8% к ноябрю</small></div><div className="panel"><span>Сбережения</span><strong>€2 117,91</strong><small>49,4% доходов</small></div></div><div className="panel analytics-chart-panel"><div className="panel-heading"><div><h3>Динамика финансов</h3><p>Сравнение доходов и расходов</p></div></div><div className="line-chart large-chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={trend}><CartesianGrid stroke="#28312d" strokeDasharray="3 5" vertical={false} /><XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: "#829089", fontSize: 12 }} /><YAxis axisLine={false} tickLine={false} tick={{ fill: "#829089", fontSize: 11 }} /><Tooltip contentStyle={{ background: "#1c2520", border: "1px solid #35443a", borderRadius: 12, color: "#edf4ef" }} /><Area dataKey="income" name="Доходы" stroke="#b9e769" fill="#b9e769" fillOpacity={0.12} strokeWidth={2.5} /><Area dataKey="expenses" name="Расходы" stroke="#83a8f4" fill="#83a8f4" fillOpacity={0.1} strokeWidth={2.5} /></AreaChart></ResponsiveContainer></div></div></>;
}

function SettingsPage() {
  return <><PageHeading eyebrow="ПЕРСОНАЛИЗАЦИЯ" title="Настройки" description="Настройте MoneyMind под себя." /><div className="panel settings-list"><div className="settings-item"><div><strong>Основная валюта</strong><span>Валюта отображения сумм</span></div><select className="text-input compact-select" defaultValue="EUR"><option>EUR</option><option>USD</option><option>RUB</option></select></div><div className="settings-item"><div><strong>Уведомления</strong><span>Напоминания и важные события</span></div><span className="status-pill">Скоро</span></div><div className="settings-item"><div><strong>Экспорт данных</strong><span>Выгрузка истории операций</span></div><button className="button-secondary" disabled><Download size={15} /> Скоро</button></div><div className="settings-item"><div><strong>Безопасность</strong><span>Подключение Telegram и управление сессиями</span></div><ShieldCheck size={19} className="muted-icon" /></div></div></>;
}

export default App;
