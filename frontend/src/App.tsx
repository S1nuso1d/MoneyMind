import { useMemo, useState } from "react";
import {
  ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Bell, CalendarDays, ChevronDown,
  CircleHelp, CreditCard, Download, Ellipsis, LayoutDashboard, Plus, Search,
  Settings2, Sparkles, Target, TrendingUp, Wallet, X,
} from "lucide-react";
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

type Page = "overview" | "transactions" | "accounts" | "budgets" | "analytics";
type Kind = "income" | "expense";
type Transaction = {
  id: number;
  title: string;
  category: string;
  date: string;
  amount: number;
  kind: Kind;
  icon: string;
};

const initialTransactions: Transaction[] = [
  { id: 1, title: "Заработная плата", category: "Работа", date: "Сегодня, 10:24", amount: 85000, kind: "income", icon: "💼" },
  { id: 2, title: "Продукты", category: "Покупки", date: "Сегодня, 09:12", amount: 2450, kind: "expense", icon: "🛒" },
  { id: 3, title: "Подписка на сервис", category: "Подписки", date: "Вчера, 18:40", amount: 599, kind: "expense", icon: "📱" },
  { id: 4, title: "Возврат за заказ", category: "Другое", date: "Вчера, 13:05", amount: 1290, kind: "income", icon: "↩️" },
  { id: 5, title: "Кофейня", category: "Кафе", date: "12 дек, 11:32", amount: 460, kind: "expense", icon: "☕" },
];

const chartData = [
  { day: "Пн", income: 12000, expense: 4200 },
  { day: "Вт", income: 8000, expense: 6100 },
  { day: "Ср", income: 14500, expense: 5300 },
  { day: "Чт", income: 9000, expense: 7200 },
  { day: "Пт", income: 18000, expense: 8400 },
  { day: "Сб", income: 11000, expense: 3900 },
  { day: "Вс", income: 16000, expense: 5800 },
];

const navigation: { id: Page; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Обзор", icon: LayoutDashboard },
  { id: "transactions", label: "Операции", icon: ArrowLeftRight },
  { id: "accounts", label: "Счета", icon: Wallet },
  { id: "budgets", label: "Бюджеты", icon: Target },
  { id: "analytics", label: "Аналитика", icon: TrendingUp },
];

const money = (value: number) =>
  new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", maximumFractionDigits: 0 }).format(value);

function App() {
  const [page, setPage] = useState<Page>("overview");
  const [transactions, setTransactions] = useState(initialTransactions);
  const [modalOpen, setModalOpen] = useState(false);
  const [kind, setKind] = useState<Kind>("expense");
  const [title, setTitle] = useState("");
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState("Покупки");
  const [query, setQuery] = useState("");

  const totals = useMemo(() => transactions.reduce(
    (result, item) => {
      result[item.kind] += item.amount;
      return result;
    },
    { income: 0, expense: 0 },
  ), [transactions]);
  const balance = 124850 + totals.income - 86240 - totals.expense;
  const filteredTransactions = transactions.filter((item) =>
    `${item.title} ${item.category}`.toLowerCase().includes(query.toLowerCase()),
  );

  const addTransaction = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const numericAmount = Number(amount.replace(",", "."));
    if (!title.trim() || !Number.isFinite(numericAmount) || numericAmount <= 0) return;
    setTransactions((current) => [{
      id: Date.now(),
      title: title.trim(),
      category,
      date: "Только что",
      amount: numericAmount,
      kind,
      icon: kind === "income" ? "💰" : "🧾",
    }, ...current]);
    setTitle("");
    setAmount("");
    setModalOpen(false);
  };

  const pageTitle = navigation.find((item) => item.id === page)?.label ?? "Обзор";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#" onClick={() => setPage("overview")}>
          <span className="brand-mark"><Wallet size={21} /></span>
          <span>money<span className="brand-accent">mind</span><small>PERSONAL FINANCE</small></span>
        </a>
        <div className="workspace-label">МЕНЮ</div>
        <nav className="side-nav" aria-label="Основная навигация">
          {navigation.map(({ id, label, icon: Icon }) => (
            <button key={id} className={`nav-link ${page === id ? "active" : ""}`} onClick={() => setPage(id)}>
              <Icon size={18} strokeWidth={1.8} />{label}
              {id === "transactions" && <span className="nav-count">{transactions.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-tip">
            <span className="tip-icon"><Sparkles size={17} /></span>
            <strong>Финансовая ясность начинается с привычек</strong>
            <p>Следите за расходами и приближайтесь к своим целям каждый день.</p>
            <button onClick={() => setPage("analytics")}>Моя аналитика <span>↗</span></button>
          </div>
          <button className="nav-link muted-link"><Settings2 size={18} />Настройки</button>
          <button className="nav-link muted-link"><CircleHelp size={18} />Помощь</button>
          <div className="profile-row">
            <div className="avatar">Д</div>
            <div><strong>Мой профиль</strong><small>Личный аккаунт</small></div>
            <Ellipsis size={19} className="profile-more" />
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb"><span>MoneyMind</span><span className="crumb-slash">/</span><strong>{pageTitle}</strong></div>
          <div className="topbar-actions">
            <button className="period-button"><CalendarDays size={16} /> Декабрь 2026 <ChevronDown size={15} /></button>
            <button className="icon-button notification-button" aria-label="Уведомления"><Bell size={18} /><i /></button>
            <div className="avatar top-avatar">Д</div>
          </div>
        </header>

        <div className="page-wrap">
          <section className="welcome-row">
            <div>
              <div className="eyebrow">ПОНЕДЕЛЬНИК, 14 ДЕКАБРЯ</div>
              <h1>{page === "overview" ? "Ваши финансы под контролем" : pageTitle}</h1>
              <p>{page === "overview" ? "Вот что происходит с вашими деньгами сегодня." : "Управляйте личными финансами в одном месте."}</p>
            </div>
            <button className="primary-button" onClick={() => setModalOpen(true)}><Plus size={18} />Добавить операцию</button>
          </section>

          {page === "overview" && (
            <>
              <section className="summary-grid">
                <article className="balance-card">
                  <div className="card-topline"><span>ОБЩИЙ БАЛАНС</span><span className="balance-period">Все счета <ChevronDown size={13} /></span></div>
                  <div className="balance-value">{money(balance)}</div>
                  <div className="balance-change"><span><TrendingUp size={14} /> +8,4%</span> к прошлому месяцу</div>
                  <div className="balance-decoration decoration-one" /><div className="balance-decoration decoration-two" />
                  <div className="balance-footer"><span>Основной счёт</span><span>••••  4829</span></div>
                </article>
                <article className="metric-card">
                  <div className="metric-heading"><span className="metric-icon income-icon"><ArrowDownLeft size={18} /></span><span className="metric-trend positive">↗ 12,8%</span></div>
                  <span className="metric-label">Доходы за месяц</span>
                  <strong>{money(142500 + totals.income)}</strong>
                  <div className="mini-bars income-bars"><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div>
                  <small>На 12,8% больше прошлого месяца</small>
                </article>
                <article className="metric-card">
                  <div className="metric-heading"><span className="metric-icon expense-icon"><ArrowUpRight size={18} /></span><span className="metric-trend negative">↘ 3,2%</span></div>
                  <span className="metric-label">Расходы за месяц</span>
                  <strong>{money(68420 + totals.expense)}</strong>
                  <div className="mini-bars expense-bars"><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div>
                  <small>На 3,2% меньше прошлого месяца</small>
                </article>
              </section>

              <section className="content-grid">
                <article className="panel chart-panel">
                  <div className="panel-heading"><div><h2>Движение средств</h2><p>Доходы и расходы за неделю</p></div><button className="select-button">Эта неделя <ChevronDown size={14} /></button></div>
                  <div className="chart-legend"><span><i className="legend-dot income-dot" />Доходы</span><span><i className="legend-dot expense-dot" />Расходы</span></div>
                  <div className="chart-area">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={chartData} margin={{ top: 8, right: 4, left: -18, bottom: 0 }}>
                        <defs>
                          <linearGradient id="incomeGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#82b99a" stopOpacity={0.25} /><stop offset="100%" stopColor="#82b99a" stopOpacity={0} /></linearGradient>
                          <linearGradient id="expenseGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#d6a77a" stopOpacity={0.2} /><stop offset="100%" stopColor="#d6a77a" stopOpacity={0} /></linearGradient>
                        </defs>
                        <CartesianGrid stroke="#292f2b" strokeDasharray="3 5" vertical={false} />
                        <XAxis dataKey="day" axisLine={false} tickLine={false} tick={{ fill: "#858d87", fontSize: 11 }} dy={10} />
                        <YAxis axisLine={false} tickLine={false} tick={{ fill: "#858d87", fontSize: 10 }} tickFormatter={(value: number) => `${value / 1000}к`} />
                        <Tooltip contentStyle={{ background: "#202722", border: "1px solid #39433c", borderRadius: 12, color: "#f4f5ef" }} formatter={(value) => money(Number(value))} />
                        <Area type="monotone" dataKey="income" stroke="#82b99a" strokeWidth={2.5} fill="url(#incomeGradient)" />
                        <Area type="monotone" dataKey="expense" stroke="#d6a77a" strokeWidth={2.5} fill="url(#expenseGradient)" />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="panel budget-panel">
                  <div className="panel-heading"><div><h2>Бюджеты</h2><p>Контроль расходов</p></div><button className="text-button" onClick={() => setPage("budgets")}>Все бюджеты ↗</button></div>
                  <div className="budget-total"><strong>68 420 ₽</strong><span>из 100 000 ₽</span></div>
                  <div className="budget-progress"><span style={{ width: "68.4%" }} /></div>
                  <div className="budget-remaining">Осталось <strong>31 580 ₽</strong></div>
                  <div className="budget-list">
                    <div className="budget-item"><span className="budget-emoji">🛍️</span><div><strong>Покупки</strong><small>12 400 ₽ из 20 000 ₽</small><div className="small-progress"><i style={{ width: "62%" }} /></div></div><b>62%</b></div>
                    <div className="budget-item"><span className="budget-emoji">🍽️</span><div><strong>Еда и кафе</strong><small>18 600 ₽ из 25 000 ₽</small><div className="small-progress"><i style={{ width: "74%" }} /></div></div><b>74%</b></div>
                    <div className="budget-item"><span className="budget-emoji">🚕</span><div><strong>Транспорт</strong><small>4 200 ₽ из 10 000 ₽</small><div className="small-progress"><i style={{ width: "42%" }} /></div></div><b>42%</b></div>
                  </div>
                </article>
              </section>

              <TransactionPanel transactions={transactions.slice(0, 5)} onAll={() => setPage("transactions")} />
            </>
          )}

          {page === "transactions" && (
            <section className="panel full-panel">
              <div className="panel-heading"><div><h2>Все операции</h2><p>Ваши доходы и расходы</p></div><div className="search-box"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Поиск операций" /></div></div>
              <TransactionPanel transactions={filteredTransactions} compact />
            </section>
          )}

          {page === "accounts" && <section className="accounts-grid"><article className="account-card featured-account"><span className="account-chip"><CreditCard size={18} /></span><small>ОСНОВНОЙ СЧЁТ</small><strong>{money(balance)}</strong><span>••••  ••••  ••••  4829</span><div className="account-bottom"><span>RUB · Российский рубль</span><span>Активен</span></div></article><article className="add-account-card" onClick={() => setModalOpen(true)}><Plus size={24} /><strong>Добавить операцию</strong><span>Пополняйте и учитывайте расходы</span></article></section>}

          {page === "budgets" && <section className="panel placeholder-panel"><Target size={32} /><h2>Бюджеты и финансовые лимиты</h2><p>Здесь появится управление бюджетами по категориям, периодам и счетам. Сейчас раздел представлен демонстрационными данными на главной странице.</p><button className="primary-button" onClick={() => setPage("overview")}>Вернуться к обзору</button></section>}

          {page === "analytics" && <section className="panel placeholder-panel"><TrendingUp size={32} /><h2>Финансовая аналитика</h2><p>Подробные отчёты, сравнение периодов и структура расходов станут следующим этапом разработки.</p><button className="primary-button" onClick={() => setPage("overview")}>Вернуться к обзору</button></section>}
        </div>
      </main>

      <nav className="mobile-nav" aria-label="Мобильная навигация">
        {navigation.map(({ id, label, icon: Icon }) => <button key={id} className={page === id ? "active" : ""} onClick={() => setPage(id)}><Icon size={19} /><span>{label}</span></button>)}
      </nav>

      {modalOpen && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setModalOpen(false); }}>
        <form className="transaction-modal" onSubmit={addTransaction}>
          <div className="modal-heading"><div><span className="eyebrow">НОВАЯ ЗАПИСЬ</span><h2>Добавить операцию</h2></div><button type="button" className="icon-button" onClick={() => setModalOpen(false)} aria-label="Закрыть"><X size={19} /></button></div>
          <div className="kind-switch"><button type="button" className={kind === "expense" ? "selected expense-selected" : ""} onClick={() => setKind("expense")}><ArrowUpRight size={17} />Расход</button><button type="button" className={kind === "income" ? "selected income-selected" : ""} onClick={() => setKind("income")}><ArrowDownLeft size={17} />Доход</button></div>
          <label className="field-label">Сумма, ₽<input required min="0.01" step="0.01" type="number" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="0" /></label>
          <label className="field-label">Название<input required value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Например, продукты" /></label>
          <label className="field-label">Категория<select value={category} onChange={(event) => setCategory(event.target.value)}><option>Покупки</option><option>Еда и кафе</option><option>Транспорт</option><option>Работа</option><option>Подписки</option><option>Другое</option></select></label>
          <button className="primary-button submit-button" type="submit">Сохранить операцию</button>
          <p className="demo-note">Демонстрационный режим: запись сохраняется в состоянии интерфейса и пока не отправляется на сервер.</p>
        </form>
      </div>}
      <div className="environment-note"><span /> DEMO DATA · API NOT CONNECTED</div>
    </div>
  );
}

function TransactionPanel({ transactions, onAll, compact = false }: { transactions: Transaction[]; onAll?: () => void; compact?: boolean }) {
  return (
    <article className={`panel transactions-panel ${compact ? "inside-panel" : ""}`}>
      <div className="panel-heading"><div><h2>{compact ? "Результаты поиска" : "Последние операции"}</h2><p>{compact ? `${transactions.length} операций найдено` : "Недавняя активность по всем счетам"}</p></div>{onAll && <button className="text-button" onClick={onAll}>Все операции ↗</button>}</div>
      <div className="transaction-table">
        {transactions.map((item) => <div className="transaction-row" key={item.id}>
          <span className="transaction-icon">{item.icon}</span>
          <div className="transaction-name"><strong>{item.title}</strong><small>{item.category} · {item.date}</small></div>
          <span className={`transaction-amount ${item.kind}`}>{item.kind === "income" ? "+" : "−"}{money(item.amount)}</span>
        </div>)}
        {transactions.length === 0 && <div className="empty-state">Операций по вашему запросу не найдено.</div>}
      </div>
    </article>
  );
}

export default App;
